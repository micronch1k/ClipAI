from types import SimpleNamespace

from backend import analysis, media
from backend import caption_review as review


def sample(text="the DOB satellites"):
    return [
        dict(start=i * 300, end=i * 300 + 300, text=t, word=True, confidence=0.4 if i == 1 else 0.9)
        for i, t in enumerate(text.split())
    ]


def test_hyphenated_suffix_keeps_independent_highlights(tmp_path):
    plan = media.Plan(start=0, end=600, style="Creator", smart_captions=True,
                      cues=sample("high -frequency"))
    media.captions(plan, tmp_path)
    assert "high-frequency" in (tmp_path / "text.srt").read_text(encoding="utf-8-sig")
    ass = (tmp_path / "text.ass").read_text(encoding="utf-8-sig")
    assert "0:00:00.00,0:00:00.30" in ass and "0:00:00.30,0:00:00.60" in ass
    assert "}-frequency" in ass and "high{" in ass


def test_question_turn_without_pause():
    words = sample("You could just be sure Are you wearing a hoodie right now?")
    plan = media.Plan(start=0, end=3600, cues=words, style="Highlight")

    def cards():
        return list(media.groups(media.mapped(plan), 10, plan))

    assert cards()[0][-1].text == "you"  # Saved plan
    plan.question_boundaries = True
    for plan.style in ("Highlight", "Creator"):
        parts = cards()
        assert parts[1][0].text == "Are"
        assert all(len(part) >= 2 for part in parts)
        assert [word for part in parts for word in part] == list(media.mapped(plan))
    plan.style = "Highlight"
    plan.cues[-1].text = "now."
    assert cards()[0][-1].text == "you"


def test_only_offer_aligned_attested_spelling():
    words = sample()
    alt = sample("the Dove satellites")
    review.compare(words, alt, ["Dove"])
    assert words[1] == dict(sample()[1], disputed=True, alternative="Dove")
    for change in [
        dict(confidence=None),
        dict(confidence=0.95),
        dict(word=False),
        dict(start=600, end=800),
    ]:
        words = sample()
        words[1].update(change)
        review.compare(words, alt, ["Dove"])
        assert "alternative" not in words[1]
    words = sample()
    review.compare(words, alt, [])
    assert "alternative" not in words[1]


def test_repetitions_deletions_and_ru_not_rewritten():
    for original, alternate in [
        ("we we did", "we did"),
        ("I did it", "I never did it"),
        ("он не ответил", "он ответил"),
        ("код 30 см", "код 30cm"),
    ]:
        words = sample(original)
        review.compare(words, sample(alternate), [])
        assert any(w.get("disputed") for w in words)
        for w in words:
            w.pop("disputed", None)
        assert words == sample(original)


def test_comparison_reuses_cache_and_model(tmp_path, monkeypatch):
    words = sample() + [dict(sample()[2], text="Dove", start=1000, end=1400)]
    result = dict(words=words, language="en", candidates=[dict(start=0, end=900)])
    monkeypatch.setattr(analysis, "audio", lambda *_: [1])

    def decode(samples, **kwargs):
        assert kwargs["hotwords"] == "Dove" and kwargs["language"] == "en"
        return [
            SimpleNamespace(
                words=[
                    SimpleNamespace(start=w["start"] / 1000, end=w["end"] / 1000, word=w["text"])
                    for w in sample("the Dove satellites")
                ]
            )
        ], None

    for model in [SimpleNamespace(transcribe=decode), object()]:
        words[1] = sample()[1]
        review.recheck(result, tmp_path, None, analysis.Options(model="small"), model, lambda *_: None)
        assert words[1]["alternative"] == "Dove"


def test_new_groups_respect_splice_and_keep_source_times(tmp_path):
    plan = media.Plan(
        start=0,
        end=1600,
        cuts=[(600, 1000)],
        style="Creator",
        cues=[
            *sample("it is"),
            dict(sample()[2], start=1000, end=1300, text="80"),
            dict(sample()[2], start=1300, end=1600, text="%"),
        ],
    )
    media.captions(plan, tmp_path)
    assert "it is 80 %" in (tmp_path / "text.srt").read_text(encoding="utf-8-sig")
    plan.smart_captions = True
    media.captions(plan, tmp_path)
    srt = (tmp_path / "text.srt").read_text(encoding="utf-8-sig")
    assert "00:00:00,600 --> 00:00:01,200\n80%" in srt
    assert "00:00:00,000 --> 00:00:00,600\nit is" in srt
    assert plan.cues[2].start == 1000
