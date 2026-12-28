"""Local audiovisual evidence on the source clock, independent of render size and edits."""

from pathlib import Path

import cv2
import numpy as np

from .analysis import audio as extract_audio
from .core import FF, SAFE, atomic, capture, digest, read


def articulation(prev, frame, box):
    # Compare vertical lip motion to the rigid upper face. Normalize by face
    # height so a close listener has no inherent advantage over a distant talker.
    x, y, w, h, *marks = box
    nose = np.array(marks[4:6])
    mouth = (np.array(marks[6:8]) + marks[8:10]) / 2
    points = np.float32(
        [
            anchor + [dx * w, dy * h]
            for anchor in (nose, mouth)
            for dy in (-0.09, -0.045, 0, 0.045, 0.09)
            for dx in (-0.12, 0, 0.12)
        ]
    )
    size = max(7, int(h * 0.11) | 1)
    dest, valid, err = cv2.calcOpticalFlowPyrLK(
        prev, frame, points, None, winSize=(size, size), maxLevel=2
    )
    if not valid.all() or np.median(err) > 16:
        return None
    flow = (dest - points)[:, 1] / h
    base = np.median(flow[:15])
    drift = np.median(abs(flow[:15] - base))
    lip = np.percentile(abs(flow[15:] - base), 75)
    return round(float(np.clip(lip - 1.5 * drift, 0, 0.07)), 5)


def observe(source, a, b, track, detector, height):
    from faster_whisper.vad import get_vad_model

    args = [FF, "-v", "error", "-ss", str(a / 1000), "-t", str((b - a) / 1000), *SAFE, "-i", str(source)]
    audio = extract_audio(source, a, b, track)
    if not len(audio):
        return []
    try:
        vad = get_vad_model()(np.pad(audio, (0, 512 - len(audio) % 512))).flatten()
    except Exception as exc:
        # ONNX Runtime uses provider-specific exception classes.
        raise ValueError("Voice activity unavailable") from exc
    data = capture(
        [
            *args,
            "-vf",
            f"fps=10:start_time=0,scale=640:{height},format=bgr24",
            "-an",
            "-f",
            "rawvideo",
            "-",
        ],
        timeout=90,
    )
    prev = None
    rows = []
    for i, img in enumerate(np.frombuffer(data, np.uint8).reshape(-1, height, 640, 3)):
        gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
        scene = prev is None or cv2.absdiff(gray, prev).mean() > 38
        boxes = detector.detect(img)[1]
        faces = []
        for box in [] if boxes is None else boxes:
            x, y, w, h = map(float, box[:4])
            if h < 42 or w < 25:
                continue
            motion = None if scene else articulation(prev, gray, box)
            faces.append(
                [
                    round((x + w / 2) / 640, 4),
                    round((y + h / 2) / height, 4),
                    round(w / 640, 4),
                    round(h / height, 4),
                    motion,
                ]
            )
        j = i * 1600
        sound = audio[j : j + 1600]
        power = float(np.sqrt(np.mean(sound**2))) if len(sound) else 0
        speech = vad[j // 512 : (j + 1600) // 512]
        rows.append(
            dict(
                at=a + i * 100,
                faces=sorted(faces, key=lambda f: f[0]),
                scene=bool(scene),
                rms=round(power, 6),
                voice=round(float(speech.mean()), 3) if len(speech) else 0,
            )
        )
        prev = gray
    return rows


def evidence(source, plan, media, report):
    height = round(640 * media["height"] / media["width"])
    model = Path(__file__).with_name("yunet") / "yunet.onnx"
    detector = cv2.FaceDetectorYN.create(
        "onnx", np.frombuffer(model.read_bytes(), np.uint8), np.empty(0, np.uint8), (640, height), 0.7
    )
    rows = []
    for a in range(plan.start // 10000 * 10000, plan.end, 10000):
        b = min(a + 10000, media["duration"])
        path = source.parent / (digest(["speaker1", plan.track, a, b, height]) + ".json")
        report("Tracking faces", max(0, a - plan.start), plan.end - plan.start)
        if not path.exists():
            atomic(path, observe(source, a, b, plan.track, detector, height))
        rows.extend(read(path))
    return rows


def candidates(rows):
    """Associate faces locally. Never carry a track across a cut or a long gap."""
    tracks = []
    for row in rows:
        claimed = set()
        if row["scene"] and row["at"] % 10000:
            # A detector chunk boundary is not a camera cut.
            tracks = []
        for f in row["faces"]:
            choices = []
            for i, tr in enumerate(tracks):
                last, g = tr[-1]
                dist = abs(f[0] - g[0]) + abs(f[1] - g[1])
                if (
                    i not in claimed
                    and row["at"] - last["at"] <= 400
                    and dist < 0.105
                    and 0.65 < f[3] / g[3] < 1.55
                ):
                    choices.append((dist, i))
            if not choices:
                tracks.append([])
            i = min(choices)[1] if choices else len(tracks) - 1
            claimed.add(i)
            tracks[i].append((row, f))
    return tracks


def attribute(rows, at, previous=None):
    """Half-second decision with context. Scores are evidence, not probabilities."""
    local = [s for s in rows if at <= s["at"] < at + 500]
    if not local or np.mean([s["voice"] for s in local]) < 0.4:
        return {"state": "quiet"}
    ranked = []
    for tr in candidates(rows):
        visible = [f for s, f in tr if at <= s["at"] < at + 500]
        pairs = [(s, f[4]) for s, f in tr if f[4] is not None]
        if len(visible) < 3 or len(pairs) < min(10, len(rows) * 0.75):
            continue
        x, y, w, h = np.median([f[:4] for f in visible], axis=0).tolist()
        # Require repeated articulation during audible speech. Penalize motion
        # outside speech, e.g. a smile continuing through a pause.
        active = [min(m, 0.023) for s, m in pairs if s["voice"] > 0.4 and s["rms"] > 0.001]
        rest = [min(m, 0.023) for s, m in pairs if s["voice"] <= 0.4 or s["rms"] <= 0.001]
        if sum(m > 0.003 for m in active) < 4:
            continue
        score = float(np.mean(active)) - 0.45 * (float(np.mean(rest)) if len(rest) >= 3 else 0)
        if previous is not None and abs(previous - x) < 0.07:
            score *= 1.15
        ranked.append((score, [x, y, w, h]))
    ranked.sort(reverse=True)
    if not ranked or ranked[0][0] < 0.004:
        return {"state": "unknown"}
    if len(ranked) > 1 and ranked[1][0] >= max(0.0035, ranked[0][0] * 0.62):
        return {"state": "ambiguous"}
    return dict(state="speaking", face=ranked[0][1], score=round(ranked[0][0], 5))


def decisions(rows, plan):
    results = []
    elapsed = 0
    for a, b in plan.spans():
        previous = None
        start = 0
        for at in range(a, b, 500):
            while start < len(rows) and rows[start]["at"] < max(a, at - 600):
                start += 1
            window = [s for s in rows[start : start + 18] if s["at"] < min(b, at + 1100)]
            result = attribute(window, at, previous)
            previous = result["face"][0] if "face" in result else None
            results.append(
                dict(source=at, start=elapsed + at - a, end=elapsed + min(b, at + 500) - a, **result)
            )
        elapsed += b - a
    return results


def same_face(a, b):
    x, y, _, h = a
    u, v, _, k = b[:4]
    return abs(x - u) < 0.075 and abs(y - v) < 0.11 and 0.67 < h / k < 1.5


def direct(results, rows, plan):
    # Confirm adjacent votes before publishing an attribution. A held shot
    # through a short hesitation never turns that hesitation into a label.
    for i, d in enumerate(results):
        if "face" in d and not any(
            "face" in n and abs(n["source"] - d["source"]) == 500 and same_face(n["face"], d["face"])
            for n in results[max(i - 1, 0) : i + 2]
            if n is not d
        ):
            d.update(state="unknown")
            del d["face"]
            del d["score"]
    # Keep track of actual scene breaks independently of 10-second proxy boundaries.
    cuts = {plan.output_time(s["at"]) for s in rows if s["scene"] and s["at"] % 10000}
    cuts.discard(None)
    runs = []
    for d in results:
        if "face" not in d:
            continue
        if (
            not runs
            or any(runs[-1][-1]["start"] < t <= d["start"] for t in cuts)
            or d["start"] - runs[-1][-1]["end"] > 1500
            or not same_face(runs[-1][0]["face"], d["face"])
        ):
            runs.append([])
        runs[-1].append(d)
    shots = []
    for run in runs:
        a, b = run[0]["start"], run[-1]["end"]
        if (
            b - a < 2000
            or sum(d["end"] - d["start"] for d in run) < (b - a) * 0.6
            or any(a < t < b for t in cuts)
        ):
            continue
        if shots and 0 < a - shots[-1]["end"] < 1500:
            continue
        face = np.median([d["face"] for d in run], axis=0).tolist()
        # Reject drift, detector loss and hard scene changes inside a hold.
        seen = []
        for r in rows:
            t = plan.output_time(r["at"])
            if t is None or not a <= t < b:
                continue
            for f in r["faces"]:
                if same_face(face, f):
                    seen.append((t, f))
                    break
        ticks = [a] + [t for t, _ in seen] + [b]
        if not seen or max(y - x for x, y in zip(ticks, ticks[1:])) > 500:
            continue
        if a < 1500 and a > 0:
            a = 1500
        if 0 < plan.length() - b < 1500:
            b = plan.length() - 1500
        if b - a >= 2000:
            shots.append(
                dict(
                    start=a,
                    end=b,
                    x=round(face[0], 4),
                    y=round(face[1], 4),
                    boxes=[f[:4] for _, f in seen],
                )
            )
    return shots


def resolve(source, plan, media, report):
    path = source.parent / (digest(["direction1", plan.track, plan.spans()]) + ".json")
    if path.exists():
        return read(path)
    try:
        rows = evidence(source, plan, media, report)
    except (ImportError, OSError, ValueError, cv2.error):
        # Pin the fallback too. A later export must not introduce a new
        # close-up if model access recovers after the preview.
        result = dict(multi=False, votes=[], shots=[], state="unavailable")
        atomic(path, result)
        return result
    votes = decisions(rows, plan)
    shots = direct(votes, rows, plan)
    multi = sum(len(s["faces"]) >= 2 for s in rows if plan.output_time(s["at"]) is not None) >= 10
    # Never crop a grid into a single pane or treat a small inset as a host.
    if any(
        len(s["faces"]) >= 2 and max(f[1] for f in s["faces"]) - min(f[1] for f in s["faces"]) > 0.3
        for s in rows
        if plan.output_time(s["at"]) is not None
    ):
        shots = []
    result = dict(multi=multi, votes=votes, shots=shots)
    atomic(path, result)
    return result
