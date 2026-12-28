import hashlib
import json
import random
import re
import time
from typing import Annotated, Literal

from pydantic import Field, ValidationError

from . import groq
from .brief import provider_rules
from .core import DATA, FF, ROOT, SAFE, atomic, capture, config, db, digest, dump, read
from .gemini_errors import diagnostic, http_code
from .local import excluded, matches, phrases, reject
from .media import Strict
from .queue import Wait

Score = Annotated[int, Field(ge=0, le=100, strict=True)]


class Rubric(Strict):
    hook: Score
    progression: Score
    payoff: Score
    clarity: Score
    share: Score
    delivery: Score | None
    visual: Score | None


class Profile(Strict):
    name: str = Field(min_length=1, max_length=80)
    weights: Rubric
    threshold: Score


BASE = dict(
    name="Original v1",
    weights=dict(hook=25, progression=20, payoff=15, clarity=15, share=10, delivery=10, visual=5),
    threshold=70,
)


class Pick(Strict):
    first: int = Field(ge=0, strict=True)
    last: int = Field(ge=0, strict=True)
    anchor: int = Field(ge=0, strict=True)
    evidence: list[Annotated[int, Field(strict=True)]] = Field(min_length=1, max_length=12)
    categories: list[
        Literal[
            "insight",
            "opinion",
            "story",
            "education",
            "contrast",
            "humor",
            "question",
            "answer",
            "surprise",
            "relatable",
            "conclusion",
        ]
    ] = Field(min_length=1, max_length=6)
    title: str = Field(min_length=1, max_length=140)
    hook: str = Field(max_length=85)
    strengths: str = Field(min_length=1, max_length=600)
    weaknesses: str = Field(max_length=600)
    incomplete: bool = Field(strict=True)
    misleading: bool = Field(strict=True)
    uncertainty: Literal["low", "medium", "high"]
    rubric: Rubric


class Response(Strict):
    candidates: list[Pick] = Field(max_length=30)


class Copy(Strict):
    TikTok: str = Field(max_length=1500)
    Reels: str = Field(max_length=1500)
    Shorts: str = Field(max_length=1500)


def windows(sentences, budget):
    i = 0
    while i < len(sentences):
        j = i
        used = 0
        while j < len(sentences):
            cost = len(dump(sentences[j]).encode()) + 1
            if used + cost > budget:
                break
            used += cost
            j += 1
        if j == i:
            raise Wait("WAITING_FOR_INPUT", "Input budget too small for a sentence.")
        yield sentences[i:j]
        if j >= len(sentences):
            return
        i = max(i + 1, j - max(1, (j - i) // 3))


def grounded(pick, lookup):
    return (
        pick.first <= pick.anchor <= pick.last
        and pick.last - pick.first < len(lookup)
        and all(i in lookup for i in range(pick.first, pick.last + 1))
        and all(pick.first <= i <= pick.last for i in pick.evidence)
    )


def evaluate(pick, window, opts, profile, campaign=None, rejections=None):
    lookup = {s["id"]: s for s in window}
    if not grounded(pick, lookup):
        return
    a, b = lookup[pick.first]["start"], lookup[pick.last]["end"]
    if not opts.minimum * 1000 <= b - a <= opts.maximum * 1000:
        reject(rejections, a, b, "Outside requested or campaign duration")
        return
    if pick.incomplete or pick.misleading:
        return
    part = [lookup[i] for i in range(pick.first, pick.last + 1)]
    text = " ".join(s["text"] for s in part)
    if excluded(text, campaign):
        reject(rejections, a, b, "Excluded campaign phrase in transcript")
        return
    components = pick.rubric.model_dump()
    if not any(s.get("level_db") is not None for s in part):
        components["delivery"] = None
    if not any(s.get("faces") is not None for s in part):
        components["visual"] = None
    weights = profile["weights"]
    weight = sum(weights[k] or 0 for k, v in components.items() if v is not None)
    if not weight:
        return
    penalty = min(8, sum(2 for s in part[:-1] if (s.get("pause_after") or 0) > 1800))
    score = max(
        0,
        round(
            sum((weights[k] or 0) * v for k, v in components.items() if v is not None) / weight
            - penalty,
            1,
        ),
    )
    if (
        score < profile["threshold"]
        or min(components[k] for k in ("hook", "clarity", "payoff", "progression")) < 50
    ):
        return
    return {
        **pick.model_dump(),
        "rubric": components,
        "start": a,
        "end": b,
        "score": score,
        "pause_penalty": penalty,
        "evidence_text": [lookup[i]["text"] for i in pick.evidence],
        "text": text,
        "topic_matches": matches(text, phrases((campaign or {}).get("topics", ""))),
        "weights": profile,
        "status": "NEEDS_REVIEW",
        "alternatives": [],
    }


def iou(a, b):
    return max(0, min(a["end"], b["end"]) - max(a["start"], b["start"])) / (
        max(a["end"], b["end"]) - min(a["start"], b["start"])
    )


def compete(items):
    selected = []

    def tokens(x):
        return set(re.findall(r"\w+", x["text"].casefold()))

    for item in sorted(
        items,
        key=lambda x: (
            -x["score"],
            -x.get("topic_matches", 0),
            -x["rubric"]["clarity"],
            x["start"],
            x["end"],
        ),
    ):
        t = tokens(item)
        for s in selected:
            u = tokens(s)
            if (
                iou(s, item) >= 0.55
                or item["anchor"] == s["anchor"]
                or len(t & u) / max(1, len(t | u)) >= 0.75
            ):
                s["alternatives"].append([item["start"], item["end"]])
                break
        else:
            selected.append({**item, "alternatives": []})
    return selected


def limit(name, default):
    return int(config.get("GEMINI_MAX_" + name, default))


def model_name(provider):
    return groq.MODEL if provider == "groq" else config["GEMINI_MODEL"]


def reserve(pid, key, stage, estimate, provider="gemini"):
    now = time.time()
    with db(True) as c:
        for kind, default, period in [("MINUTE", 2, 60), ("DAY", 12, 86400), ("PROJECT", 8, None)]:
            n = c.execute(
                "SELECT count(*) FROM requests WHERE " + ("created>?" if period else "project=?"),
                (now - period if period else pid,),
            ).fetchone()[0]
            if n >= limit("REQUESTS_PER_" + kind, default):
                raise Wait(
                    "WAITING_FOR_QUOTA",
                    "Local project budget reached. It does not reset with time. "
                    "Review available drafts or use Find offline highlights."
                    if kind == "PROJECT"
                    else f"Local {kind.lower()} budget reached. Resume after capacity is available.",
                )
        return c.execute(
            "INSERT INTO requests VALUES(?,?,?,?,?,?,?,?)",
            (key, pid, model_name(provider), stage, now, "started", None, estimate),
        ).lastrowid


def generate(instruction, body, images, schema):
    from google import genai
    from google.genai import types

    opts = types.HttpOptions(timeout=120000, retry_options=types.HttpRetryOptions(attempts=1))
    with genai.Client(api_key=config["GEMINI_API_KEY"], vertexai=False, http_options=opts) as client:
        result = client.models.generate_content(
            model=config["GEMINI_MODEL"],
            contents=[
                body,
                *[types.Part.from_bytes(data=img, mime_type="image/jpeg") for img in images],
            ],
            config=types.GenerateContentConfig(
                system_instruction=instruction,
                response_mime_type="application/json",
                response_json_schema=schema,
                max_output_tokens=4096,
                temperature=0.2,
                automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True),
            ),
        )
        tokens = getattr(result.usage_metadata, "total_token_count", None)
        if not result.candidates or str(result.candidates[0].finish_reason).split(".")[-1] != "STOP":
            return None, tokens
        return result.text or "", tokens


def validated_picks(rows, payload):
    if not isinstance(rows, list) or len(rows) > 30:
        raise ValueError()
    target = payload.get("target")
    if target is not None and len(rows) > 1:
        raise ValueError()
    ids = {s["id"] for s in payload["sentences"]} if "sentences" in payload else None
    valid = []
    for item in rows:
        try:
            pick = Pick.model_validate(item)
        except ValidationError:
            continue
        if target is not None and (pick.first, pick.last, pick.anchor) != (
            target["first"],
            target["last"],
            target["anchor"],
        ):
            raise ValueError()
        if ids is None or grounded(pick, ids):
            valid.append(pick.model_dump())
    if rows and not valid:
        raise ValueError()
    return valid


def request_inputs(p, stage, payload, images, provider="gemini"):
    version = "v1" if stage == "copy" else "v2"
    instruction = (ROOT / f"backend/{stage}_{version}.txt").read_text(encoding="utf8")
    body = dump(payload)
    schema = (Copy if stage == "copy" else Response).model_json_schema()
    if provider == "groq":
        schema = groq.schema_for_wire(schema)
    key = digest(
        [
            p["sha"],
            model_name(provider) if provider == "gemini" else [provider, model_name(provider)],
            instruction,
            schema,
            body,
            [hashlib.sha256(x).hexdigest() for x in images],
        ]
    )
    return instruction, body, schema, key


def request(p, stage, payload, images, report, provider="gemini"):
    if provider == "groq":
        if images or stage not in ("select", "refine"):
            raise Wait("WAITING_FOR_INPUT", "Groq supports text selection and refinement only.")
        if not config.get("GROQ_API_KEY") or config.get("GROQ_FREE_TIER_CONFIRMED") != "true":
            raise Wait(
                "WAITING_FOR_INPUT",
                "Check GROQ_API_KEY and GROQ_FREE_TIER_CONFIRMED in .env and restart.",
            )
    elif provider != "gemini" or not (
        config.get("GEMINI_API_KEY")
        and config.get("GEMINI_MODEL")
        and config.get("GEMINI_FREE_TIER_CONFIRMED") == "true"
    ):
        raise Wait(
            "WAITING_FOR_INPUT",
            "Check local .env key, model and free-tier confirmation. Restart then resume.",
        )
    instruction, body, schema, key = request_inputs(p, stage, payload, images, provider)
    path = DATA / p["id"] / (key + ".json")
    if path.exists():
        try:
            cached = read(path)
            return (
                Copy.model_validate(cached).model_dump()
                if stage == "copy"
                else validated_picks(cached, payload)
            )
        except (ValueError, TypeError, KeyError):
            raise Wait(
                "WAITING_FOR_INPUT",
                f"Invalid cached {provider.capitalize()} result. Review the local cache before resuming.",
            ) from None
    estimate = len((instruction + body + dump(schema)).encode()) + len(images) * 1024
    if estimate > limit("INPUT_TOKENS_PER_REQUEST", 12000):
        raise Wait("WAITING_FOR_INPUT", "Estimated input exceeds configured cap.")
    retries = 0 if provider == "groq" else max(0, min(4, limit("RETRY_ATTEMPTS", 0)))
    for attempt in range(retries + 1):
        row = reserve(p["id"], key, stage, estimate, provider)
        status, tokens = "interrupted", None
        try:
            text, tokens = (
                groq.generate(instruction, body, schema)
                if provider == "groq"
                else generate(instruction, body, images, schema)
            )
            if text is None:
                raise Wait(
                    "WAITING_FOR_INPUT",
                    "Blocked or incomplete response. Review content and model settings.",
                )
            if not text or len(text) > 100000:
                raise ValueError()
            data = json.loads(text)
            if stage == "copy":
                valid = Copy.model_validate(data).model_dump()
                atomic(path, valid)
                status = "ok"
                return valid
            if not isinstance(data, dict) or set(data) != {"candidates"}:
                raise ValueError()
            rows = data["candidates"]
            valid = validated_picks(rows, payload)
            atomic(path, valid)
            status = "ok" if len(valid) == len(rows) else "partial"
            return valid
        except Wait:
            status = "blocked"
            raise
        except (ValueError, KeyError, TypeError):
            status = "invalid"
            raise Wait(
                "WAITING_FOR_INPUT",
                "Invalid structured response. Check model support and retry manually.",
            ) from None
        except Exception as e:
            code = http_code(e)
            status = str(code) if code is not None else "network"
            if provider == "groq":
                raise Wait(
                    "WAITING_FOR_QUOTA" if code == 429 else "WAITING_FOR_INPUT", groq.diagnostic(code)
                ) from None
            if code == 429:
                raise Wait("WAITING_FOR_QUOTA", diagnostic(e, code)) from None
            if code in (400, 401, 403, 404, 504) or attempt >= retries:
                raise Wait("WAITING_FOR_INPUT", diagnostic(e, code)) from None
        finally:
            with db(True) as c:
                c.execute("UPDATE requests SET status=?,tokens=? WHERE rowid=?", (status, tokens, row))
        for _ in range(int(10 * (2**attempt + random.random()))):
            report("Network backoff")
            time.sleep(0.1)


def compact(sentence):
    # Measured values remain attached to immutable IDs. Avoid repeated long field names.
    data = {"id": sentence["id"], "text": sentence["text"]}
    for name, short in [
        ("start", "start"),
        ("end", "end"),
        ("density", "d"),
        ("opening_confidence", "asr_start"),
        ("level_db", "db"),
        ("pause_after", "gap"),
        ("wpm", "wpm"),
        ("faces", "faces"),
        ("activity", "motion"),
    ]:
        if sentence.get(name) is not None:
            data[short] = sentence[name]
    if sentence.get("scene"):
        data["scene"] = True
    return data


def selection_batches(opts, args, s):
    setup = dict(
        audience=opts.audience,
        campaign=provider_rules(args.get("campaign")),
        duration_seconds=[opts.minimum, opts.maximum],
        units="start/end/gap in ms, d speech fraction, db mean, motion frame difference, asr_start first words confidence",
    )
    overhead = (
        len(
            (
                dump(setup)
                + dump(
                    groq.schema_for_wire(Response.model_json_schema())
                    if opts.provider == "groq"
                    else Response.model_json_schema()
                )
                + (ROOT / "backend/select_v2.txt").read_text("utf8")
            ).encode()
        )
        + 64
    )
    batches = list(
        windows(
            [compact(x) for x in s],
            limit("INPUT_TOKENS_PER_REQUEST", 12000) - overhead,
        )
    )
    return setup, batches


def discover(p, opts, args, result, report, checkpoint):
    if not opts.consent or opts.provider == "local" or (opts.provider == "groq" and opts.images):
        raise Wait("WAITING_FOR_INPUT", "Transcript permission required.")
    kwargs = {"provider": "groq"} if opts.provider == "groq" else {}
    s = result["sentences"]
    setup, batches = selection_batches(opts, args, s)
    all_picks = []
    result.update(message="Partial coverage", coverage=[0, len(batches)])
    checkpoint()
    for idx, batch in enumerate(batches):
        report("Semantic selection", idx, len(batches))
        picks = request(p, "select", {**setup, "sentences": batch}, [], report, **kwargs)
        full = [s[x["id"]] for x in batch]
        for raw in picks:
            item = evaluate(
                Pick.model_validate(raw),
                full,
                opts,
                args["profile"],
                args.get("campaign"),
                result.setdefault("rejections", []),
            )
            if item:
                item["id"] = digest(
                    [p["sha"], item["start"], item["end"], item["rubric"]]
                    + ([groq.MODEL] if opts.provider == "groq" else [])
                )
                item["provider"] = opts.provider
                item["model"] = model_name(opts.provider)
                item["prompt"] = "select_v2"
                all_picks.append(item)
        result.update(coverage=[idx + 1, len(batches)], candidates=compete(all_picks))
        checkpoint()
    if opts.refine:
        chosen = result["candidates"]
        reviewed = []
        result["candidates"] = []
        for idx, item in enumerate(chosen):
            report("Review shortlist", idx, len(chosen))
            images = []
            if opts.images and config.get("ALLOW_GEMINI_IMAGE_UPLOADS") == "true":
                for fraction in (0.15, 0.7):
                    at = (item["start"] + fraction * (item["end"] - item["start"])) / 1000
                    images.append(
                        capture(
                            [
                                FF,
                                "-v",
                                "error",
                                "-ss",
                                str(at),
                                *SAFE,
                                "-i",
                                str(DATA / p["id"] / "source"),
                                "-vf",
                                "scale=320:-2",
                                "-frames:v",
                                "1",
                                "-c:v",
                                "mjpeg",
                                "-f",
                                "image2pipe",
                                "-",
                            ]
                        )
                    )
            window = s[max(0, item["first"] - 1) : item["last"] + 2]
            target = {k: item[k] for k in ("first", "last", "anchor")}
            picks = request(
                p,
                "refine",
                {**setup, "sentences": [compact(x) for x in window], "target": target},
                images,
                report,
                **kwargs,
            )
            for raw in picks:
                if not all(raw[k] == v for k, v in target.items()):
                    continue
                updated = evaluate(
                    Pick.model_validate(raw),
                    window,
                    opts,
                    args["profile"],
                    args.get("campaign"),
                    result.setdefault("rejections", []),
                )
                if updated:
                    reviewed.append({**item, **updated, "prompt": "refine_v2", "images": len(images)})
            result["candidates"] = compete(reviewed)
            checkpoint()
        result["candidates"] = compete(reviewed)
    result["message"] = "Ready for human review" if result["candidates"] else "No qualifying moments"
    checkpoint()
