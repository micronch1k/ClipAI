import math
import os
import re
from pathlib import Path
from typing import Literal

import cv2
import numpy as np
from pydantic import Field

from .automatic import Settings
from .core import DATA, FF, SAFE, atomic, capture, db, digest, read
from .media import Cue, Strict, groups, probe, stamp
from .queue import Wait

cv2.setNumThreads(1)
cv2.ocl.setUseOpenCL(False)


class Options(Strict):
    # Older consent-bearing jobs were exclusively Gemini.
    provider: Literal["local", "gemini", "groq"] = "gemini"
    editing: Settings = Field(default_factory=Settings)
    offline_search: bool = False
    local_range: tuple[int, int] | None = None
    model: Literal["tiny", "base", "small", "medium"] = "base"
    language: Literal["auto", "ru", "en"] = "auto"
    track: int = Field(0, ge=0)
    download: bool = False
    consent: bool = False
    images: bool = False
    refine: bool = False
    profile: str = "baseline"
    minimum: int = Field(15, ge=1, le=300)
    maximum: int = Field(90, ge=2, le=600)
    audience: str = Field("", max_length=500)


def detector():
    # OpenCV's native path reader fails on some Cyrillic Windows paths.
    xml = Path(cv2.data.haarcascades, "haarcascade_frontalface_default.xml").read_text()
    fs = cv2.FileStorage(xml, cv2.FILE_STORAGE_MEMORY | cv2.FILE_STORAGE_READ)
    cascade = cv2.CascadeClassifier()
    if not cascade.read(fs.getFirstTopLevelNode()):
        raise ValueError("Face detector unavailable.")
    return cascade


def frames(source, a, b, rate=1, panels=False):
    # Limit each raw proxy buffer to 20 seconds. Coordinates are normalized.
    try:
        cascade = detector()
    except (OSError, ValueError, cv2.error):
        # Motion evidence and full-frame editing still work without a cascade.
        cascade = None
    m = probe(source, decode=False)
    factor = (768 if panels else 416 if rate > 1 else 320) / max(m["width"], m["height"])
    width, height = max(1, round(m["width"] * factor)), max(1, round(m["height"] * factor))
    last = None
    for pos in range(a, b, 20000):
        data = capture(
            [
                FF,
                "-v",
                "error",
                "-ss",
                str(pos / 1000),
                "-t",
                str(min(b - pos, 20000) / 1000),
                *SAFE,
                "-i",
                str(source),
                "-vf",
                f"fps={rate}:round=up,scale={width}:{height},format=gray",
                "-an",
                "-f",
                "rawvideo",
                "-",
            ],
            timeout=120,
        )
        for index, img in enumerate(np.frombuffer(data, dtype=np.uint8).reshape(-1, height, width)):
            at = pos + round(index * 1000 / rate)
            if at >= min(b, pos + 20000):
                break
            activity = round(float(cv2.absdiff(last, img).mean() / 255), 3) if last is not None else None
            boxes = []
            if cascade is not None:
                try:
                    if panels:
                        boxes = cascade.detectMultiScale(img, 1.1, 5, minSize=(28, 28))
                    else:
                        boxes = cascade.detectMultiScale(img, 1.12, 5, minSize=(17, 17))
                    if rate > 1 and not len(boxes):
                        boxes = cascade.detectMultiScale(
                            cv2.equalizeHist(img), 1.08, 6, minSize=(22, 22)
                        )
                except cv2.error:
                    cascade = None
            faces = sorted(
                [
                    [
                        round(float(x + w / 2) / width, 4),
                        round(float(y + h / 2) / height, 4),
                        round(float(w) / width, 3),
                        round(float(h) / height, 3),
                    ]
                    for x, y, w, h in boxes
                ]
            )
            sample = dict(
                at=at,
                faces=faces,
                activity=activity,
                scene=bool(activity and activity > 0.23),
            )
            if panels:
                from .panels import panel_evidence

                sample["panels"] = panel_evidence(img)
            yield sample
            last = img


def still_interval(source, a, b):
    """Require visual evidence of stillness, including small moving objects."""
    try:
        raw = capture(
            [
                FF,
                "-v",
                "error",
                "-ss",
                str((a - 100) / 1000),
                "-t",
                str((b - a + 200) / 1000),
                *SAFE,
                "-i",
                str(source),
                "-vf",
                "fps=10,scale=192:108,format=gray",
                "-an",
                "-f",
                "rawvideo",
                "-",
            ]
        )
        images = np.frombuffer(raw, np.uint8).reshape(-1, 108, 192)
    except ValueError:
        return False
    if len(images) < (b - a + 200) // 100:
        return False
    # Compare to the initial frame as well as the last sample to catch slow
    # placement and brief motion that returns to the original position.
    for i in range(1, len(images)):
        for ref in (images[0], images[i - 1]):
            diff = cv2.absdiff(images[i], ref)
            if diff.mean() > 4 or cv2.blur(diff, (16, 16)).max() > 18:
                return False
    return True


def audio(source, a, b, track):
    raw = capture(
        [
            FF,
            "-v",
            "error",
            "-ss",
            str(a / 1000),
            "-t",
            str((b - a) / 1000),
            *SAFE,
            "-i",
            str(source),
            "-map",
            f"0:a:{track}",
            "-af",
            "aresample=16000:async=1:first_pts=0",
            "-ac",
            "1",
            "-f",
            "f32le",
            "-",
        ],
        timeout=180,
    )
    return np.frombuffer(raw, dtype="<f4").copy()


def levels(samples, a):
    for i in range(0, len(samples), 1600):
        rms = float(np.sqrt(np.mean(np.square(samples[i : i + 1600]))))
        yield [a + i // 16, round(20 * math.log10(max(rms, 0.000001)), 1)]


def load_model(opts, *, model_root=None):
    os.environ["HF_HOME"] = str(DATA / "hf")
    os.environ["HF_HUB_DISABLE_TELEMETRY"] = "1"
    os.environ["HF_HUB_DISABLE_XET"] = "1"
    from faster_whisper import WhisperModel

    for offline in [True, False] if opts.download else [True]:
        try:
            return WhisperModel(
                opts.model,
                device="cpu",
                compute_type="int8",
                cpu_threads=4,
                download_root=str(model_root or DATA / "models"),
                local_files_only=offline,
            )
        except Exception:
            pass
    raise Wait(
        "WAITING_FOR_INPUT",
        "Model unavailable. Allow a first download and start a new analysis or check the local model cache.",
    )


def recognize(model, samples, language, a, b, report, total):
    segments, info = model.transcribe(
        samples,
        language=None if language == "auto" else language,
        vad_filter=True,
        word_timestamps=True,
        condition_on_previous_text=False,
    )
    words = []
    for seg in segments:
        report("Transcribing", min(b, a + round(seg.end * 1000)), total)
        if not seg.words:
            start, end = max(a, a + round(seg.start * 1000)), min(b, a + round(seg.end * 1000))
            if seg.text.strip() and end > start:
                words.append(
                    dict(start=start, end=end, text=seg.text.strip(), word=False, confidence=None)
                )
            continue
        for w in seg.words:
            x = max(a, a + round(w.start * 1000))
            y = min(b, a + round(w.end * 1000))
            if w.word.strip() and x == y and words and words[-1]["end"] == x:
                prev = words[-1]
                prev.update(text=prev["text"] + w.word, word=False, confidence=None)
            elif w.word.strip() and x < y:
                words.append(
                    dict(start=x, end=y, text=w.word.strip(), word=True, confidence=w.probability)
                )
    return words, info.language


def merge(words, chunk, start, end):
    for w in chunk:
        if not start <= (w["start"] + w["end"]) / 2 < end:
            continue
        if words:
            prev = words[-1]
            if w["start"] < prev["end"] and w["text"].casefold() == prev["text"].casefold():
                continue
            w = {**w, "start": max(prev["end"], w["start"])}
        if w["start"] < w["end"]:
            words.append(w)


def sentences(words, vol, visual):
    result = []
    first = 0
    vi = ai = 0
    for i, w in enumerate(words):
        gap = words[i + 1]["start"] - w["end"] if i + 1 < len(words) else 10000
        a = words[first]["start"]
        b = w["end"]
        if gap < 650 and not re.search(r"[.!?…]$", w["text"]) and b - a < 12000:
            continue
        group = words[first : i + 1]
        opening = [x["confidence"] for x in group[:3] if x.get("confidence") is not None]
        while ai < len(vol) and vol[ai][0] < a:
            ai += 1
        while vi < len(visual) and visual[vi]["at"] < a:
            vi += 1
        dbs = [level for t, level in vol[ai : ai + 150] if t < b]
        images = [x for x in visual[vi : vi + 16] if x["at"] < b]
        result.append(
            dict(
                id=len(result),
                opening_confidence=round(sum(opening) / len(opening), 2) if len(opening) == 3 else None,
                start=a,
                end=b,
                text=" ".join(x["text"] for x in group),
                wpm=round(60000 * len(group) / (b - a)),
                density=round(sum(x["end"] - x["start"] for x in group) / (b - a), 2),
                pause_after=gap if i + 1 < len(words) else None,
                level_db=round(float(np.mean(dbs)), 1) if dbs else None,
                peak_db=max(dbs, default=None),
                peak_at=vol[ai + dbs.index(max(dbs))][0] if dbs else None,
                faces=max((len(x["faces"]) for x in images), default=None),
                activity=max((x["activity"] for x in images if x["activity"] is not None), default=None),
                scene=any(x["scene"] for x in images),
            )
        )
        first = i + 1
    return result


def pauses(words, vol):
    """One quiet interior per gap. Never bridge missing or active 100 ms bins."""
    lookup = dict(vol)
    origin = next(iter(lookup), 0) % 100
    result = []
    for left, right in zip(words, words[1:]):
        a, b = left["end"] + 200, right["start"] - 200
        if b - a <= 400 or right["start"] - left["end"] > 5000:
            continue
        # Leave a full bin beside any activity, including untranscribed speech.
        start = None
        best = 400
        interval = None
        first = (a - origin) // 100 * 100 + origin
        for t in range(first - 100, b + 100, 100):
            if not lookup.get(t, 0) < -42:
                start = None
                continue
            if start is None:
                start = max(a, t + 100)
            end = min(b, t)
            if end - start > best:
                best = end - start
                interval = [start, end]
        if interval:
            result.append(interval)
    return result


def analyze(p, args, report):
    opts = Options.model_validate(args["options"])
    folder = DATA / p["id"]
    source = folder / "source"
    key = digest(["local5", p["sha"], opts.language, opts.model, opts.track])
    chunks = folder / key
    chunks.mkdir(exist_ok=True)
    key = digest(
        [
            key,
            opts.offline_search,
            opts.local_range,
            "selection-v4"
            if opts.offline_search and not opts.local_range
            else ("results4" if opts.offline_search else "results2"),
            opts.consent,
            opts.refine,
            opts.images,
            opts.audience,
            opts.minimum,
            opts.maximum,
            opts.profile,
            args.get("campaign"),
            opts.editing.model_dump(),
        ]
    )
    if opts.consent and opts.provider == "groq":
        key = digest([key, "groq"])
    cache = folder / key
    cache.mkdir(exist_ok=True)
    words, vol, visual = [], [], []
    total = p["media"]["duration"]
    model = None
    language = opts.language
    first, last = opts.local_range or (0, total)
    origin = first // 120000 * 120000
    stop = min(total, ((last + 119999) // 120000) * 120000)

    def progress(stage, pos, _):
        report(stage, min(stop - origin, max(0, pos - origin)), stop - origin)

    for start in range(origin, stop, 120000):
        end = min(total, start + 120000)
        a, b = max(0, start - 3000), min(total, end + 3000)
        progress("Local evidence", start, total)
        path = chunks / f"{start}.json"
        if not path.exists():
            chunk, levels_db = [], []
            if p["media"]["audio"]:
                samples = audio(source, a, b, opts.track)
                levels_db = list(levels(samples, a))
                if len(samples) and np.max(np.abs(samples)) > 0.0001:
                    progress("Loading Whisper", start, total)
                    if model is None:
                        model = load_model(opts)
                    chunk, language = recognize(model, samples, language, a, b, progress, total)
            progress("Sampling frames", start, total)
            atomic(
                path,
                dict(
                    words=chunk,
                    language=language,
                    levels=[v for v in levels_db if start <= v[0] < end],
                    frames=list(frames(source, start, end)),
                ),
            )
        data = read(path)
        language = data["language"]
        merge(words, data["words"], start, end)
        vol.extend(data["levels"])
        visual.extend(data["frames"])
    if opts.provider != "local":
        model = None
    s = sentences(words, vol, visual)
    result = dict(
        words=words,
        chunks=chunks.name,
        local_range=opts.local_range,
        language=language,
        model=opts.model,
        track=opts.track,
        sentences=s,
        pauses=pauses(words, vol),
        candidates=[],
        coverage=None,
        rejections=[],
        limits=[opts.minimum, opts.maximum] if opts.offline_search or opts.consent else None,
        message="Local transcript ready" if words else "No reliable spoken candidates",
    )
    cues = [Cue(**{k: w[k] for k in ("start", "end", "text", "word")}) for w in words]
    (cache / "original.srt").write_text(
        "".join(
            f"{i}\n{stamp(g[0].start)} --> {stamp(g[-1].end)}\n" + " ".join(c.text for c in g) + "\n\n"
            for i, g in enumerate(groups(cues), 1)
        ),
        encoding="utf-8-sig",
    )

    # Keep the active selection (even on a same-key retry) until we have a
    # usable replacement. Successful provider windows are cached independently.
    preserve = bool(opts.consent and p["analysis"] and s)

    def checkpoint():
        if preserve:
            return
        atomic(cache / "analysis.json", result)
        with db(True) as c:
            c.execute("UPDATE projects SET analysis=? WHERE id=?", (key, p["id"]))

    checkpoint()
    interrupted = None
    if opts.local_range and s:
        a, b = opts.local_range
        material = [w for w in words if w["end"] > a and w["start"] < b]
        if not material:
            raise ValueError("No reliable speech in the chosen range.")
        result["candidates"] = [
            dict(
                id=digest([p["sha"], a, b, "manual"]),
                start=material[0]["start"],
                end=material[-1]["end"],
                title="Selected range",
                hook="",
                categories=[],
                evidence=[],
                alternatives=[],
                local=True,
            )
        ]
        result["message"] = "Locally edited selection · unscored"
    elif opts.offline_search and s:
        from .local import find_local

        report("Comparing local moments", 0, 0)
        result["candidates"] = find_local(
            p["sha"],
            s,
            opts.minimum,
            opts.maximum,
            args.get("campaign"),
            opts.audience,
            result["rejections"],
            words=words,
            frames=visual,
        )
        result["message"] = (
            "Offline V4 · editorial points · verify context and campaign rules"
            if result["candidates"]
            else "No strong structural matches. Try a manual range."
        )
    elif opts.consent and s:
        from .selection import discover

        try:
            discover(p, opts, args, result, report, checkpoint)
            preserve = False
            checkpoint()
        except Wait as exc:
            interrupted = exc
            if opts.refine:
                result["candidates"] = [c for c in result["candidates"] if c["prompt"] == "refine_v2"]
            if preserve and not result["candidates"]:
                raise Wait(exc.args[0], exc.args[1] + " Previous analysis retained.") from None
            preserve = False
            result["message"] = "Partial results. " + exc.args[1]
            checkpoint()
    if result["candidates"] and opts.provider == "local" and opts.model == "small":
        from .caption_review import recheck

        try:
            recheck(result, chunks, source, opts, model, report)
        except (OSError, ValueError, RuntimeError):
            result["message"] += " · Caption comparison incomplete. Check source audio."
    del model
    if result["candidates"]:
        from .review import prepare_drafts

        prepare_drafts(p, key, opts, result, vis=visual, report=report, checkpoint=checkpoint)
        checkpoint()
    if interrupted:
        raise interrupted
    report("Analysis complete", total, total)
    return dict(words=len(words), candidates=len(result["candidates"]), message=result["message"])
