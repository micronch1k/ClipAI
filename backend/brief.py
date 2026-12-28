"""Offline suggestions only. Unknown lines and conflicting values stay with the reviewer."""

import re

from .core import digest

_SECONDS = r"(?:s|sec(?:ond)?s?|сек(?:унд[ыау]?)?\.?)"
_RANGE = re.compile(
    rf"(?:(?:clip )?(?:duration|length|длительность|продолжительность)\s*[:=]?\s*)?(\d{{1,3}})\s*{_SECONDS}?\s*(?:[-–—]|to|до)\s*(\d{{1,3}})\s*{_SECONDS}",
    re.I,
)
_BOUND = re.compile(
    rf"(min(?:imum)?|max(?:imum)?|at least|at most|минимум|максимум)\.?\s*(?:clip )?(?:duration|length)?\s*[:=]?\s*(\d{{1,3}})\s*{_SECONDS}",
    re.I,
)
_LABELS = {
    "topics": r"preferred (?:topics|phrases)|topics|предпочтительные темы|темы",
    "excluded": r"exclude(?:d (?:topics|phrases))?|forbidden phrases|исключить|запрещенные фразы",
    "disclosure": r"(?:required )?(?:platform )?disclosure|маркировка",
}
_FLAGS = {
    "captions": r"(?:burned[- ]in )?(?:captions|subtitles)\s*:?\s*(?:required|mandatory)|(?:must include|required) (?:captions|subtitles)|субтитры обязательны|обязательны субтитры",
    "no_zoom": r"no zooms?|zoom prohibited|без зума",
    "no_cuts": r"no (?:pause )?cuts|без склеек",
}


def extract(text):
    values = {}
    manual = []

    def add(field, value, line):
        values.setdefault(field, []).append((value, line))

    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            continue
        part = re.sub(r"^(?:[-*•]|\d+[.)])\s+", "", line)
        clause = part.rstrip(".").strip()
        span = _RANGE.fullmatch(clause)
        bound = _BOUND.fullmatch(clause)
        if span and 1 <= int(span[1]) <= int(span[2]) <= 600:
            add("minimum", int(span[1]), line)
            add("maximum", int(span[2]), line)
            continue
        if bound and 1 <= int(bound[2]) <= 600:
            k = "minimum" if bound[1].lower().startswith(("min", "at least", "мин")) else "maximum"
            add(k, int(bound[2]), line)
            continue
        flag = next((k for k, r in _FLAGS.items() if re.fullmatch(r, clause, re.I)), None)
        if flag:
            add(flag, True, line)
            continue
        label, sep, value = part.partition(":")
        field = next((k for k, r in _LABELS.items() if re.fullmatch(r, label.strip(), re.I)), None)
        if (
            field
            and sep
            and not re.search(r"\b(?:or|или|unless|except|кроме)\b", value, re.I)
            and 0 < len(value.strip()) <= 500
            and ";" not in value
        ):
            add(field, value.strip(), line)
        else:
            manual.append(line)

    proposed = {}
    for key, entries in values.items():
        unique = list(dict.fromkeys(v for v, _ in entries))
        if key in ("topics", "excluded") and len(", ".join(unique)) <= 500:
            proposed[key] = ", ".join(unique)
        elif len(unique) == 1:
            proposed[key] = unique[0]
        else:
            manual.extend(line for _, line in entries)
    if proposed.get("minimum", 1) > proposed.get("maximum", 600) or any(
        k in values and k not in proposed for k in ("minimum", "maximum")
    ):
        for k in ("minimum", "maximum"):
            proposed.pop(k, None)
            manual.extend(line for _, line in values.get(k, []))
    return {"proposed": proposed, "manual": list(dict.fromkeys(manual))}


def snapshot(body):
    """Keep original instructions local, bind approvals to their exact text."""
    rules = dict(body)
    text = rules.pop("instructions", "")
    if text:
        rules["brief_digest"] = digest(text)
    return rules


def provider_rules(rules):
    if not rules:
        return rules
    return {k: v for k, v in rules.items() if k not in ("instructions", "brief_digest")}
