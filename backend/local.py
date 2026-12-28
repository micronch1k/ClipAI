"""Offline editorial triage. Structural signals cannot establish meaning or fidelity."""

import re
from bisect import bisect_left
from collections import Counter
from dataclasses import dataclass
from statistics import median

from .core import digest

# A forward reference at the opening or a missing qualification at the end is costly.
DEPENDENT = re.compile(
    r"^(?:или|либо|or|в какой .?то момент (?:он|она)|в общем.{0,50}этой истории|зато|ещё|еще|посмотрите|в первом|во втором|in the former|the latter|теперь|затем|потом|далее|здесь|там|снова|раньше|как я уже|для начала.{0,60}у него|back to|as mentioned|now let|и|но|поэтому|также|однако|хотя|затем|вот|ну|прич[её]м|он[аи]?|они|ему|его|это|впрочем|кстати|дальше|забегая|а|and|then|that|so|he|she|they|it|but|however|also|this|because)\b",
    re.I,
)
INTRO = re.compile(
    r"^(?:hello everyone|hey (?:guys|everyone)|welcome back|thanks for joining|"
    r"всем привет|привет всем|добро пожаловать|(?:второй|третий) (?:решает|говорит|думает)|"
    r"the (?:second|third) one|you (?:look at|see|watch) (?:it|them)|"
    r"вы (?:смотрите на|видите) (?:не[её]|него|них|его|е[её]|их))\b",
    re.I,
)
HANGING = re.compile(
    r"\b(?:because|unless|even though|but|and|which|потому что|если|хотя|чтобы|но|и)[.!]$",
    re.I,
)
QUALIFIER = re.compile(
    r"^(?:(?:and|и) )?(?:only when|provided that|that depends|with one exception|"
    r"при условии|только когда|есть одно исключение|это зависит)\b|"
    r"^(?:ну\s+)?(?:и\s+)?(?:но|хотя|на самом деле|однако|за исключением|кроме|только если|but|except|actually|unless|however|only if|although)\b",
    re.I,
)
RESOLUTION = re.compile(
    r"\b(?:в итоге|поэтому|оказывается|выясн\w*|таким образом|в результате|на самом деле|зато|получа\w*|вместо|вывод\w*|turns out|in fact|as a result|instead|that's why|therefore|finally)\b",
    re.I,
)
# Do not end on an invitation to watch the next demonstration or listen to a quote.
SETUP = re.compile(
    r"\b(?:подпишитесь|ссылка|увидимся|пока всем|subscribe|link below|see you next|представим|давайте|покажу|посмотрим|обратите внимание|дальше происходит|как именно|как она|как он|говорит следующее|вот так|например|imagine|let's|look at|watch this|for example|here's how|what happened next|here's why)\b",
    re.I,
)

STOP = set(
    "котор чтобы потом когда тольк очень прост такая таком таким будет можно потом после кажды своем потом здесь тогда это было очень этого такой about there would their these those where could after which first becau think again every actua maybe basic thing going".split()
)


VERBS = {
    "met": "meet",
    "meet": "meet",
    "won": "win",
    "win": "win",
    "lost": "lose",
    "lose": "lose",
    "worked": "work",
    "works": "work",
    "work": "work",
    "failed": "fail",
    "fail": "fail",
}


def concepts(text):
    return {
        VERBS.get(x, x[:5])
        for x in re.findall(r"[^\W\d_]{3,}", text.casefold())
        if (len(x) >= 5 or x in VERBS) and x[:5] not in STOP
    }


PROMO = re.compile(
    r"\b(?:subscribe|sponsored by|promo code|link below|подпиш\w*|промокод\w*|ссылка в описании)\b", re.I
)
# An agenda for the full source is a poor payoff for a standalone excerpt.
AGENDA = re.compile(
    r"\b(?:в (?:этом|сегодняшнем) (?:видео|ролике|выпуске)[\s,:;.!?—–-]+"
    r"(?:(?:я|мы)\s+)?(?:решил[аи]? (?:немножко )?разобрать|буд[еу]\w*|расскаж\w*|покаж\w*|обсудим|разбер[её]м|посмотрим)"
    r"|in (?:this|today['’]s) (?:video|episode)[\s,:;.!?—–-]+"
    r"(?:i|we)(?:['’]ll| (?:will|shall|plan to|show|discuss|explain|cover)|(?:['’](?:m|re)| (?:am|are)) going to))\b",
    re.I,
)
PIVOT = re.compile(
    r"\b(?:по порядку|вернемся к|перейдем к|следующая тема|ещ[её] одна вещь|напоследок|какой вывод|one more thing|lastly|moving on|new topic|back to the)\b",
    re.I,
)
TEASER = re.compile(
    r"\b(?:чуть позже|об этом позже|далее узнаете|увидите позже|more on that later|coming up|find out later)\b",
    re.I,
)
SURPRISE = re.compile(
    r"\b(?:никогда|впервые|ошиб\w*|внезапно|неожиданно|почему|mistake\w*|never|surpris\w*|unexpected\w*|failed|why)\b|\d+",
    re.I,
)
ACTION = re.compile(
    r"\b(?:выберите|убрать|попросите|проверьте|нужно понимать|рекомендую|попробуйте|решени\w*|try|choose|use|check|recommend|solution|because|saved|solved|fixed)\b",
    re.I,
)
NEXT_STEP = re.compile(
    r"^(?:и |and )?(?:[а-яё]{3,}(?:йте|ите)|"
    r"move|choose|check|press|select|remove)\b",
    re.I,
)

# A discourse marker can precede a complete premise. Do not strip meaning-bearing
# clauses or re-write speech. Only skip a timed, unambiguous filler at the cut.
FILLER = re.compile(r"^(?:(?:so,? )?you know, |well, |um, |uh, |ну, |знаете, )", re.I)
REFERENCE = re.compile(
    r"^(?:now,? )?(?:same (?:thing|here)|the (?:ones|second|third|fourth|fifth|next)\b|"
    r"as (?:i|we) (?:mentioned|said)|it\b|we also|see how|like you|maybe (?:it|that)|"
    r"(?:all right,? )?let's see if it|put it|you can (?:also|even)|"
    r"(?:why|how) (?:it['’]s|is it)\b|то же самое|как (?:мы|я) уже)\b|"
    r"\b(?:the prior statement|this process|this extra|as mentioned earlier|previous point)\b|"
    r"^(?:what (?:is|was) (?:it|that|this)\b|(?:why|how) (?:did|do|does|can) (?:he|she|they|it)\b|"
    r"(?:i|we) (?:told|asked|saw|met) (?:him|her|them)\b|these\b|those\b|"
    r"you know what i mean|as i said|(?:как|почему) (?:он|она|они)\b|у (?:него|неё|них)\b|"
    r"как я говорил|вот это|так вот|(?:что|как) это\b)",
    re.I,
)
RESULT = re.compile(
    r"\b(?:ended up|turned out|paid off|worked|didn['’]t work|failed|won|lost|beat|banned|made it|did it|got it|"
    r"stayed|stopped|remained|no longer|that means|which means|that way|allows? us|"
    r"остал\w+|удалось|сработал\w*|выиграл\w*|проиграл\w*|побед\w*|значит|благодаря)\b",
    re.I,
)
TURN = re.compile(
    r"\b(?:but|yet|rather than|except|however|whereas|instead of|even though|"
    r"но|однако|хотя|вместо того|а не)\b",
    re.I,
)
DEMO = re.compile(
    r"\b(?:watch this|see if|press|drag|click|pull|release|slide|drop|type in|on screen|"
    r"нажм\w*|потян\w*|д[её]рн\w*|отпуст\w*|на экране|перемест\w*)\b",
    re.I,
)
REACTION = re.compile(
    r"\b(?:oh my god|no way|wow|unbelievable|laugh(?:s|ter|ing)|that was crazy|"
    r"ого|не может быть|вот это да|смех|сме[её]тся)\b",
    re.I,
)
BROKEN = re.compile(r"\b(?:the|a|of|to|or|if|then|when|so|что|или|когда|а|в|на|с|из)[.!]$|\.{3}$", re.I)
REVERSAL = re.compile(
    r"\b(?:not not|never never|can can't|can't can|did didn't|не не|нет нет|"
    r"i i|because because|and and|the the|я я|что что)\b|\bnot,$",
    re.I,
)
POLARITY = re.compile(
    r"\b(?:is|was|are|can|did|do|does) (\w{4,})\b.{0,80}?"
    r"\b(?:is|was|are|can|did|do|does)(?: not|n['’]t) \1\b|"
    r"\b(?:i|we) (\w{4,})\b.{0,80}?\b(?:i|we) (?:don['’]t|do not) \2\b",
    re.I,
)
TRANSITION = re.compile(
    r"\b(?:thanks (?:so much )?for joining|joining us|let's (?:begin|keep going)|"
    r"(?:second|third|fourth|fifth|next) (?:part|step)|(?:tell you|talk) (?:a little bit )?about my story|"
    r"now,? the (?:second|third|fourth|fifth)|"
    r"i'm going to (?:share|describe|break)|поехали дальше|следующий (?:этап|шаг))\b",
    re.I,
)
DEPENDENT_END = re.compile(
    r"^(?:which means|in other words|the catch|as long as|that's because|that way|"
    r"это значит|то есть|при этом|дело в том|потому что)\b",
    re.I,
)


@dataclass
class SentenceEvidence:
    opening: tuple[int, str] | None
    early: set[str]
    known: int
    low: int
    weak_end: bool
    flags: set[str]
    barrier: bool
    pivot: bool
    demo: bool
    can_close: bool
    resolution: bool
    actionable: bool
    tokens: list[str]


def complete_ending(text, following):
    if (
        not text.endswith((".", "!"))
        or (len(text.split()) < 3 and not REACTION.search(text))
        or SETUP.search(text)
        or HANGING.search(text)
        or BROKEN.search(text)
        or TEASER.search(text)
        or QUALIFIER.search(following)
        or DEPENDENT_END.search(following)
    ):
        return False
    # Keep a short correction with its claim, including across ASR segments.
    clarification = re.match(r"^(?:so|то есть|вернее) (\w{3,})\b", following, re.I)
    return not (
        clarification
        and len(following.split()) <= 4
        and re.search(r"\b" + clarification[1] + r"\w*\b", text, re.I)
    )


def transcript_evidence(sentences, words):
    """Index once. Keep unknown confidence distinct from a measured error."""
    by_sentence = []
    cursor = 0
    for i, s in enumerate(sentences):
        while cursor < len(words) and words[cursor]["start"] < s["start"]:
            cursor += 1
        first = cursor
        while cursor < len(words) and words[cursor]["start"] < s["end"]:
            cursor += 1
        group = words[first:cursor]
        intro = premise(s, group)
        at = intro[0] if intro else s["start"]
        lead = [w for w in group if at <= w["start"] < at + 3000]
        early = (
            concepts(" ".join(w["text"] for w in lead)) if all(w.get("word") for w in lead) else set()
        )
        values = [w["confidence"] for w in group if w.get("confidence") is not None]
        flags = set()
        low = sum(x < 0.6 for x in values)
        if low:
            flags.add("Check low-confidence words against the audio.")
        if any(
            w.get("confidence") is not None
            and w["confidence"] < 0.6
            and w["text"][:1].isupper()
            and len(w["text"].strip(".,!?")) > 1
            for w in group[1:]
        ):
            flags.add("Verify a possible name or acronym.")
        if group and len(values) < len(group):
            flags.add("Some words lack confidence evidence.")
        if REVERSAL.search(s["text"]) or HANGING.search(s["text"]) or BROKEN.search(s["text"]):
            flags.add("Check broken wording or repeated negation.")
        text = s["text"].strip()
        following = sentences[i + 1]["text"] if i + 1 < len(sentences) else ""
        by_sentence.append(
            SentenceEvidence(
                opening=intro,
                early=early,
                known=len(values),
                low=low,
                weak_end=bool(values and sum(values) / len(values) < 0.65),
                flags=flags,
                barrier=bool(PROMO.search(text) or AGENDA.search(text) or TRANSITION.search(text)),
                pivot=bool(PIVOT.search(text)),
                demo=bool(DEMO.search(text)),
                can_close=complete_ending(text, following),
                resolution=bool(RESOLUTION.search(text)),
                actionable=bool(ACTION.search(text)),
                tokens=re.findall(r"\w+", text.casefold()),
            )
        )
    return by_sentence


def premise(row, group):
    text = row["text"].strip()
    a = row["start"]
    filler = FILLER.match(text)
    if filler:
        n = len(filler.group().split())
        if (
            len(group) > n
            and all(w.get("word") for w in group[: n + 1])
            and text == " ".join(w["text"] for w in group)
        ):
            text = text[filler.end() :]
            a = group[n]["start"]
    # Check the substantive clause even when a filler cannot safely be trimmed.
    clause = re.sub(r"^(?:so,? |ну,? )", "", FILLER.sub("", text), flags=re.I)
    if (
        row["text"].strip()[:1].islower()
        or DEPENDENT.search(clause)
        or re.search(r"\b(?:um|uh|said|говорит|ээ|not,|не,)$", text, re.I)
        or INTRO.search(clause)
        or REFERENCE.search(clause)
        or len(clause.split()) < (3 if clause.endswith("?") else 4)
    ):
        return None
    return a, text


def visual_tail(end, sentences, index, frames, ceiling):
    """Use at most two measured samples in a speech gap. Never cross a scene."""
    if index + 1 >= len(sentences):
        return end
    stop = min(ceiling, sentences[index + 1]["start"], end + 2000)
    pos = bisect_left(frames, end, key=lambda f: f["at"])
    tail = end
    for frame in frames[pos : pos + 2]:
        if frame["at"] > stop or frame.get("scene") or frame.get("activity") is None:
            break
        tail = frame["at"]
        if tail - end >= 1000 and frame["activity"] < 0.06:
            break
    return tail


def outcome(opening, closing, *, linked, question_link, boundary, demo, active):
    """Alternative evidence for a payoff, independent of V3's closing keyword list."""
    if not boundary:
        return None
    if active and REACTION.search(closing) and (demo or linked):
        return "reaction"
    if RESULT.search(closing) and (linked or demo and active):
        return "demonstration" if demo else "story"
    if TURN.search(closing) and linked:
        return "contrast"
    if question_link and len(closing.split()) >= 5:
        return "answer"
    if linked and opening.endswith((".", "!", "?")) and re.search(r"\d", opening + " " + closing):
        return "education"
    return None


def phrases(text):
    return [re.findall(r"\w+", x.casefold()) for x in text.split(",") if re.search(r"\w", x)]


def matches(text, terms):
    if not terms:
        return 0
    words = " " + " ".join(re.findall(r"\w+", text.casefold())) + " "
    return sum(" " + " ".join(t) + " " in words for t in terms)


def excluded(text, rules):
    return bool(matches(text, phrases((rules or {}).get("excluded", ""))))


def reject(rejections, start, end, reason):
    # Keep a bounded sample, without copying transcript text.
    if rejections is not None and len(rejections) < 12:
        rejections.append(dict(start=start, end=end, reason=reason))


OUTRO = re.compile(
    r" (?:and (?:that is|that's) why I made this video(?: and this approach)?"
    r"|(?:and |(?<=[,.!] ))(?:please |don't forget to )?(?:subscribe(?: to my channel)?"
    r"|(?:watch|check out) (?:my|the) (?:next|other) video))[.!]$",
    re.I,
)


def payoff_end(closing, words, floor):
    match = OUTRO.search(closing["text"])
    if not match:
        return closing["end"]
    payoff = closing["text"][: match.start()].rstrip(",")
    if (
        len(payoff.split()) < 6
        or not RESOLUTION.search(payoff)
        or not complete_ending(payoff.rstrip(".!") + ".", "")
    ):
        return closing["end"]
    tail = [w for w in words if closing["start"] <= w["start"] < closing["end"]]
    # Whisper can fall back to a whole segment with no individual word times.
    if [w["text"] for w in tail] != closing["text"].split():
        return closing["end"]
    boundary = len(payoff.split())
    cut = tail[boundary - 1]["end"]
    if (
        floor <= cut <= tail[boundary]["start"]
        and tail[-1]["end"] == closing["end"]
        and all(w.get("word") and (w.get("confidence") or 0) >= 0.6 for w in tail[boundary - 1 :])
    ):
        return cut
    return closing["end"]


def find_local(
    source, sentences, minimum, maximum, campaign=None, audience="", rejections=None, words=(), frames=()
):
    """Rank complete runs. Signal values describe observable evidence, not emotions."""
    rules = campaign or {}
    minimum = max(minimum, rules.get("minimum", minimum))
    maximum = min(maximum, rules.get("maximum", maximum))
    topics = phrases(rules.get("topics", ""))
    interests = concepts(audience)
    corpus = [concepts(s["text"]) for s in sentences]
    common = Counter(t for terms in corpus for t in terms)

    def center(k):
        values = [s[k] for s in sentences if s.get(k) is not None]
        return median(values) if values else None

    loud, motion = center("level_db"), center("activity")
    choices = []
    transcript = transcript_evidence(sentences, words)
    for i, start in enumerate(sentences):
        prev_dependent = i > 0 and sentences[i - 1]["text"].lower().startswith(("и ", "чтобы "))
        early = transcript[i].early
        intro = transcript[i].opening
        if not intro:
            continue
        a, opening = intro
        if (
            start.get("opening_confidence") is not None
            and start["opening_confidence"] < 0.65
            or re.search(r"^\w+ть\b", opening)
            and prev_dependent
        ):
            continue
        prev = sentences[i - 1] if i else None
        if (
            prev
            and not prev["text"].endswith((".", "!", "?", "…"))
            and (prev.get("pause_after") or 0) < 650
        ):
            continue
        seen, recurring = set(), set()
        tokens = Counter()
        question = None
        covered = 0
        emphasis = activity = False
        flags = set()
        low = known = 0
        demo = False
        follow_until = -1
        for j in range(i, len(sentences)):
            end = sentences[j]
            evidence = transcript[j]
            closing = end["text"].strip()
            duration = end["end"] - a
            if (
                duration > maximum * 1000
                or evidence.barrier
                or (j > i and (evidence.pivot or (sentences[j - 1].get("pause_after") or 0) > 2800))
            ):
                break
            covered += (end["end"] - max(a, end["start"])) * end["density"]
            flags.update(evidence.flags)
            known += evidence.known
            low += evidence.low
            demo |= evidence.demo
            tokens.update(evidence.tokens)
            if closing.endswith("?"):
                question = j
            links = seen & corpus[j]
            recurring.update(links)
            seen.update(corpus[j])
            emphasis |= (
                loud is not None and end.get("level_db") is not None and end["level_db"] > loud + 2
            )
            activity |= (
                motion is not None
                and end.get("activity") is not None
                and end["activity"] > max(0.06, motion * 1.6)
            )
            if duration < minimum * 1000 or j == i or covered / duration < 0.55:
                continue
            if not evidence.can_close:
                continue
            distinct = {t for t in recurring if common[t] <= max(5, len(sentences) * 0.25)}
            answered = question is not None and 1 <= j - question <= 4
            resolution = evidence.resolution
            actionable = evidence.actionable
            # Finish up to two adjacent instructions when they return to the same example.
            follow = j <= follow_until and bool(links & (corpus[j - 1] | corpus[j - 2]))
            callback = bool(links and (follow or resolution or actionable or closing.endswith("!")))
            boundary = end.get("scene") or (end.get("pause_after") or 0) > 450
            linked = bool(corpus[i] & distinct and links & distinct)
            kind = outcome(
                opening,
                closing,
                linked=linked,
                question_link=question == i and bool(corpus[i] & distinct) and bool(links),
                boundary=boundary or j + 1 == len(sentences),
                demo=demo,
                active=activity or emphasis,
            )
            if (
                resolution
                and boundary
                and j == i + 2
                and links & corpus[j - 1] & distinct
                and re.match(r"^(?:they|it|this|these|они|это|он|она)\b", sentences[i + 1]["text"], re.I)
                and re.match(r"^(?:therefore|that's why|поэтому|таким образом)\b", closing, re.I)
            ):
                kind = "conclusion"
            classic = (
                (callback or (answered and (resolution or links & corpus[question])))
                and (corpus[i] & recurring or question == i)
                and len(distinct) >= (1 if answered and (actionable or resolution) else 2)
                and (j > i + 1 or answered and (resolution or actionable))
            )
            if (
                not (classic or kind)
                or j - i > 10
                and not (follow or corpus[i] & links or resolution and corpus[i] & corpus[j - 1])
            ):
                continue
            if evidence.weak_end or (known and low * 2 >= known):
                reject(rejections, a, end["end"], "Unreliable transcript or closing words")
                continue
            diversity = len(tokens) / tokens.total()
            if diversity < 0.32 or max(tokens.values()) / tokens.total() > 0.28:
                continue
            text = " ".join(s["text"] for s in sentences[i : j + 1])

            match = matches(text, topics)
            interest = bool(interests & seen)
            hook = opening.endswith("?") or bool(
                re.match(r"^(?:как(?:ого|ая|ой)?|зачем|почему|сколько|why|how|what)\b", opening, re.I)
            )
            contrast = bool(SURPRISE.search(opening))
            # Prefer a short, linked setup over a long lead-in to the same payoff.
            components = dict(
                opening=20 if hook else 16 if contrast else 12 if len(opening.split()) <= 15 else 7,
                context=10 + 5 * bool(corpus[i] & links) + 5 * bool(links & corpus[j - 1]),
                information=round(15 * min(1, diversity / 0.75, len(seen) / max(4, duration / 3500))),
                pacing=round(12 * min(1, covered / duration / 0.85)) + 3 * bool(boundary),
                payoff=8
                + 5 * (resolution or kind is not None)
                + 4 * (answered or kind == "answer")
                + 3 * actionable,
                engagement=4 * emphasis + 3 * activity + 3 * closing.endswith("!"),
            )
            if topics or interests:
                components["relevance"] = 10 * bool(match) + 4 * interest
            if start["end"] - a > 3000 and early:
                if not early & recurring and not hook:
                    components["opening"] = max(3, components["opening"] - 4)
            if follow:
                components["payoff"] = min(20, choices[-1][0]["components"]["payoff"] + 2)
            if low:
                # Discount the share of information and context supported by weak words.
                components["reliability"] = -round(
                    (components["context"] + components["information"]) * low / known
                )
            rank = round(
                100 * sum(components.values()) / (100 + 10 * bool(topics) + 4 * bool(interests))
            )
            if rank < 62:
                reject(rejections, a, end["end"], "Below editorial threshold")
                continue
            if excluded(text, rules):
                reject(rejections, a, end["end"], "Excluded campaign phrase in transcript")
                continue
            signals = [
                "question-led opening"
                if hook
                else "number or contrast in opening"
                if contrast
                else "premise followed by explanation"
                if kind == "conclusion"
                else "action setup"
                if kind in ("demonstration", "reaction")
                else "recurring opening topic",
                kind
                if kind
                else "question followed by closing statement"
                if answered
                else "linked practical steps"
                if follow
                else "linked conclusion"
                if resolution
                else "practical closing cue"
                if actionable
                else "emphatic callback",
                f"{covered / duration:.0%} speech",
            ]
            if emphasis:
                signals.append("above-median volume")
            if activity:
                signals.append("motion peak")
            if match:
                signals.append("campaign phrase match")
            if interest:
                signals.append("audience term match")
            b = end["end"]
            review = set(flags)
            reversal = bool(POLARITY.search(text))
            if reversal:
                review.add("Check a possible reversal of meaning against the audio.")
            if a != start["start"]:
                signals.append("timed filler removed")
            if demo or kind == "reaction":
                review.add("Check the visible outcome and any unfinished screen text.")
                b = visual_tail(b, sentences, j, frames, a + maximum * 1000)
                if b != end["end"]:
                    signals.append("visual hold")
            if follow:
                # Replace the shorter alternative only after all campaign and quality checks.
                choices.pop()
            if not follow:
                follow_until = -1
            if actionable and not follow:
                for k in range(j + 1, min(j + 3, len(sentences))):
                    step = sentences[k]
                    if (
                        step["start"] - sentences[k - 1]["end"] >= 500
                        or step["end"] - b > 6000
                        or not NEXT_STEP.search(step["text"])
                    ):
                        break
                    follow_until = k
            choices.append(
                (
                    dict(
                        id=digest([source, a, b, "structure4"]),
                        start=a,
                        end=b,
                        title=opening[:95],
                        local=True,
                        heuristic=rank,
                        components=components,
                        signals=signals,
                        categories=[kind] if kind else [],
                        review=sorted(review),
                        uncertainty="high" if REVERSAL.search(text) or reversal else "medium",
                        evidence=[start["id"], end["id"]],
                        hook="",
                        alternatives=[],
                    ),
                    set(tokens),
                    distinct,
                )
            )
    selected = []
    for item, tokens, terms in sorted(
        choices,
        key=lambda x: (x[0]["uncertainty"] == "high", -x[0]["heuristic"], x[0]["end"] - x[0]["start"]),
    ):
        if any(
            min(item["end"], old["end"]) > max(item["start"], old["start"])
            or len(tokens & prior) / min(len(tokens), len(prior)) >= 0.8
            or bool(terms | other)
            and len(terms & other) / len(terms | other) > 0.65
            for old, prior, other in selected
        ):
            continue
        selected.append((item, tokens, terms))
    # After competition only. Never promote an abstention or remove a campaign CTA.
    if not campaign and words:
        endings = {s["end"]: s for s in sentences}
        for item, _, _ in selected:
            if (
                item["categories"] != ["conclusion"]
                or item["uncertainty"] == "high"
                or "visual hold" in item["signals"]
            ):
                continue
            cut = payoff_end(endings[item["end"]], words, item["start"] + minimum * 1000)
            if cut < item["end"]:
                item["end"] = cut
                item["id"] = digest([source, item["start"], cut, "structure4"])
                item["signals"].append("promotional outro removed")
    return [item for item, _, _ in selected]
