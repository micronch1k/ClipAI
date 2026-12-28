"""Materialize the complete edit before either renderer sees a recommendation."""

import json
import time

from fastapi import HTTPException

from .automatic import plan_for as build_plan
from .core import DATA, db, dump, one, project, read, uid
from .media import Plan


def schedule(c, p, plan, ctx, parent=None):
    pid = p["id"]
    encoded = plan.model_dump_json()
    snapshot = dump(ctx)
    row = c.execute(
        "SELECT id FROM revisions WHERE project=? AND plan=? AND context=? ORDER BY created DESC LIMIT 1",
        (pid, encoded, snapshot),
    ).fetchone()
    if parent:
        row = None
    rid = row[0] if row else uid()
    if not row:
        c.execute(
            "INSERT INTO revisions VALUES(?,?,?,?,?,NULL,?)",
            (rid, pid, parent, encoded, time.time(), snapshot),
        )
    existing = c.execute(
        """SELECT id,state FROM jobs WHERE project=? AND kind='preview'
         AND json_extract(payload,'$.revision')=? ORDER BY created DESC LIMIT 1""",
        (pid, rid),
    ).fetchone()
    if existing and (
        existing["state"] in ("RUNNING", "PLANNED", "QUEUED", "PAUSED")
        or (existing["state"] == "COMPLETED" and (DATA / pid / existing["id"] / "video.mp4").is_file())
    ):
        return rid
    now = time.time()
    c.execute(
        """INSERT INTO jobs(id,project,kind,payload,state,stage,done,total,created,updated)
          VALUES(?,?,'preview',?,'PLANNED','Awaiting preview slot',0,0,?,?)""",
        (uid(), pid, dump({"revision": rid}), now, now),
    )
    return rid


def prepare_drafts(p, key, options, result, vis, report, checkpoint):
    from .business import campaign

    with db() as c:
        rules = campaign(c, p["id"])
    for i, item in enumerate(result["candidates"]):
        report("Planning edits", i, len(result["candidates"]))
        item.pop("draft", None)
        plan = build_plan(p, options, result, item, vis, rules or {})
        ctx = dict(
            campaign=rules,
            candidate=dict(item),
            evidence_key=key,
            score_scope="Original selection only. Edits not rescored.",
        )
        with db(True) as c:
            rid = schedule(c, p, plan, ctx)
        item["draft"] = rid
        result.setdefault("draft", rid)
        checkpoint()


def measurements(folder, evidence, plan):
    from .analysis import pauses

    if evidence["track"] != plan.track:
        raise HTTPException(409, "The audio track changed. Analyze the selected track first.")
    samples = []
    levels = []
    for t in range(plan.start // 120000 * 120000, plan.end, 120000):
        path = folder / evidence["chunks"] / f"{t}.json"
        if not path.exists():
            raise HTTPException(409, "Missing source measurements. Analyze this range first.")
        chunk = read(path)
        samples.extend(chunk["frames"])
        levels.extend(chunk.get("levels", []))
    # Recompute from original words even if a corrected caption was deleted.
    evidence["pauses"] = pauses(evidence["words"], levels)
    return samples


def variant(rid, settings):
    """Replan from the original evidence and approved corrections, with fresh approval."""
    from .analysis import Options
    from .business import campaign

    with db() as c:
        row = one(c, "SELECT * FROM revisions WHERE id=?", rid)
    if not row["approved"]:
        raise HTTPException(409, "Approve the original revision before creating a preset variant.")
    p = project(row["project"])
    ctx = json.loads(row["context"])
    old = Plan.model_validate_json(row["plan"])
    folder = DATA / p["id"]
    key = ctx.get("evidence_key")
    if not key or not (folder / key / "analysis.json").exists():
        raise HTTPException(409, "This version has no saved analysis. Edit it and save a new version.")
    evidence = read(folder / key / "analysis.json")
    samples = measurements(folder, evidence, old)
    evidence["words"] = [c.model_dump() for c in old.cues]
    item = {**ctx["candidate"], "start": old.start, "end": old.end}
    # Motion verification may decode several intervals. Do not hold a write lock.
    rules = ctx.get("campaign")
    try:
        edited = build_plan(
            p,
            Options(track=old.track, editing=settings, minimum=1),
            evidence,
            item,
            samples,
            rules or {},
        )
        keep = old.model_dump(
            include={
                "width",
                "crf",
                "metadata",
                "hook",
                "warmth",
                "fade_ms",
                "cues",
                "suggestions",
                "smart_captions",
                "question_boundaries",
            }
        )
        edited = Plan.model_validate({**edited.model_dump(), **keep, "accept_hook": False})
    except ValueError as exc:
        raise HTTPException(422, "Check caption timings and the selected preset.") from exc
    if old == edited:
        raise HTTPException(409, "Choose a different preset or change its settings.")
    with db(True) as c:
        if campaign(c, p["id"]) != rules:
            raise HTTPException(409, "Campaign changed. Save and approve a new version first.")
        ctx["variant_of"] = rid
        ctx["variant_editing"] = item["editing"]
        return {"id": schedule(c, p, edited, ctx, parent=rid)}
