"""Local comparisons supply review evidence only. Never replace transcript tokens."""

from difflib import SequenceMatcher

from .core import atomic, digest, read


def vocabulary(words):
    terms = {}
    for prev, w in zip(words, words[1:]):
        token = w["text"].strip(".,?!")
        if (
            w.get("word")
            and (w.get("confidence") or 0) >= 0.8
            and not prev["text"].endswith((".", "?", "!"))
            and len(token) >= 3
            and token[0].isupper()
            and not token.isupper()
            and token.isalpha()
        ):
            terms[token] = None
            if len(" ".join(terms)) > 180:
                del terms[token]
                break
    return list(terms)


def compare(words, other, terms):
    def tokens(items):
        return [w["text"].strip(".,?!:;").casefold().replace("ё", "е") for w in items]

    a, b = tokens(words), tokens(other)
    for op, i, j, x, y in SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        if op == "equal":
            continue
        for w in words[i:j] or words[max(0, i - 1) : i + 1]:
            w["disputed"] = True
        # Only propose one source-attested spelling between matching neighbors.
        if not (j - i == y - x == 1 and i and x and j < len(a) and y < len(b)):
            continue
        w, alt = words[i], other[x]
        term = alt["text"].strip(".,?!")
        if (
            term in terms
            and w.get("word")
            and w.get("confidence") is not None
            and w["confidence"] < 0.6
            and a[i].isalpha()
            and len(a[i]) >= 3
            and len(term) + len(w["text"]) - len(a[i]) <= 300
            and a[i][0] == b[x][0]
            and a[i - 1] == b[x - 1]
            and a[j] == b[y]
            and max(w["start"], alt["start"]) < min(w["end"], alt["end"])
        ):
            w["alternative"] = term + w["text"][len(a[i]) :]


def recheck(result, chunks, source, opts, model, report):
    from .analysis import audio, load_model
    from .queue import Wait

    terms = vocabulary(result["words"])
    if not terms or result["language"] not in ("en", "ru"):
        return
    for index, item in enumerate(result["candidates"][:3]):
        start = item["start"]
        end = min(item["end"], start + 24000)
        words = [w for w in result["words"] if start <= w["start"] < w["end"] <= end]
        if not any(w.get("confidence") is not None and w["confidence"] < 0.6 for w in words):
            continue
        report("Checking caption wording", index, min(3, len(result["candidates"])))
        key = digest(["review1", start, end, result["language"], terms])
        path = chunks / ("review-" + key + ".json")
        if not path.exists():
            if model is None:
                try:
                    model = load_model(opts.model_copy(update={"download": False}))
                except Wait:
                    result["message"] += " · Caption comparison skipped. Local model unavailable."
                    return
            samples = audio(source, start, end, opts.track)
            segments, _ = model.transcribe(
                samples,
                language=result["language"],
                word_timestamps=True,
                temperature=0.0,
                beam_size=3,
                hotwords=" ".join(terms),
                condition_on_previous_text=False,
                vad_filter=False,
            )
            other = [
                dict(
                    text=w.word.strip(),
                    start=start + round(w.start * 1000),
                    end=start + round(w.end * 1000),
                )
                for seg in segments
                for w in (seg.words or [])
                if w.word.strip()
            ]
            atomic(path, other)
        other = read(path)
        if other:
            compare(words, other, terms)
