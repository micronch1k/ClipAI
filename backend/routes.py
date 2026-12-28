import json
import time

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse

from .analysis import Options
from .automatic import Settings, trim_pauses
from .brief import snapshot
from .core import DATA, config, db, digest, one, project, read
from .media import Plan
from .queue import Wait, enqueue_once
from .selection import BASE, limit, request_inputs, selection_batches

router = APIRouter(prefix="/api/v1")


@router.get("/profiles")
def profiles():
    with db() as c:
        return {
            "baseline": BASE,
            **{r["id"]: json.loads(r["body"]) for r in c.execute("SELECT * FROM profiles")},
        }


def apply_campaign(c, p, options=None):
    if not p["campaign"]:
        return None
    rules = snapshot(json.loads(one(c, "SELECT body FROM campaigns WHERE id=?", p["campaign"])["body"]))
    if options is None:
        return rules
    options.minimum = max(options.minimum, rules["minimum"])
    options.maximum = min(options.maximum, rules["maximum"])
    if options.maximum < options.minimum:
        raise HTTPException(422, "Requested and campaign durations do not intersect.")
    return rules


@router.post("/projects/{pid}/estimate")
def estimate(pid: str, options: Options):
    """Local only. Count the same windows and cache keys used during selection."""
    p = project(pid)
    folder = DATA / pid
    with db() as c:
        rules = apply_campaign(c, p, options)
        used = c.execute("SELECT count(*) FROM requests WHERE project=?", (pid,)).fetchone()[0]
        today = c.execute(
            "SELECT count(*) FROM requests WHERE created>?", (time.time() - 86400,)
        ).fetchone()[0]
    remaining = max(0, limit("REQUESTS_PER_PROJECT", 8) - used)
    daily = max(0, limit("REQUESTS_PER_DAY", 12) - today)
    if not p["analysis"]:
        return None
    data = read(folder / p["analysis"] / "analysis.json")
    if data.get("local_range", True) or data.get("chunks") != digest(
        ["local5", p["sha"], options.language, options.model, options.track]
    ):
        return None
    try:
        setup, batches = selection_batches(options, {"campaign": rules}, data["sentences"])
    except Wait as exc:
        raise HTTPException(422, exc.args[1]) from None
    missing = 0
    for batch in batches:
        key = request_inputs(p, "select", {**setup, "sentences": batch}, [], options.provider)[3]
        missing += not (folder / (key + ".json")).is_file()
    return dict(windows=len(batches), requests=missing, remaining=remaining, daily=daily)


@router.post("/projects/{pid}/analyze", status_code=202)
def analyze(pid: str, options: Options):
    p = project(pid)
    if (options.provider == "local" and options.consent) or (
        options.provider == "groq" and (options.images or not options.consent)
    ):
        raise HTTPException(422, "Select an authorized provider. Groq accepts text only.")
    if options.offline_search and (options.consent or options.images or options.local_range):
        raise HTTPException(422, "Offline search cannot upload evidence or use a fixed range.")
    if options.local_range is not None:
        a, b = options.local_range
        if not 0 <= a < b <= p["media"]["duration"] or b - a < 200 or options.consent or options.images:
            raise HTTPException(422, "Choose a valid local range without external analysis.")
    if options.track >= max(1, len(p["media"]["audio"])) or options.maximum < options.minimum:
        raise HTTPException(422, "Invalid track or duration preferences.")
    if options.images and (
        not options.consent or not options.refine or config.get("ALLOW_GEMINI_IMAGE_UPLOADS") != "true"
    ):
        raise HTTPException(403, "Enable image permission in .env and on this project first.")
    with db(True) as c:
        profile = (
            BASE
            if options.profile == "baseline"
            else json.loads(one(c, "SELECT body FROM profiles WHERE id=?", options.profile)["body"])
        )
        campaign = apply_campaign(c, p, options if options.offline_search or options.consent else None)
        return {
            "id": enqueue_once(
                c,
                pid,
                "analysis",
                dict(options=options.model_dump(), profile=profile, campaign=campaign),
            )
        }


@router.get("/projects/{pid}/analysis")
def results(pid: str):
    p = project(pid)
    if p["analysis"]:
        return read(DATA / p["id"] / p["analysis"] / "analysis.json")
    return None


@router.post("/projects/{pid}/pause-edits")
def pause_edits(pid: str, plan: Plan, editing: Settings):
    """Suggest edits against the current track, corrections and campaign."""
    from .review import measurements

    p = project(pid)
    with db() as c:
        rules = apply_campaign(c, p) or {}
    if rules.get("no_cuts"):
        raise HTTPException(409, "Pause edits prohibited by this campaign.")
    if not p["analysis"] or plan.end > p["media"]["duration"]:
        raise HTTPException(409, "Analyze this range first.")
    folder = DATA / pid
    data = read(folder / p["analysis"] / "analysis.json")
    samples = measurements(folder, data, plan)
    candidate = next((c for c in data["candidates"] if c.get("id") == plan.candidate), {})
    item = {**candidate, "start": plan.start, "end": plan.end}
    cuts = trim_pauses(
        item, data, samples, editing.resolved()["pacing"], rules.get("minimum", 1) * 1000, p
    )
    if not cuts:
        raise HTTPException(409, "No suitable pauses at this pacing. Existing edits retained.")
    try:
        revised = Plan.model_validate({**plan.model_dump(), "cuts": cuts})
    except ValueError as exc:
        raise HTTPException(409, "Pause edits conflict with existing captions or effects.") from exc
    if revised.zoom is not None and revised.output_time(revised.zoom) is None:
        raise HTTPException(409, "Pause edits would remove the manual zoom.")
    return revised.cuts


@router.get("/projects/{pid}/original.srt")
def transcript(pid: str):
    p = project(pid)
    if not p["analysis"]:
        raise HTTPException(404)
    return FileResponse(DATA / p["id"] / p["analysis"] / "original.srt", filename="original.srt")


@router.get("/usage")
def usage():
    with db() as c:
        return dict(
            requests=[
                dict(r)
                for r in c.execute(
                    "SELECT model,stage,created,status,tokens,estimate FROM requests ORDER BY created DESC LIMIT 100"
                )
            ],
            limits=dict(
                per_minute=limit("REQUESTS_PER_MINUTE", 2),
                per_day=limit("REQUESTS_PER_DAY", 12),
                per_project=limit("REQUESTS_PER_PROJECT", 8),
                input_estimate=limit("INPUT_TOKENS_PER_REQUEST", 12000),
            ),
        )
