import json

import pytest
from conftest import ingest
from test_media import wait

from backend import selection as ai
from backend.analysis import Options, merge, pauses
from backend.queue import Wait


def pick():
    return dict(
        first=0,
        last=1,
        anchor=0,
        evidence=[1],
        categories=["story"],
        title="Example",
        hook="",
        strengths="a",
        weaknesses="",
        incomplete=False,
        misleading=False,
        uncertainty="low",
        rubric={k: 81 for k in ai.BASE["weights"]},
    )


def test_ranking():
    s = [dict(id=i, start=i * 10000, end=(i + 1) * 10000, text=str(i)) for i in range(5)]

    def evaluate(**changes):
        return ai.evaluate(ai.Pick(**{**pick(), **changes}), s, Options(), ai.BASE)

    assert not evaluate(first=5) and not evaluate(evidence=[9]) and not evaluate(misleading=True)
    assert not evaluate(first=1, anchor=1)
    a = evaluate()
    assert a["score"] == 81 and a["rubric"]["visual"] is None
    assert len(ai.compete([a, a])) == 1
    assert ai.compete([]) == []
    with pytest.raises(ValueError):
        evaluate(categories=["unknown"])
    with pytest.raises(ValueError):
        evaluate(rubric={**pick()["rubric"], "hook": 101})
    assert len(list(ai.windows(s, 140))) > 1


def test_overlap():
    words = [dict(start=0, end=600, text="Hi")]
    merge(
        words, [dict(start=510, end=700, text="hi"), dict(start=2000, end=2400, text="end")], 500, 2500
    )
    assert len(words) == 2
    assert pauses(words, [[n, -90] for n in range(0, 2400, 100)]) == [[800, 1800]]


def test_mock_quota(client, source, monkeypatch):
    path = ingest(client, source)
    p = client.get(path).json()

    def request(i):
        return ai.request(p, "select", dict(index=i), [], lambda *_: None)

    with pytest.raises(Wait):
        request(0)
    monkeypatch.setitem(ai.config, "GEMINI_API_KEY", "mock")
    monkeypatch.setitem(ai.config, "GEMINI_MODEL", "mock")
    monkeypatch.setitem(ai.config, "GEMINI_FREE_TIER_CONFIRMED", "true")
    monkeypatch.setitem(ai.config, "GEMINI_MAX_REQUESTS_PER_MINUTE", "10")
    calls = []

    class Rate(Exception):
        code = 429

    def generate(*args):
        calls.append(1)
        if len(calls) == 2:
            raise Rate()
        return json.dumps(dict(candidates=[pick()])), 123

    monkeypatch.setattr(ai, "generate", generate)
    assert request(1) == request(1) and len(calls) == 1
    with pytest.raises(Wait, match="WAITING_FOR_QUOTA"):
        request(2)
    assert request(2) == request(1) and len(calls) == 3


def test_no_audio(client, source):
    path = ingest(client, source)
    for _ in range(2):
        job = client.post(path + "/analyze", json={}).json()
        result = wait(client, job["id"])
        assert result["state"] == "COMPLETED", result["error"]
        assert client.get(path + "/analysis").json()["words"] == []


def test_mock_copy(client, source, monkeypatch):
    path = ingest(client, source)
    for k, v in {
        "GEMINI_API_KEY": "mock",
        "GEMINI_MODEL": "mock",
        "GEMINI_FREE_TIER_CONFIRMED": "true",
        "GEMINI_MAX_REQUESTS_PER_MINUTE": "100",
    }.items():
        monkeypatch.setitem(ai.config, k, v)
    metadata = dict(TikTok="a", Reels="b", Shorts="c")
    monkeypatch.setattr(ai, "generate", lambda *args: (json.dumps(metadata), 23))
    plan = dict(start=0, end=2000, cues=[dict(start=100, end=1000, text="hello")])
    assert client.post(path + "/suggest", json=plan).status_code == 403
    assert client.post(path + "/suggest?consent=true", json=plan).json() == metadata
