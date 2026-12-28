import hashlib
import json
import re
import statistics
import time
from datetime import date
from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException
from pydantic import Field, StringConstraints, model_validator

from .brief import extract, provider_rules, snapshot
from .core import DATA, db, digest, one, project, read, uid
from .media import Plan, Strict, mapped
from .queue import capacity, enqueue
from .selection import Profile, iou

router = APIRouter(prefix="/api/v1")
Platform = Literal["TikTok", "Reels", "Shorts"]


class Instructions(Strict):
    instructions: Annotated[str, StringConstraints(strip_whitespace=False, max_length=16000)] = ""


@router.post("/campaigns/extract")
def propose(body: Instructions):
    return extract(body.instructions)


class Campaign(Instructions):
    name: str = Field(min_length=1, max_length=120)
    reference: str = Field("", max_length=500)
    checked: date | None = None
    minimum: int = Field(15, ge=1, le=600)
    maximum: int = Field(90, ge=1, le=600)
    platforms: list[Platform] = Field(default=["TikTok", "Reels", "Shorts"], min_length=1, max_length=3)
    captions: bool = False
    no_cuts: bool = False
    no_zoom: bool = False
    disclosure: str = Field("", max_length=500)
    topics: str = Field("", max_length=500)
    excluded: str = Field("", max_length=500)
    rules: str = Field("", max_length=2000)

    @model_validator(mode="after")
    def valid(self):
        if self.minimum > self.maximum:
            raise ValueError("Minimum exceeds maximum.")
        return self


class Outcome(Strict):
    platform: Platform
    published: date
    window_hours: int = Field(gt=0)
    views: int | None = Field(None, ge=0)
    likes: int | None = Field(None, ge=0)
    comments: int | None = Field(None, ge=0)
    shares: int | None = Field(None, ge=0)
    saves: int | None = Field(None, ge=0)
    watch_seconds: float | None = Field(None, ge=0, allow_inf_nan=False)
    completion: float | None = Field(None, ge=0, le=100, allow_inf_nan=False)
    status: Literal["unknown", "pending", "approved", "rejected"] = "unknown"
    url: str = Field("", max_length=1000)


def campaign(c, pid):
    row = c.execute(
        "SELECT campaigns.* FROM campaigns JOIN projects ON projects.campaign=campaigns.id WHERE projects.id=?",
        (pid,),
    ).fetchone()
    if row:
        return {"id": row["id"], **snapshot(json.loads(row["body"]))}


def context(c, p, plan):
    candidate = None
    if plan.candidate and p.get("analysis"):
        items = read(DATA / p["id"] / p["analysis"] / "analysis.json")["candidates"]
        candidate = next((item for item in items if item["id"] == plan.candidate), None)
    return dict(
        campaign=campaign(c, p["id"]),
        candidate=candidate,
        score_scope="Original selection only. Edits not rescored.",
    )


def checklist(c, pid, plan, ctx):
    rules = ctx.get("campaign")
    blocked = []
    review = [
        "Verify the opening, context, payoff and qualifications against the original.",
        "Check for cut words, unintended silence, caption accuracy, framing and obscured content.",
    ]
    candidate = ctx.get("candidate") or {}
    review.extend(candidate.get("review", []))
    if candidate.get("uncertainty") == "high":
        review.append("High selection uncertainty. Review the surrounding source.")
    uncertain = candidate.get("editing", {}).get("uncertain")
    if uncertain:
        review.append(f"Verify {uncertain} low-confidence words in the original selection.")
    if plan.accept_hook:
        review.append("Check the exact headline for fidelity.")
    if rules != campaign(c, pid):
        blocked.append("Campaign changed. Save a new revision.")
    if rules:
        from .local import excluded

        if rules.get("excluded") and excluded(" ".join(w.text for w in mapped(plan)), rules):
            blocked.append("Excluded campaign phrase in captions.")
        if not rules["minimum"] * 1000 <= plan.length() <= rules["maximum"] * 1000:
            blocked.append("Outside campaign duration.")
        if rules["captions"] and not (plan.burn and any(mapped(plan))):
            blocked.append("Burned captions required.")
        if rules["no_cuts"] and plan.cuts:
            blocked.append("Pause edits prohibited.")
        if rules["no_zoom"] and (plan.zoom is not None or plan.events):
            blocked.append("Zoom prohibited.")
        if rules.get("brief_digest"):
            text = (
                json.loads(one(c, "SELECT body FROM campaigns WHERE id=?", rules["id"])["body"]).get(
                    "instructions", ""
                )
                if rules == campaign(c, pid)
                else ""
            )
            review.extend(extract(text)["manual"])
        if rules.get("excluded"):
            if plan.accept_hook and excluded(plan.hook, rules):
                blocked.append("Excluded campaign phrase in headline.")
            if any(excluded(v, rules) for v in plan.metadata.values()):
                blocked.append("Excluded campaign phrase in platform copy.")
            review.append(
                "Check spoken content and visuals for excluded topics beyond literal caption matches."
            )
        if rules["disclosure"] and not any(v.strip() for v in plan.metadata.values()):
            blocked.append("Add platform copy with the required disclosure.")
        for k, v in plan.metadata.items():
            if v and k not in rules["platforms"]:
                blocked.append(f"{k} excluded by campaign.")
            if (
                v
                and rules["disclosure"]
                and not re.search(r"(?<!\w)" + re.escape(rules["disclosure"]) + r"(?!\w)", v)
            ):
                blocked.append(f"Missing disclosure in {k} copy.")
        review.extend(x for x in [rules["rules"], rules["disclosure"]] if x)
    if plan.candidate and not ctx.get("candidate"):
        review.append("Selection history missing. Recheck with source.")
    if plan.candidate and not any(mapped(plan)):
        blocked.append("Review and add timed captions to this recommendation.")
    if any(len(c.text) > 65 or c.end - c.start < 60 for c in mapped(plan)):
        review.append("Check long or brief caption cues.")
    for row in c.execute(
        """SELECT r.id,r.plan FROM revisions r JOIN projects p ON p.id=r.project
        WHERE p.sha=(SELECT sha FROM projects WHERE id=?) AND r.approved IS NOT NULL""",
        (pid,),
    ):
        if iou(plan.model_dump(), json.loads(row["plan"])) >= 0.55:
            review.append("Overlaps approved version " + row["id"][:8])
    return dict(blocked=blocked, review=review)


def gate(c, r, approval=False):
    ctx = json.loads(r["context"])
    plan = Plan.model_validate_json(r["plan"])
    check = checklist(c, r["project"], plan, ctx)
    if check["blocked"]:
        raise HTTPException(409, " ".join(check["blocked"]))
    if plan.preset or (approval and (plan.candidate or plan.cuts or ctx.get("campaign"))):
        done = c.execute(
            """SELECT id,result FROM jobs WHERE kind='preview' AND state='COMPLETED'
            AND json_extract(payload,'$.revision')=? ORDER BY created DESC LIMIT 1""",
            (r["id"],),
        ).fetchone()
        if not done or not (DATA / r["project"] / done["id"] / "video.mp4").exists():
            raise HTTPException(409, "Render and review the current preview before approval.")
        if plan.preset:
            info = json.loads(done["result"] or "{}")
            if (
                not info.get("decoded")
                or (plan.burn and not info.get("caption_frames"))
                or info.get("zoom_events") != len(plan.events)
            ):
                raise HTTPException(409, "Generate a verified preview before approval or export.")
            with (DATA / r["project"] / done["id"] / "video.mp4").open("rb") as f:
                if hashlib.file_digest(f, "sha256").hexdigest() != info.get("sha256"):
                    raise HTTPException(409, "Preview changed on disk. Render and review it again.")
    if not approval and not r["approved"]:
        raise HTTPException(409, "Approve this version first.")


@router.get("/campaigns")
def campaigns():
    with db() as c:
        return {row["id"]: json.loads(row["body"]) for row in c.execute("SELECT * FROM campaigns")}


@router.post("/projects/{pid}/suggest")
def suggest(pid: str, plan: Plan, consent: bool = False):
    from .queue import Wait
    from .selection import request

    if not consent:
        raise HTTPException(403, "Text permission required.")
    p = project(pid)
    text = " ".join(cue.text for cue in mapped(plan))
    if not text:
        raise HTTPException(422, "Add captions first.")
    with db() as c:
        rules = campaign(c, pid)
    try:
        return request(p, "copy", {"clip": text, "campaign": provider_rules(rules)}, [], lambda *_: None)
    except Wait as e:
        raise HTTPException(429 if e.args[0] == "WAITING_FOR_QUOTA" else 409, e.args[1]) from None


@router.post("/campaigns")
def save_campaign(body: Campaign, replace: str | None = None, confirmed: bool = False):
    if body.instructions and not confirmed:
        raise HTTPException(409, "Review and confirm campaign requirements before saving.")
    key = replace or uid()
    with db(True) as c:
        if replace:
            one(c, "SELECT id FROM campaigns WHERE id=?", key)
        c.execute(
            "INSERT INTO campaigns VALUES(?,?) ON CONFLICT(id) DO UPDATE SET body=excluded.body",
            (key, body.model_dump_json(exclude=set() if body.instructions else {"instructions"})),
        )
    return {"id": key}


@router.delete("/campaigns/{key}")
def delete_campaign(key: str):
    with db(True) as c:
        if c.execute("SELECT 1 FROM projects WHERE campaign=?", (key,)).fetchone():
            raise HTTPException(409, "Unlink this profile first.")
        c.execute("DELETE FROM campaigns WHERE id=?", (key,))
    return {"id": key}


@router.post("/projects/{pid}/campaign")
def assign(pid: str, key: str = ""):
    with db(True) as c:
        if key:
            one(c, "SELECT id FROM campaigns WHERE id=?", key)
        c.execute("UPDATE projects SET campaign=? WHERE id=?", (key or None, pid))
    return {"id": key}


@router.post("/projects/{pid}/check")
def check(pid: str, plan: Plan):
    p = project(pid)
    with db() as c:
        return checklist(c, pid, plan, context(c, p, plan))


@router.post("/projects/{pid}/batch", status_code=202)
def batch(pid: str, ids: list[str]):
    if not 1 <= len(ids) <= 5 or len(set(ids)) != len(ids):
        raise HTTPException(422, "Choose 1-5 different approved versions.")
    with db(True) as c:
        capacity(c, len(ids))
        for rid in ids:
            r = one(c, "SELECT * FROM revisions WHERE id=? AND project=?", rid, pid)
            gate(c, r)
        return [enqueue(c, pid, "export", {"revision": rid}) for rid in ids]


@router.post("/profiles")
def add_profile(profile: Profile):
    if not sum(x or 0 for x in profile.weights.model_dump().values()):
        raise HTTPException(422, "Choose nonzero weights.")
    key = uid()
    with db(True) as c:
        c.execute("INSERT INTO profiles VALUES(?,?)", (key, profile.model_dump_json()))
    return {"id": key}


@router.post("/exports/{key}/outcomes")
def outcome(key: str, body: Outcome):
    oid = uid()
    with db(True) as c:
        one(c, "SELECT id FROM jobs WHERE id=? AND kind='export' AND state='COMPLETED'", key)
        c.execute(
            "INSERT INTO outcomes VALUES(?,?,?,?)", (oid, key, body.model_dump_json(), time.time())
        )
    return {"id": oid}


@router.get("/analytics")
def analytics():
    rows = []
    cohorts = {}
    with db() as c:
        for r in c.execute("""SELECT o.*,r.id AS revision,r.context FROM outcomes o JOIN jobs j ON j.id=o.export
            JOIN revisions r ON r.id=json_extract(j.payload,'$.revision') ORDER BY o.created DESC"""):
            body = json.loads(r["body"])
            context = json.loads(r["context"])
            rules = context.get("campaign")
            name = rules["name"] if rules else "Generic"
            group = (digest(rules), body["platform"], body["window_hours"])
            cohort = cohorts.setdefault(
                group,
                dict(campaign=name, platform=body["platform"], hours=body["window_hours"], views=[]),
            )
            if body["views"] is not None:
                cohort["views"].append(body["views"])
            rows.append(
                dict(
                    id=r["id"],
                    export=r["export"],
                    revision=r["revision"],
                    campaign=name,
                    created=r["created"],
                    **body,
                )
            )
    return {
        "rows": rows,
        "cohorts": [
            {**x, "views": statistics.median(x["views"]) if x["views"] else None, "n": len(x["views"])}
            for x in cohorts.values()
        ],
    }
