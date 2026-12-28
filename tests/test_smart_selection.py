from copy import deepcopy

import pytest
from conftest import ingest
from test_media import wait

from backend.core import DATA, atomic, digest, project
from backend.local import find_local, payoff_end
from scripts.selection_examples import QA, units


@pytest.mark.parametrize("suffix", [
    "and that is why I made this video and this approach.",
    "and please subscribe to my channel!",
    "and check out my next video.",
])
def test_promotional_tail_needs_verified_payoff_and_duration(suffix):
    text = "Therefore we need to develop a system " + suffix
    words = timed([text])
    row = dict(text=text, start=words[0]["start"], end=words[-1]["end"])
    cut = words[6]["end"]
    assert payoff_end(row, words, cut) == cut
    assert payoff_end(row, [dict(row, word=False, confidence=None)], 0) == row["end"]
    assert payoff_end(row, words, cut + 1) == row["end"]
    words[-1]["confidence"] = 0.2
    assert payoff_end(row, words, cut) == row["end"]


@pytest.mark.parametrize("ending", [
    "Therefore we need every volunteer to subscribe.",
    "Therefore we need a system and subscribe to receive safety alerts.",
    "Therefore we need a system and this video was sponsored by Acme.",
    "Therefore we need a system and watch my next video. Wow!",
])
def test_keep_meaningful_endings(ending):
    words = timed([ending])
    row = dict(text=ending, start=words[0]["start"], end=words[-1]["end"])
    assert payoff_end(row, words, 0) == row["end"]


def timed(lines):
    return [
        dict(
            start=row["start"] + i * 300,
            end=row["start"] + i * 300 + 280,
            word=True,
            confidence=0.98,
            text=token,
        )
        for row in units(lines)
        for i, token in enumerate(row["text"].split())
    ]


@pytest.mark.parametrize(
    "opening",
    [
        "Why does she keep changing the camera exposure?",
        "As I mentioned earlier, camera exposure varies.",
        "Same thing with camera exposure.",
        "So they changed the camera exposure.",
        "Как он изменил настройки camera exposure?",
    ],
)
def test_unintroduced_opening(opening):
    assert not find_local("qa", units([opening, *QA[1:]]), 15, 15)


@pytest.mark.parametrize(
    "pivot",
    [
        "So let's begin.",
        "The second part is camera exposure.",
        "Thanks for joining us today.",
    ],
)
def test_no_agenda_or_new_section_in_answer(pivot):
    assert not find_local("qa", units([QA[0], pivot, *QA[1:]]), 20, 20)


def test_trim_requires_verified_fillers_and_respects_minimum():
    lines = ["You know, " + QA[0], *QA[1:]]
    rows, words = units(lines), timed(lines)
    original = deepcopy(words)
    (clip,) = find_local("qa", rows, 14, 15, words=words)
    assert clip["start"] == 600 and clip["title"] == QA[0] and words == original
    assert not find_local("qa", rows, 15, 15, words=words)
    words[0]["word"] = False
    assert find_local("qa", rows, 15, 15, words=words)[0]["start"] == 0


def test_low_confidence_name_inside_and_unreliable_ending():
    lines = [QA[0], "Director Robin changed our camera exposure.", QA[-1]]
    rows, words = units(lines), timed(lines)
    (clean,) = find_local("qa", rows, 15, 15, words=words)
    next(w for w in words if w["text"] == "Robin")["confidence"] = 0.1
    (flagged,) = find_local("qa", rows, 15, 15, words=words)
    assert flagged["heuristic"] < clean["heuristic"]
    assert any("name" in msg for msg in flagged["review"])
    for w in words:
        if w["start"] >= 10000:
            w["confidence"] = 0.2
    rejected = []
    assert not find_local("qa", rows, 15, 15, words=words, rejections=rejected)
    assert "Unreliable" in rejected[0]["reason"]


def test_opposing_claims_are_flagged_without_editing():
    lines = [QA[0], "Exposure is stable but exposure is not stable.", QA[-1]]
    rows = units(lines)
    (c,) = find_local("qa", rows, 15, 15)
    assert c["uncertainty"] == "high" and any("reversal" in w for w in c["review"])
    assert rows == units(lines)


def test_contrast_with_one_shared_verb_and_duplicate():
    lines = [
        "I met my entire team at the festival.",
        "You can meet talented artists there but tickets are expensive.",
    ]
    (c,) = find_local("qa", units(lines * 2), 10, 10)
    assert c["categories"] == ["contrast"]
    assert not find_local("qa", units(lines), 10, 10, campaign={"excluded": "talented artists"})


def test_question_followed_by_answer_needs_qualification():
    lines = ["How long can satellites operate?", "Our satellites operate for seven months."]
    (c,) = find_local("qa", units(lines), 10, 10)
    assert c["categories"] == ["answer"]
    assert not find_local("qa", units(lines + ["Only if their batteries last."]), 10, 10)


@pytest.mark.parametrize(
    "ending,kind",
    [
        ("The cylinder stayed on the table.", "demonstration"),
        ("Wow!", "reaction"),
    ],
)
def test_measured_outcome_hold_never_crosses_scene_speech_or_limit(ending, kind):
    rows = units(
        [
            "Can a cylinder remain upright?",
            "Pull the paper under the cylinder.",
            ending,
            "Moving on to another experiment.",
        ]
    )
    rows[1]["activity"] = 0.5
    rows[0]["activity"] = rows[2]["activity"] = 0.01
    rows[2]["pause_after"] = 1600
    rows[3].update(start=16600, end=21600)
    frames = [dict(at=t, activity=0.02, scene=False) for t in (15400, 16400, 17400)]

    def select(maximum):
        (c,) = find_local("qa", rows, 15, 20, frames=frames, campaign={"maximum": maximum})
        assert c["categories"] == [kind] and "score" not in c
        return c["end"]

    assert select(20) == 16400 and select(15) == 15000
    frames[1]["scene"] = True
    assert select(20) == 15400
    frames.clear()
    assert select(20) == 15000


def test_do_not_end_on_clarification_or_unfinished_instruction():
    for extra in ["Which means the sensor must stay cold.", "So camera settings."]:
        clips = find_local("qa", units([*QA, extra]), 15, 15)
        assert all(c["end"] == 20000 for c in clips)
    assert not find_local("qa", units([*QA[:2], "Instead, set the camera exposure to."]), 15, 15)


def test_cached_offline_selection_preserves_old_revision_and_surfaces_review(client, source):
    path = ingest(client, source)
    pid = path.split("/")[-1]
    old = client.post(path + "/revisions", json=dict(start=0, end=2000)).json()["id"]
    original = client.get("/api/v1/revisions/" + old).json()["plan"]
    chunks = DATA / pid / digest(["local5", project(pid)["sha"], "en", "small", 0])
    chunks.mkdir()
    words = timed([QA[0], "Director Robin changed our camera exposure.", QA[-1]])
    for i, w in enumerate(words):
        w.update(start=i * 150, end=(i + 1) * 150)
        if w["text"] == "Robin":
            w["confidence"] = 0.15
    atomic(chunks / "0.json", dict(words=words, language="en", levels=[], frames=[]))
    job = client.post(
        path + "/analyze",
        json=dict(
            provider="local", offline_search=True, minimum=2, maximum=4, model="small", language="en"
        ),
    ).json()
    assert wait(client, job["id"])["state"] == "COMPLETED"
    result = client.get(path + "/analysis").json()
    assert "V4" in result["message"]
    (c,) = result["candidates"]
    draft = client.get("/api/v1/revisions/" + c["draft"]).json()
    assert not draft["approved"] and not draft["plan"]["speaker_auto"]
    check = client.post(path + "/check", json=draft["plan"]).json()
    assert any("possible name" in w for w in check["review"])
    assert client.get("/api/v1/revisions/" + old).json()["plan"] == original
