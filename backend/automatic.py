"""Deterministic editing decisions. No provider calls or generated media."""

import re
from statistics import median
from typing import Literal

from pydantic import Field, model_validator

from .media import CAPTION_DEFAULTS, Camera, CaptionStyle, Cue, Plan, Strict

Genre = Literal[
    "Auto",
    "Single-speaker podcast",
    "Multi-speaker podcast",
    "Interview",
    "Gaming livestream",
    "Reaction",
    "Educational",
    "Screen recording",
    "Talking head",
    "Mixed",
]
PRESETS = {
    "Podcast Viral": dict(
        style="Creator",
        size=55,
        outline=4,
        margin=280,
        color="#FFE34F",
        pacing="Balanced",
        max_zoom=1.055,
    ),
    "Gaming and Streamer": dict(
        style="Creator", size=54, outline=4, margin=255, color="#64FFCF", pacing="Fast", max_zoom=1.0
    ),
    "Educational Creator": dict(
        style="Creator", size=54, outline=3, margin=284, color="#FFF386", pacing="Natural", max_zoom=1.0
    ),
    "Clean Minimal": dict(
        style="Clean", size=48, outline=3, margin=230, color="#FFFFFF", pacing="Natural", max_zoom=1.0
    ),
}


class Settings(Strict):
    experimental_speaker: bool = False
    preset: Literal["Podcast Viral", "Gaming and Streamer", "Educational Creator", "Clean Minimal"] = (
        "Podcast Viral"
    )
    genre: Genre = "Auto"
    framing: Literal["auto", "fit", "crop", "track", "split", "stage", "stream", "group"] = "auto"
    camera: Camera | None = None
    pacing: Literal["Natural", "Balanced", "Fast"] | None = None
    style: CaptionStyle | None = None
    color: str | None = Field(None, pattern="^#[0-9A-Fa-f]{6}$")
    size: int | None = Field(None, ge=24, le=78)
    max_zoom: float | None = Field(None, ge=1, le=1.12)
    spacing: int = Field(7000, ge=3500, le=60000)
    ramp: int = Field(450, ge=200, le=1600)
    hold: int = Field(550, ge=200, le=2000)
    level: bool = True
    anchor: float = Field(0.5, ge=0, le=1)

    @model_validator(mode="after")
    def consistent(self):
        if self.framing == "stream" and not self.camera:
            raise ValueError("Choose a webcam rectangle or use automatic framing.")
        return self

    def resolved(self):
        defaults = {**PRESETS[self.preset], **CAPTION_DEFAULTS.get(self.style, {})}
        return {
            k: getattr(self, k, None) if getattr(self, k, None) is not None else v
            for k, v in defaults.items()
        }


def webcam(samples):
    """Require a single small peripheral face in the same region across most frames."""
    positions = [f["faces"][0] for f in samples if len(f["faces"]) == 1]
    if len(positions) < max(3, 0.8 * len(samples)):
        return None
    x, y, w, h = map(median, zip(*positions))
    if 0.29 < x < 0.71 or w > 0.18 or h > 0.37:
        return None
    if sum(abs(a - x) < 0.045 and abs(b - y) < 0.07 for a, b, *_ in positions) < 0.8 * len(samples):
        return None
    width, height = min(0.42, 2.4 * w), min(0.59, 2 * h)
    return Camera(
        x=max(0, min(1 - width, x - width / 2)),
        y=max(0, min(1 - height, y - height * 0.44)),
        w=width,
        h=height,
    )


def classify(sentences, samples):
    text = " ".join(x["text"] for x in sentences).lower()
    n = max(len(samples), 1)
    single = sum(len(s["faces"]) == 1 for s in samples) / n
    pair = sum(len(s["faces"]) == 2 for s in samples) / n
    active = sum((s.get("activity") or 0) > 0.075 for s in samples) / n
    continuous = sum(s.get("density", 0) for s in sentences) / max(len(sentences), 1)
    game = bool(
        re.search(r"\b(gameplay|gamer|gaming|streamer|roblox|игр[а-яё]*|стрим\w*|геймпле\w*)\b", text)
    )
    demo = bool(re.search(r"\b(tutorial|explain|how to|урок\w*|объясн\w*|разбер\w*|покаж\w*)", text))
    screen = bool(re.search(r"\b(screen|click|cursor|window|экран\w*|клик\w*|нажм\w*|курсор\w*)", text))
    talk = bool(re.search(r"\b(podcast|подкаст\w*|interview|интервью)", text))
    if game and (webcam(samples) or active > 0.18):
        return "Gaming livestream", 0.78 if webcam(samples) else 0.61
    if demo and sentences:
        return "Educational", 0.68
    if screen:
        return "Screen recording", 0.7
    if continuous > 0.35 and sum(len(s["faces"]) >= 3 for s in samples) >= max(3, n * 0.6):
        return "Multi-speaker podcast", 0.77
    if webcam(samples):
        return "Reaction", 0.62
    if pair >= 0.76 and continuous > 0.35:
        return ("Interview" if text.count("?") >= 2 else "Multi-speaker podcast"), 0.77
    if single >= 0.8 and continuous > 0.35 and not game:
        return ("Single-speaker podcast" if talk else "Talking head"), 0.82
    return "Mixed", 0.35


def possible_grid(frames):
    # The cached 320px pass can miss an entire row of smaller faces.
    # This only authorizes a denser check, never a four-way crop by itself.
    hits = 0
    for frame in frames:
        faces = frame["faces"]
        if len(faces) >= 3 or (
            len(faces) == 2
            and (
                abs(faces[0][1] - faces[1][1]) > 0.27
                or all(y > 0.61 for _, y, *_ in faces)
                or all(y < 0.39 for _, y, *_ in faces)
            )
        ):
            hits += 1
    return hits >= max(2, len(frames) * 0.18)


def layout(settings, genre, frames, media):
    cam = settings.camera or webcam(frames)
    if settings.framing != "auto":
        return settings.framing, cam
    if media["width"] <= media["height"]:
        return "fit", None
    if genre in ("Screen recording", "Educational") or settings.preset == "Educational Creator":
        return ("fit" if settings.preset == "Clean Minimal" else "stage"), None
    if settings.preset == "Gaming and Streamer" or genre in ("Gaming livestream", "Reaction"):
        if settings.preset == "Clean Minimal":
            return "fit", None
        # The full game screen already contains the detected webcam.
        if settings.camera is None and (
            settings.preset == "Gaming and Streamer" or genre == "Gaming livestream"
        ):
            return "stage", None
        return ("stream" if cam else "stage"), cam
    if possible_grid(frames):
        return "group", None
    if genre == "Mixed":
        return ("fit" if settings.preset == "Clean Minimal" else "stage"), None
    if frames and sum(len(f["faces"]) == 2 for f in frames) >= 0.75 * len(frames):
        return "split", None
    if frames and sum(len(f["faces"]) == 1 for f in frames) >= 0.75 * len(frames):
        return "track", None
    return "stage", None


def trim_pauses(item, result, samples, mode, minimum, project=None):
    from .analysis import still_interval
    from .core import DATA

    if mode == "Natural" or set(item.get("categories", [])) & {"humor", "reaction", "demonstration"}:
        return []
    cuts = []
    duration = item["end"] - item["start"]
    floor = duration * (0.72 if mode == "Fast" else 0.80)
    threshold = 700 if mode == "Balanced" else 450
    for a, b in result["pauses"]:
        if a < item["start"] + 500 or b > item["end"] - 500 or not threshold <= b - a <= 5000:
            continue
        # Activity measures the preceding second. Protect that whole interval,
        # allowing only a still tail or lead when motion touches a long pause.
        required = threshold
        for f in samples:
            if not (f.get("scene") or (f.get("activity") or 0) > 0.10):
                continue
            left, right = f["at"] - 1100, f["at"] + 100
            if left < b and right > a:
                # Avoid a brief jump adjacent to an existing scene transition.
                if f.get("scene"):
                    required = 1000
                if left <= a:
                    a = right
                elif right >= b:
                    b = left
                else:
                    b = a
                    break
        if b - a < required:
            continue
        prev = next((w for w in reversed(result["words"]) if w["end"] <= a), None)
        if not prev:
            continue
        ending = prev["text"].rstrip(' ”"»’')
        if ending.endswith(("?", "!", "…", "...", ":", "—")):
            continue
        if re.search(r"\b(?:laugh\w*|applause|сме[хя]\w*|аплодисменты)\b", ending, re.I):
            continue
        pad = 80 if mode == "Balanced" else 30
        if ending.endswith("."):
            pad += 60
        a, b = a + pad, b - pad
        # Keep breathing room across repeated cuts on the retained clock.
        if cuts and (duration - (b - a) < floor or a - cuts[-1][1] < (1000 if mode == "Fast" else 1800)):
            continue
        if duration - (b - a) < minimum:
            continue
        if any(w["start"] < b and w["end"] > a for w in result["words"]):
            continue
        if project and project.get("id") and not still_interval(DATA / project["id"] / "source", a, b):
            continue
        cuts.append((a, b))
        duration -= b - a
        if len(cuts) == 40:
            break
    return cuts


def zooms(plan, part, item, samples, settings, scale):
    if scale <= 1 or plan.layout not in ("track", "crop", "stage", "stream"):
        return []
    db = [s["level_db"] for s in part if s.get("level_db") is not None]
    screen = plan.layout in ("stage", "stream")
    scale = min(scale, 1.04 if screen else 1.07)
    peaks = []
    for s in part:
        at = s.get("peak_at")
        if at is None:
            at = s["start"] + min(420, (s["end"] - s["start"]) // 2)
        elif plan.cues:
            # Place the plateau on speech, never on a loud sound in a gap.
            word = next((c for c in plan.cues if c.start <= at < c.end), None)
            if not word:
                continue
        t = plan.output_time(at)
        if (
            t is None
            or t < settings.ramp + 300
            or t + settings.hold + settings.ramp + 150 > plan.length()
        ):
            continue
        left, right = at - settings.ramp, at + settings.hold + settings.ramp
        if any(a < right + 150 and b > left - 150 for a, b in plan.cuts):
            continue
        nearby = [x for x in samples if left - 450 <= x["at"] <= right + 450]
        if any(x.get("scene") or (x.get("activity") or 0) > 0.13 for x in nearby):
            continue
        if plan.layout == "track" and (
            not nearby
            or any(len(x["faces"]) != 1 for x in nearby)
            or max(x["faces"][0][0] for x in nearby) - min(x["faces"][0][0] for x in nearby) > 0.07
        ):
            continue
        reasons = []
        if s["id"] in item.get("evidence", []):
            reasons.append("editorial evidence")
        if db and s.get("level_db") is not None and s["level_db"] > median(db) + 2.3:
            reasons.append("vocal emphasis")
        if s["text"].endswith(("?", "!")):
            reasons.append("question or exclamation")
        if settings.max_zoom is None and reasons == ["editorial evidence"]:
            continue
        if nearby and any(0.02 < (x.get("activity") or 0) < 0.08 for x in nearby) and reasons:
            reasons.append("moderate visual activity")
        if reasons:
            peaks.append((len(reasons), at, t, reasons))
    events = []
    for _, at, t, reasons in sorted(peaks, key=lambda x: (-x[0], x[2])):
        if any(
            abs(t - plan.output_time(x["at"])) < max(settings.spacing, 2 * settings.ramp + settings.hold)
            for x in events
        ):
            continue
        events.append(
            dict(at=at, scale=scale, ramp=settings.ramp, hold=settings.hold, reason=", ".join(reasons))
        )
        if settings.max_zoom is None and len(events) >= max(1, plan.length() // 15000):
            break
    return sorted(events, key=lambda x: x["at"])


def plan_for(p, options, result, item, vis, rules):
    settings = options.editing
    values = settings.resolved()
    mode = values.pop("pacing")
    scale = values.pop("max_zoom")
    a, b = item["start"], item["end"]
    words = [w for w in result["words"] if a <= w["start"] < w["end"] <= b]
    cues = [Cue(**{k: w[k] for k in Cue.model_fields if k in w}) for w in words]
    if not cues:
        raise ValueError("No timed captions in this interval. Check transcription.")
    samples = [f for f in vis if a <= f["at"] < b]
    part = [s for s in result["sentences"] if a <= s["start"] and s["end"] <= b]
    genre, confidence = classify(part, samples)
    selected = genre if settings.genre == "Auto" else settings.genre
    framing, cam = layout(settings, selected, samples, p["media"])
    if settings.framing == "auto" and framing == "split":
        # New revisions verify both the grid and two-shot hypotheses.
        framing = "group"
    cuts = trim_pauses(
        item,
        result,
        samples,
        "Natural" if rules.get("no_cuts") else mode,
        max(
            rules.get("minimum", 1),
            1 if item.get("local") and not item.get("signals") else options.minimum,
        )
        * 1000,
        p,
    )
    hooks = list(
        dict.fromkeys(
            [
                h
                for h in [
                    item.get("hook"),
                    *[s["text"] for s in part if s["text"].endswith("?")],
                    None if item.get("local") else item.get("title"),
                    *[s["text"] for s in part if s["text"].endswith((".", "!"))],
                ]
                if h and len(h) <= 85
            ]
        )
    )[:4]
    if framing in ("stream", "stage") and settings.style not in CAPTION_DEFAULTS:
        # Position two lines just below the centered landscape pane.
        half = min(320, round(360 * p["media"]["height"] / p["media"]["width"]))
        if settings.size is None and settings.style is None:
            values["size"] = min(values["size"], (640 - half - 210 - 14) // 2)
        values["margin"] = max(210, min(300, 640 - half - 2 * values["size"] - 42))
    if settings.preset == "Educational Creator" and settings.style is None:
        values["intensity"] = 55
    plan = Plan(
        start=a,
        end=b,
        track=options.track,
        cues=cues,
        smart_captions=True,
        question_boundaries=True,
        candidate=item.get("id"),
        hook=hooks[0] if hooks else "",
        suggestions=hooks,
        layout=framing,
        speaker_auto=(
            settings.experimental_speaker
            and settings.framing == "auto"
            and framing in ("stage", "group", "track")
            and selected
            in ("Mixed", "Interview", "Multi-speaker podcast", "Talking head", "Single-speaker podcast")
            and settings.preset not in ("Educational Creator", "Gaming and Streamer")
            and bool(p["media"]["audio"])
            and sum(bool(s["faces"]) for s in samples) >= max(2, len(samples) * 0.12)
        ),
        camera=cam,
        anchor=settings.anchor,
        cuts=cuts,
        preset=settings.preset,
        level=settings.level and bool(p["media"]["audio"]),
        **values,
    )
    events = zooms(plan, part, item, samples, settings, 1 if rules.get("no_zoom") else scale)
    plan = Plan.model_validate({**plan.model_dump(), "events": events})
    item["editing"] = dict(
        genre=genre,
        confidence=confidence,
        selected=selected,
        layout=plan.layout,
        preset=plan.preset,
        duration=plan.length(),
        captions=len(cues),
        style=plan.style,
        cuts=len(cuts),
        zooms=len(events),
        level=plan.level,
        uncertain=sum(w.get("confidence") is not None and w["confidence"] < 0.6 for w in words),
    )
    return plan
