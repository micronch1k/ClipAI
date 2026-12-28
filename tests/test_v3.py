import pytest
from conftest import ingest
from test_analysis import pick

from backend import selection
from backend.analysis import Options
from backend.core import DATA, atomic, db, digest, project
from backend.local import find_local
from scripts.selection_examples import CASES, QA, units


@pytest.mark.parametrize("name", CASES)
def test_labeled(name):
    lines, count = CASES[name]
    rows = units(lines)
    clips = find_local("test", rows, 10, 15)
    assert len(clips) == count
    for c in clips:
        first, last = c["evidence"]
        assert (c["start"], c["end"]) == (rows[first]["start"], rows[last]["end"])
        assert rows[last]["text"].endswith((".", "!"))
        assert c["heuristic"] == sum(c["components"].values()) and "score" not in c
        if name == "late answer":
            assert first == 45


def test_evidence_and_campaign():
    rows = units(QA)
    base = find_local("test", rows, 10, 15)[0]
    assert base["components"]["engagement"] == 0
    for i, r in enumerate(rows):
        r.update(activity=0.2 if i == 1 else 0, level_db=-10 if i == 1 else -21)
    ranked = find_local("test", rows, 10, 15, {"topics": "fixed exposure"})[0]
    assert ranked["components"]["engagement"] == 7
    assert ranked["components"]["relevance"] == 10
    assert ranked["heuristic"] > base["heuristic"]
    assert not find_local("test", rows, 10, 15, {"minimum": 16})
    assert not find_local("test", rows, 10, 15, {"maximum": 11})
    rules = {"excluded": "other, CAMERA sensor"}
    assert not find_local("test", rows, 10, 15, rules)
    assert not selection.evaluate(
        selection.Pick(**pick()), rows, Options(minimum=1), selection.BASE, rules
    )


def test_local_request_estimate_and_campaign(client, source, monkeypatch):
    path = ingest(client, source)
    pid = path.split("/")[-1]
    p = project(pid)
    monkeypatch.setitem(selection.config, "GEMINI_MODEL", "offline-test")
    monkeypatch.setitem(selection.config, "GEMINI_MAX_REQUESTS_PER_PROJECT", "1")
    assert client.post(path + "/estimate", json={}).json() is None
    opts = Options()
    folder = DATA / pid / "fixture"
    folder.mkdir()
    data = dict(
        sentences=units(QA * 3),
        chunks=digest(["local5", p["sha"], opts.language, opts.model, 0]),
        local_range=None,
    )
    atomic(folder / "analysis.json", data)
    with db(True) as c:
        c.execute("UPDATE projects SET analysis='fixture' WHERE id=?", (pid,))
    monkeypatch.setattr(selection, "windows", lambda s, b: [s[:5], s[4:]])
    estimate = client.post(path + "/estimate", json={}).json()
    assert estimate["windows"] == estimate["requests"] == 2 > estimate["remaining"]
    setup, batches = selection.selection_batches(opts, {}, data["sentences"])
    key = selection.request_inputs(p, "select", {**setup, "sentences": batches[0]}, [])[3]
    atomic(folder.parent / (key + ".json"), [])
    assert client.post(path + "/estimate", json={}).json()["requests"] == 1
    assert client.post(path + "/estimate", json={"language": "ru"}).json() is None
    with db() as c:
        assert not c.execute("SELECT 1 FROM requests WHERE project=?", (pid,)).fetchone()
    campaign = client.post(
        "/api/v1/campaigns", json=dict(name="QA", minimum=1, maximum=3, excluded="camera sensor")
    ).json()
    client.post(path + "/campaign?key=" + campaign["id"])
    assert client.post(path + "/analyze", json={"offline_search": True}).status_code == 422
    res = client.post(
        path + "/check",
        json=dict(start=0, end=2000, cues=[dict(start=0, end=1000, text="Camera sensor!")]),
    )
    assert any("Excluded" in x for x in res.json()["blocked"])
