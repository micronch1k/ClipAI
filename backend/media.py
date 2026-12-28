import hashlib
import json
import re
import shutil
import subprocess
import tempfile
import time
from itertools import combinations
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from .core import DATA, FF, PROBE, SAFE, atomic, capture


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Cue(Strict):
    start: int = Field(ge=0)
    end: int = Field(gt=0)
    text: str = Field(min_length=1, max_length=300)
    word: bool = False
    confidence: float | None = Field(None, ge=0, le=1)
    disputed: bool = False
    alternative: str | None = Field(None, max_length=300)
    reviewed: bool = False


class Camera(Strict):
    x: float = Field(ge=0, lt=1)
    y: float = Field(ge=0, lt=1)
    w: float = Field(ge=0.04, le=1)
    h: float = Field(ge=0.04, le=1)

    @model_validator(mode="after")
    def valid(self):
        if self.x + self.w > 1.000001 or self.y + self.h > 1.000001:
            raise ValueError("Webcam rectangle exceeds the image.")
        return self


class Zoom(Strict):
    at: int = Field(ge=0)
    scale: float = Field(gt=1, le=1.12)
    ramp: int = Field(ge=200, le=1600)
    hold: int = Field(ge=200, le=2000)
    reason: str = Field(max_length=140)


CaptionStyle = Literal["Clean", "Highlight", "Bold", "Gaming", "Creator", "Clean V1", "Impact"]
CAPTION_DEFAULTS = {
    "Creator": dict(size=56, color="#58FFD1", outline=4, font="Segoe UI", margin=270),
    "Clean V1": dict(size=46, color="#A5DCFF", outline=2, font="Segoe UI", margin=230),
    "Impact": dict(size=68, color="#FFCE39", outline=6, font="Arial", margin=300),
}


class Plan(Strict):
    start: int = Field(ge=0)
    end: int = Field(gt=0)
    width: Literal[720, 1080] = 720
    layout: Literal["fit", "crop", "track", "split", "manual_split", "stage", "stream", "group"] = "fit"
    camera: Camera | None = None
    speaker_auto: bool = False
    preset: str | None = Field(None, max_length=48)
    level: bool = False
    events: list[Zoom] = Field(default_factory=list, max_length=200)
    suggestions: list[str] = Field(default_factory=list, max_length=4)
    primary: str = Field("#FFFFFF", pattern="^#[0-9a-fA-F]{6}$")
    shadow: int = Field(1, ge=0, le=6)
    box: bool = False
    lines: int = Field(2, ge=1, le=3)
    intensity: int = Field(100, ge=0, le=100)
    fade_ms: int = Field(0, ge=0, le=300)
    warmth: float = Field(0, ge=-0.06, le=0.06)
    right: float = Field(default=0.92, ge=0, le=1)
    anchor: float = Field(default=0.5, ge=0, le=1)
    y: float = Field(default=0.5, ge=0, le=1)
    cues: list[Cue] = Field(default_factory=list, max_length=20000)
    smart_captions: bool = False
    question_boundaries: bool = False
    burn: bool = True
    style: CaptionStyle = "Clean"

    @model_validator(mode="before")
    @classmethod
    def caption_defaults(cls, values):
        if isinstance(values, dict) and isinstance(values.get("style"), str):
            return {**CAPTION_DEFAULTS.get(values["style"], {}), **values}
        return values

    font: Literal["Arial", "Segoe UI", "Tahoma", "Verdana"] = "Arial"
    outline: int = Field(default=3, ge=1, le=8)
    words_per_cue: int = Field(default=5, ge=1, le=8)
    size: int = Field(default=48, ge=24, le=78)
    margin: int = Field(default=250, ge=100, le=760)
    color: str = Field(default="#FFE34F", pattern="^#[0-9a-fA-F]{6}$")
    hook: str = Field(default="", max_length=85)
    accept_hook: bool = False
    cuts: list[tuple[int, int]] = Field(default_factory=list, max_length=40)
    zoom: int | None = None
    candidate: str | None = None
    metadata: dict[Literal["TikTok", "Reels", "Shorts"], str] = {}
    crf: int = Field(default=19, ge=15, le=28)
    track: int = Field(default=0, ge=0)

    @model_validator(mode="after")
    def timeline(self):
        if 2 * self.fade_ms > self.length():
            raise ValueError("Shorten the fade to fit this clip.")
        cursor = self.start
        for a, b in self.cuts + [(self.end, self.end + 1)]:
            if a - cursor < 200 or b <= a:
                raise ValueError("Keep at least 200 ms between cuts and at edges.")
            cursor = b
        cursor = 0
        for cue in self.cues:
            if cue.start < cursor or cue.end <= cue.start:
                raise ValueError("Check caption order and duration.")
            cursor = cue.end
            if any(cue.word and a < cue.end and b > cue.start for a, b in self.cuts):
                raise ValueError("Cut crosses a timed word.")
            if (
                self.preset
                and cue.word
                and (cue.start < self.start < cue.end or cue.start < self.end < cue.end)
            ):
                raise ValueError("Move the boundary to the edge of the spoken word.")
        if self.layout == "stream" and not self.camera:
            raise ValueError("Select a webcam region.")
        if self.events and self.layout not in ("stage", "stream", "crop", "track"):
            raise ValueError("Remove zoom events for this layout.")
        if self.events and self.zoom is not None:
            raise ValueError("Use either a manual emphasis point or the planned events.")
        last = 0
        for event in self.events:
            t = self.output_time(event.at)
            if t is None or t - event.ramp < last or t + event.hold + event.ramp > self.length():
                raise ValueError("Remove overlapping zoom events or move them inside retained video.")
            last = t + event.hold + event.ramp
        return self

    def output_time(self, t):
        elapsed = 0
        for a, b in self.spans():
            if a <= t < b:
                return elapsed + t - a
            elapsed += b - a
        return None

    def spans(self):
        return list(
            zip([self.start] + [b for _, b in self.cuts], [a for a, _ in self.cuts] + [self.end])
        )

    def length(self):
        return sum(b - a for a, b in self.spans())


def probe(path, decode=True):
    data = json.loads(
        capture([PROBE, "-v", "error", *SAFE, "-show_format", "-show_streams", "-of", "json", str(path)])
    )
    streams = data.get("streams", [])
    video = next(
        (
            v
            for v in streams
            if v["codec_type"] == "video" and not v.get("disposition", {}).get("attached_pic")
        ),
        None,
    )
    if not video or not video.get("width"):
        raise ValueError("No usable video stream.")
    audio = [s for s in streams if s["codec_type"] == "audio"]
    duration = round(float(video.get("duration") or data["format"].get("duration") or 0) * 1000)
    if duration <= 0:
        raise ValueError("Unknown source duration.")
    rotation = next((s["rotation"] for s in video.get("side_data_list", []) if "rotation" in s), 0)
    w, h = video["width"], video["height"]
    if abs(rotation) % 180:
        w, h = h, w
    if decode:
        frame = capture(
            [
                FF,
                "-v",
                "error",
                "-xerror",
                *SAFE,
                "-i",
                str(path),
                "-map",
                f"0:{video['index']}",
                "-frames:v",
                "1",
                "-vf",
                "scale=32:32",
                "-f",
                "rawvideo",
                "-",
            ]
        )
        if not frame:
            raise ValueError("No decodable frames.")
    return dict(
        width=w,
        height=h,
        duration=duration,
        rotation=rotation,
        video=video["index"],
        fps=video.get("avg_frame_rate"),
        codec=video.get("codec_name"),
        pixel=video.get("pix_fmt"),
        audio=[s.get("codec_name") for s in audio],
        audio_ms=[round(float(s.get("duration") or 0) * 1000) for s in audio],
        format=data["format"]["format_name"],
    )


def mapped(plan):
    offset = 0
    for a, b in plan.spans():
        for cue in plan.cues:
            x, y = max(a, cue.start), min(b, cue.end)
            if y > x:
                yield Cue(start=offset + x - a, end=offset + y - a, text=cue.text, word=cue.word)
        offset += b - a


def stamp(t, ass=False):
    if ass:
        t = t // 10 * 10
    s, ms = divmod(t, 1000)
    m, s = divmod(s, 60)
    h, m = divmod(m, 60)
    return f"{h}:{m:02}:{s:02}.{ms // 10:02}" if ass else f"{h:02}:{m:02}:{s:02},{ms:03}"


def escape(text):
    return (
        text.replace("\\", "＼")
        .replace("{", "｛")
        .replace("}", "｝")
        .replace("\r", "")
        .replace("\n", r"\N")
    )


def captions(plan, folder, center=None):
    if center is not None:
        # Leave room for stroke and shadow in the narrowest (86px) lane.
        plan = plan.model_copy(update={"size": min(plan.size, 140 // plan.lines)})
    size = plan.size
    bold = plan.style == "Bold"
    modern = plan.style in CAPTION_DEFAULTS
    weight = 0 if plan.style == "Clean V1" else -1
    # ASS positions use the same portrait grid for draft and full-size renders.
    margin = max(210, plan.margin) if modern else plan.margin
    scaling = "ScaledBorderAndShadow: yes\n" if modern else ""

    def ass_color(color):
        return "&H" + color[5:7] + color[3:5] + color[1:3]

    primary = ass_color(plan.primary)
    mix = plan.intensity / 100
    highlight = "#" + "".join(
        f"{round(int(plan.primary[i : i + 2], 16) * (1 - mix) + int(plan.color[i : i + 2], 16) * mix):02x}"
        for i in (1, 3, 5)
    )
    tint = ass_color(highlight) + "&"
    border = 3 if plan.box else 1
    lines = [
        f"""[Script Info]
ScriptType: v4.00+
PlayResX: 720
PlayResY: 1280
{scaling}WrapStyle: 0
[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Main,{plan.font},{size},{primary},&H00FFFFFF,&H00101010,&H90000000,{weight},0,0,0,100,100,0,0,{border},{plan.outline + 2 if bold else plan.outline},{plan.shadow},2,52,52,{margin},1
[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text"""
    ]

    def line(a, b, text):
        if b // 10 > a // 10:
            if center is not None and not text.startswith(r"{\an8"):
                text = rf"{{\an5\pos(360,{center})}}" + text
            lines.append(f"Dialogue: 0,{stamp(a, True)},{stamp(b, True)},Main,,0,0,0,,{text}")

    if plan.accept_hook and plan.hook:
        line(0, min(plan.length(), 3000), r"{\an8\fs46\pos(360,130)}" + escape(plan.hook))
    srt = []
    for i, group in enumerate(groups(mapped(plan), plan.words_per_cue * plan.lines, plan), 1):
        a, b = group[0].start, group[-1].end

        def separator(k):
            if not k or (
                plan.smart_captions
                and group[0].word
                and (
                    (group[k].text == "%" and group[k - 1].text[-1].isdigit())
                    or (
                        group[k].text.startswith("-")
                        and group[k].text[1:2].isalpha()
                        and group[k - 1].text[-1].isalpha()
                        and group[k - 1].end == group[k].start
                    )
                )
            ):
                return ""
            return " "

        text = "".join(separator(k) + c.text for k, c in enumerate(group))
        srt.append(f"{i}\n{stamp(a)} --> {stamp(b)}\n{text}\n\n")
        if not plan.burn:
            continue
        if len(group) == 1 and not group[0].word:
            # Preserve phrase timing. Wrapping tokens here does not imply per-word timestamps.
            group = [group[0].model_copy(update={"text": token}) for token in text.split()]
        size = plan.size
        if modern:
            for size in range(plan.size, 23, -1):
                rows = balanced_rows(group, plan, size)
                if rows:
                    break
            else:
                raise ValueError(
                    "Caption exceeds the safe area. Split the cue or increase the line limit."
                )
        else:
            rows = wrap(group, plan)

        def formatted(active=None):
            output = []
            for row in rows:
                tokens = []
                for k in row:
                    token = escape(group[k].text)
                    if plan.style == "Impact":
                        token = token.upper()
                    if k == active:
                        if modern:
                            duration = min(120, max(1, (group[k].end - group[k].start) // 2))
                            effect = rf"\t(0,{duration},\c{tint})"
                            if plan.style != "Clean V1" and plan.intensity:
                                effect = rf"\c{tint}\bord{plan.outline + 2}\t(0,{duration},\bord{plan.outline})"
                            token = "{" + effect + "}" + token + rf"{{\r\fs{size}}}"
                        else:
                            token = r"{\c" + tint + "}" + token + r"{\c" + primary + "&}"
                    tokens.append(token)
                output.append(
                    "".join(
                        (separator(k) if n else "") + token
                        for n, (k, token) in enumerate(zip(row, tokens))
                    )
                )
            prefix = rf"{{\q2\fs{size}}}" if modern else ""
            return prefix + r"\N".join(output)

        if len(rows) > plan.lines and not group[0].word:
            # Phrase imports have no reliable internal boundaries. Scale modestly where possible.
            for size in range(plan.size - 2, 23, -2):
                rows = wrap(group, plan.model_copy(update={"size": size}))
                if len(rows) <= plan.lines:
                    line(a, b, r"{\fs" + str(size) + "}" + formatted())
                    break
            else:
                raise ValueError(
                    "Phrase exceeds the configured lines. Split it using real timings or increase words and lines."
                )
            continue
        if len(rows) > plan.lines:
            raise ValueError("Caption too long. Split the phrase or increase the line limit.")
        if (modern or plan.style in ("Highlight", "Gaming")) and group[0].word:
            for j, w in enumerate(group):
                line(
                    w.start,
                    w.end,
                    formatted(j),
                )
                if j + 1 < len(group):
                    line(w.end, group[j + 1].start, formatted())
        else:
            line(a, b, formatted())
    (folder / "text.ass").write_text("\n".join(lines), encoding="utf-8-sig")
    (folder / "text.srt").write_text("".join(srt), encoding="utf-8-sig")
    return len(lines) > 1


LINK_WORDS = set(
    "a an the to of in on for and or with at from our my this в во на к с со по из и а но для от у о".split()
)


WEAK_END = LINK_WORDS | set(
    "is are was were be will can not no your his her their its about by than or that "
    "не ни за под над его её их как что чтобы или при без до об".split()
)


def split_penalty(left, right):
    token = left.text.casefold()
    if left.text.endswith((",", ";", ":")):
        return 0
    if right.text.startswith(("%", "°", "-")) or (
        left.text[-1].isdigit()
        and right.text.casefold().rstrip(".,")
        in {"cm", "mm", "km", "centimeters", "inches", "см", "км", "мм"}
    ):
        return 60
    if left.text[0].isupper() and right.text[0].isupper():
        return 14
    return 18 if token in WEAK_END else 0


def glyph_units(text, plan):
    # Conservative advances in ASS font-size units. Reserve extra room for wide faces.
    if plan.style == "Impact":
        text = text.upper()
    units = sum(
        1.08
        if c in "MWШЩЖЮЫФшщжюмы@%—"
        else 0.82
        if c.isupper() or c in "mw"
        else 0.35
        if c in "ijl.,:;!' "
        else 0.62
        for c in text
    )
    return units * (1.13 if plan.font == "Verdana" else 1)


def balanced_rows(group, plan, size):
    widths = [glyph_units(w.text, plan) * size for w in group]
    n = len(group)
    limit = 568 - 2 * (plan.outline + plan.shadow)
    for count in range(1, plan.lines + 1):
        if n > count * plan.words_per_cue:
            continue
        best, score = None, float("inf")
        for cuts in combinations(range(1, n), count - 1):
            spans = list(zip((0, *cuts), (*cuts, n)))
            if any(b - a > plan.words_per_cue for a, b in spans):
                continue
            lengths = [sum(widths[a:b]) + (b - a - 1) * size * 0.32 for a, b in spans]
            if max(lengths) > limit:
                continue
            cost = max(lengths) - min(lengths)
            if plan.smart_captions:
                cost += sum(12 * split_penalty(group[b - 1], group[b]) for b in cuts)
            else:
                cost += sum(190 for b in cuts if group[b - 1].text.lower() in LINK_WORDS)
            cost += sum(85 for a, b in spans if b - a == 1)
            if cost < score:
                best, score = [range(a, b) for a, b in spans], cost
        if best:
            return best
    return None


def phrases(cues, plan, limit):
    # Optimize within each sentence so a full first card doesn't strand the last word.
    limit = min(limit, {"Impact": 4, "Creator": 6, "Clean V1": 8}[plan.style])

    def partition(words):
        n = len(words)
        costs, stops = [0] * (n + 1), [0] * n
        for i in reversed(range(n)):
            costs[i] = float("inf")
            for j in range(i + 1, min(n, i + limit) + 1):
                part = words[i:j]
                duration = part[-1].end - part[0].start
                if j > i + 1 and (duration > 3000 or not balanced_rows(part, plan, plan.size)):
                    break
                cost = costs[j] + 10 + (8 if duration < 440 else 0)
                if len(part) == 1:
                    cost += 12
                if j < n:
                    if plan.smart_captions:
                        cost += split_penalty(part[-1], words[j])
                        if duration < 650:
                            cost += 10
                        if words[j].start - part[-1].end >= 260:
                            cost -= 5
                    elif part[-1].text.lower() in LINK_WORDS:
                        cost += 16
                    if part[-1].text.endswith((",", ":", ";")) or words[j].start - part[-1].end >= 180:
                        cost -= 5
                if cost < costs[i]:
                    costs[i], stops[i] = cost, j
        i = 0
        while i < n:
            yield words[i : stops[i]]
            i = stops[i]

    words = []
    joins = set()
    if plan.smart_captions:
        elapsed = 0
        for a, b in plan.spans()[:-1]:
            elapsed += b - a
            joins.add(elapsed)
    for cue in cues:
        if words and (
            not cue.word
            or any(words[-1].end <= cut <= cue.start for cut in joins)
            or cue.start - words[-1].end > 360
            or words[-1].text.rstrip('”"»').endswith((".", "?", "!", "…"))
        ):
            yield from partition(words)
            words = []
        if cue.word:
            words.append(cue)
        else:
            yield [cue]
    yield from partition(words)


def wrap(group, plan):
    rows = [[]]
    width = 0
    for i, word in enumerate(group):
        # Conservative glyph-width estimate, identical for both resolutions.
        length = sum(0.87 if c.isupper() or c in "шщжмыMW" else 0.57 for c in word.text) * plan.size
        if rows[-1] and (width + length > 590 or len(rows[-1]) >= plan.words_per_cue):
            rows.append([])
            width = 0
        rows[-1].append(i)
        width += length + plan.size * 0.28
    return rows


def groups(cues, limit=5, plan=None):
    if plan and plan.question_boundaries:
        cues = list(cues)
        start = 0
        for i in range(2, len(cues) - 1):
            if i - start < 2 or cues[i].text not in {"Are", "Do", "Did", "Can", "Would", "Have"}:
                continue
            if cues[i + 1].text not in {"you", "we", "they", "I"}:
                continue
            # Require a nearby question end in continuous word-level speech.
            for j in range(i, min(i + 12, len(cues))):
                if not cues[j].word or cues[j].start - cues[j - 1].end > 360:
                    break
                if cues[j].text.endswith("?"):
                    yield from _groups(cues[start:i], limit, plan)
                    cards = list(_groups(cues[i : j + 1], limit, plan))
                    if len(cards) > 1 and len(cards[-1]) == 1 and len(cards[-2]) >= 3:
                        pair = cards[-2][-1:] + cards[-1]
                        if len(list(_groups(pair, limit, plan))) == 1:
                            cards[-1].insert(0, cards[-2].pop())
                    yield from cards
                    start = j + 1
                    break
                if cues[j].text.endswith((".", "!", "…")):
                    break
        cues = cues[start:]
    yield from _groups(cues, limit, plan)


def _groups(cues, limit, plan):
    if plan and plan.style in CAPTION_DEFAULTS:
        yield from phrases(cues, plan, limit)
        return
    group = []
    for cue in cues:
        if group and (
            not cue.word
            or not group[-1].word
            or cue.start - group[-1].end > 360
            or len(group) >= limit
            or (plan and len(wrap(group + [cue], plan)) > plan.lines)
            or sum(len(w.text) + 1 for w in group) + len(cue.text) > 31
            or group[-1].text.endswith((".", "?", "!", ",", ";", ":"))
        ):
            yield group
            group = []
        group.append(cue)
    if group:
        yield group


def fallback(plan, actual):
    if plan.speaker_auto and actual == "speaker":
        return False
    return actual not in (("grid", "split") if plan.layout == "group" else (plan.layout,))


def check_render(tmp, plan, actual, timed, report):
    def measurements(name):
        log = tmp / name
        if not log.exists():
            return []
        return [
            (float(t), int(v))
            for t, v in re.findall(r"pts_time:([\d.e+-]+)\s+lavfi\.[\w.]+=(\d+)", log.read_text())
        ]

    overlay_frames = 0
    if timed:
        overlay_frames = sum(v > 2 for _, v in measurements("captions.log"))
        if not overlay_frames:
            raise ValueError("No visible caption pixels. Check text, font, timing and placement.")
    zooms = 0
    if plan.events:
        widths = [
            (float(t), int(w))
            for t, w in re.findall(
                r"pts_time:\s*([\d.e+-]+).*? s:(\d+)x", (tmp / "error.log").read_text(errors="replace")
            )
        ]
        baseline = min((v for t, v in widths), default=0)
        for event in plan.events:
            at = plan.output_time(event.at) / 1000
            if not any(at <= t <= at + event.hold / 1000 and v > baseline for t, v in widths):
                raise ValueError("Zoom did not change the frame size. Check layout and increase scale.")
            zooms += 1
    report("Decoding output", 0, 0)
    capture(
        [
            FF,
            "-v",
            "error",
            "-xerror",
            "-i",
            "video.mp4",
            "-vf",
            "blackdetect=d=0.35:pic_th=0.99:pix_th=0.05,metadata=mode=print:file=black.log",
            "-f",
            "null",
            "-",
        ],
        cwd=tmp,
        timeout=max(60, plan.length() / 500),
    )
    black = []
    for kind, at in re.findall(r"lavfi.black_(start|end)=([\d.e+-]+)", (tmp / "black.log").read_text()):
        if kind == "start":
            black.append([float(at), plan.length() / 1000])
        elif black:
            black[-1][1] = float(at)
    dark = [a for a, b in black if b - a >= 0.35]
    warnings = []
    if dark:
        warnings.append("Check possible black frames at " + ", ".join(f"{t:.2f}s" for t in dark[:8]))
    if plan.zoom is not None and (actual != "crop" or plan.output_time(plan.zoom) is None):
        warnings.append("Manual emphasis requires a retained crop frame.")
    if fallback(plan, actual):
        warnings.append("Unstable tracking. Review the full-frame fallback.")
    if plan.preset and not plan.burn:
        warnings.append("Speech captions disabled by editor.")
    return dict(
        decoded=True,
        caption_frames=overlay_frames,
        zoom_events=zooms,
        cut_count=len(plan.cuts),
        leveled=plan.level,
        warnings=warnings,
    )


def render(project, plan, preview, job, report, revision=None):
    from .framing import compose

    folder = DATA / project["id"]
    source = folder / "source"
    m = project["media"]
    w = 360 if preview else plan.width
    h = w * 16 // 9
    audio = bool(m["audio"])
    if plan.end > m["duration"] or plan.track >= max(1, len(m["audio"])):
        raise ValueError("Invalid bounds or track.")
    if shutil.disk_usage(folder).free < 50_000_000 + plan.length() * 1500:
        raise ValueError("Insufficient disk space.")
    with tempfile.TemporaryDirectory(dir=folder) as tmp:
        tmp = Path(tmp)
        layout, actual, center = compose(plan, w, h, source, report)
        overlay = captions(plan, tmp, center)
        graph = []
        video_parts = audio_parts = ""
        elapsed = 0
        args = [
            FF,
            "-nostdin",
            "-v",
            "info" if plan.events else "error",
            "-xerror",
            "-progress",
            "progress.txt",
            "-filter_complex_threads",
            "2",
        ]
        for i, (a, b) in enumerate(plan.spans()):
            duration = (b - a) / 1000
            args.extend(
                ["-ss", str(a / 1000), "-t", str(duration), "-threads", "2", *SAFE, "-i", str(source)]
            )
            count = round((elapsed + b - a) * 0.03) - round(elapsed * 0.03)
            elapsed += b - a
            graph.append(
                f"[{i}:{m['video']}]fps=30:start_time=0,tpad=stop_mode=clone:stop=2,trim=end_frame={count},setpts=PTS-STARTPTS[v{i}]"
            )
            video_parts += f"[v{i}]"
            if audio:
                graph.append(
                    f"[{i}:a:{plan.track}]aresample=48000:async=1:first_pts=0,apad,atrim=duration={duration},asetpts=PTS-STARTPTS[a{i}]"
                )
                audio_parts += f"[a{i}]"
        graph.append(video_parts + f"concat=n={len(plan.spans())}:v=1:a=0,setpts=N/(30*TB)[joined]")
        if audio:
            graph.append(audio_parts + f"concat=n={len(plan.spans())}:v=0:a=1[audio]")
        if audio and plan.level:
            # Integrated loudness is undefined on very short digital silence.
            normalizer = (
                "dynaudnorm=f=100:g=5:p=.89:m=2:r=.16:t=.01"
                if plan.length() < 3000
                else "loudnorm=I=-16:TP=-1.5:LRA=11"
            )
            graph.append(
                f"[audio]{normalizer},aresample=48000,asetpts=N/SR/TB,apad,atrim=end_sample={plan.length() * 48}[leveled]"
            )
        grade = f",colorbalance=rm={plan.warmth}:bm={-plan.warmth}:pl=1" if plan.warmth else ""
        if plan.fade_ms:
            length = plan.fade_ms / 1000
            grade += (
                f",fade=t=in:d={length},fade=t=out:st={(plan.length() - plan.fade_ms) / 1000}:d={length}"
            )
        timed = plan.burn and any(mapped(plan))
        if plan.preset and plan.burn and not timed:
            raise ValueError(
                "No captions inside this edit. Check timing or disable subtitles explicitly."
            )
        chain = "[joined]" + layout + grade + ",format=yuv420p"
        if timed:
            if not overlay:
                raise ValueError("No visible caption events. Check subtitle timing.")
            # Compare before/after the speech overlay, independent of the approved headline.
            speech = [
                s
                for s in (tmp / "text.ass").read_text("utf-8-sig").splitlines()
                if r"{\an8\fs46\pos(360,130)}" not in s
            ]
            (tmp / "speech.ass").write_text("\n".join(speech), encoding="utf-8-sig")
            graph.append(chain + ",split[original][paint]")
            graph.append("[paint]ass=speech.ass,split[subbed][proof]")
            graph.append(
                "[original][proof]blend=all_mode=difference,signalstats,metadata=mode=print:key=lavfi.signalstats.YMAX:file=captions.log,nullsink"
            )
            chain = "[subbed]null"
            if plan.accept_hook and plan.hook:
                titles = [
                    s
                    for s in (tmp / "text.ass").read_text("utf-8-sig").splitlines()
                    if not s.startswith("Dialogue:") or r"{\an8\fs46\pos(360,130)}" in s
                ]
                (tmp / "hook.ass").write_text("\n".join(titles), encoding="utf-8-sig")
                chain += ",ass=hook.ass"
        elif overlay:
            chain += ",ass=text.ass"
        graph.append(chain + "[out]")
        (tmp / "filters.txt").write_text(";".join(graph), encoding="utf8")
        args += ["-/filter_complex", "filters.txt", "-map", "[out]"]
        if audio:
            args += ["-map", "[leveled]" if plan.level else "[audio]", "-c:a", "aac", "-b:a", "160k"]
        args += [
            "-map_metadata",
            "-1",
            "-c:v",
            "libx264",
            "-threads",
            "4",
            "-crf",
            str(25 if preview else plan.crf),
            "-preset",
            "veryfast",
            "-movflags",
            "+faststart",
            "video.mp4",
        ]
        report("Encoding", 0, plan.length())
        with (tmp / "error.log").open("wb") as err:
            proc = subprocess.Popen(args, cwd=tmp, stdout=subprocess.DEVNULL, stderr=err)
            try:
                pos = 0
                while proc.poll() is None:
                    time.sleep(0.2)
                    progress = tmp / "progress.txt"
                    if progress.exists():
                        with progress.open("rb") as f:
                            f.seek(max(0, progress.stat().st_size - 2048))
                            for item in f.read().splitlines():
                                if item.startswith(b"out_time_us=") and item[12:].isdigit():
                                    pos = int(item[12:]) // 1000
                    report("Encoding", min(pos, plan.length()), plan.length())
            finally:
                if proc.poll() is None:
                    proc.kill()
                proc.wait()
        if proc.returncode:
            shutil.copyfile(tmp / "error.log", folder / (job + ".log"))
            raise ValueError("FFmpeg failed. Check local job log and source tracks.")
        report("Verifying", 0, 0)
        out = tmp / "video.mp4"
        info = probe(out)
        info["layout"] = actual
        info["fallback"] = fallback(plan, actual)
        if (
            (info["width"], info["height"], info["codec"], info["pixel"], info["audio"])
            != (w, h, "h264", "yuv420p", ["aac"] if audio else [])
            or abs(info["duration"] - plan.length()) > 80
            or (audio and abs(info["audio_ms"][0] - plan.length()) > 85)
        ):
            raise ValueError("Output failed FFprobe validation. Review cuts and source.")
        info.update(check_render(tmp, plan, actual, timed, report))
        info["leveled"] = audio and plan.level
        with out.open("rb") as f:
            info["sha256"] = hashlib.file_digest(f, "sha256").hexdigest()
        atomic(
            tmp / "manifest.json",
            dict(
                plan=plan.model_dump(),
                source=project["sha"],
                output=info,
                job=job,
                revision=revision["id"] if revision else None,
                context=json.loads(revision["context"]) if revision else {},
            ),
        )
        dest = folder / job
        dest.mkdir(exist_ok=True)
        for name in ["text.srt", "text.ass", "manifest.json", "video.mp4"]:
            (tmp / name).replace(dest / name)
        return info
