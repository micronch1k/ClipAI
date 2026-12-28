import pytest

from backend.analysis import Options
from backend.automatic import plan_for, trim_pauses
from backend.local import find_local
from backend.media import groups, mapped
from scripts.selection_examples import QA, units


@pytest.mark.parametrize("prefix", ["Hello everyone, ", "Welcome back, ", "Всем привет, "])
def test_intro_is_not_a_hook(prefix):
    assert not find_local("test", units([prefix + QA[0], *QA[1:]]), 15, 15)


def test_unfinished_or_qualified_answer():
    for suffix in ["Only when the camera is stationary.", "При условии, что камера неподвижна."]:
        assert not find_local("test", units([*QA, suffix]), 15, 15)
    assert not find_local("test", units([*QA[:2], QA[-1][:-1] + " because."]), 15, 15)


def test_finish_linked_instruction_within_limits():
    rows = units(
        [
            *QA[:2],
            "Instead, use fixed camera exposure for stable footage.",
            "Press the camera exposure lock button.",
        ]
    )
    assert find_local("test", rows, 15, 20)[0]["end"] == 20000
    assert find_local("test", rows, 15, 16)[0]["end"] == 15000
    assert find_local("test", rows, 15, 20, {"excluded": "lock button"})[0]["end"] == 15000


def test_opening_requires_observed_word_times():
    rows = units(["Bright lights made our camera footage flicker.", *QA[1:]])
    words = [dict(start=0, text="Bright", word=True), dict(start=3100, text="camera", word=True)]

    def opening():
        return find_local("test", rows, 15, 15, words=words)[0]["components"]["opening"]

    assert opening() == 8
    words[1]["start"] = 2900
    assert opening() == 12
    words[0]["word"] = False
    assert opening() == 12


def test_protected_beat_and_repeated_cut_budget():
    item = dict(start=0, end=10000)
    data = dict(
        words=[dict(start=0, end=700, text="Start"), dict(start=3600, end=3800, text="Next")],
        pauses=[[1000, 3300], [4200, 6500]],
    )
    assert trim_pauses(item, data, [], "Fast", 1) == [(1030, 3270)]
    data["words"][0]["text"] = "[laughter]"
    assert trim_pauses(item, data, [], "Fast", 1) == [(4230, 6470)]
    assert not trim_pauses(dict(item, categories=["humor"]), data, [], "Fast", 1)


def test_lesson_keeps_demonstration_and_caption_phrase():
    words = [
        dict(start=i * 400, end=i * 400 + 400, text=w, word=True)
        for i, w in enumerate("а теперь резко дёрнем за листок.".split())
    ]
    words.append(dict(start=5200, end=5800, text="Готово.", word=True))
    data = dict(words=words, pauses=[[2600, 5000]], sentences=[])

    def make(**settings):
        return plan_for(
            dict(media=dict(width=1280, height=720, audio=[])),
            Options(editing=dict(preset="Educational Creator", **settings)),
            data,
            dict(start=0, end=6000, local=True),
            [],
            {},
        )

    p = make()
    assert not p.speaker_auto and not p.events and not p.cuts
    assert p.layout == "stage" and p.style == "Creator"
    cards = list(groups(mapped(p), 10, p))
    assert [w.text for w in cards[0]] == [w["text"] for w in words[:6]]
    custom = make(style="Gaming", size=44, pacing="Fast")
    assert custom.style == "Gaming" and custom.size == 44 and custom.cuts
