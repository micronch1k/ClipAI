from conftest import ingest

from backend.analysis import Options, pauses
from backend.automatic import plan_for, trim_pauses
from backend.media import mapped


def evidence():
    words = [
        dict(start=a, end=b, text=text, word=True)
        for a, b, text in [(100, 800, "One"), (2100, 2800, "two."), (4100, 4800, "Three")]
    ]
    levels = [[t, -60] for t in range(0, 6000, 100)]
    return dict(words=words, pauses=pauses(words, levels), sentences=[])


def test_quiet_interior_only():
    words = [dict(end=800), dict(start=3300)]
    levels = {t: -60 for t in range(0, 3500, 100)}
    levels[1300] = -18
    del levels[2700]
    assert pauses(words, levels) == [[1500, 2600]]
    assert not pauses(words, [])
    assert not pauses(words, {t: -25 for t in levels})
    assert not pauses([dict(end=800), dict(start=1590)], levels)
    assert not pauses([dict(end=800), dict(start=6500)], levels)


def test_rhythm_and_motion_guards():
    data = evidence()
    item = dict(start=0, end=6000)

    def cuts(samples=()):
        return trim_pauses(item, data, samples, "Fast", 1000)

    data["words"][0]["text"] = "Ready?”"
    assert len(cuts()) == 1
    assert not cuts([dict(at=3800, activity=0.15)])
    assert not cuts([dict(at=3300, scene=True)])
    data["words"][1]["text"] = "Wait..."
    assert not cuts()


def test_multi_cut_mapping_and_intensity():
    data = evidence()
    item = dict(start=0, end=6000, local=True)
    p = dict(media=dict(width=1280, height=720, audio=["aac"]))

    def make(mode, **rules):
        return plan_for(p, Options(editing=dict(pacing=mode)), data, item, [], rules)

    assert not make("Natural").cuts
    assert not make("Fast", no_cuts=True).cuts
    assert len(make("Fast", minimum=5).cuts) == 1
    balanced = make("Balanced")
    fast = make("Fast")
    assert fast.length() < balanced.length() < 6000
    assert fast.cuts == [(1030, 1870), (3090, 3810)]
    assert [(w.start, w.end) for w in mapped(fast)] == [(100, 800), (1260, 1960), (2540, 3240)]
    assert fast.output_time(3090) is None and fast.output_time(3810) == 2250
    assert fast.length() == 4440
    data["words"].insert(1, dict(start=1300, end=1450, text="extra", word=True))
    assert make("Fast").cuts == [fast.cuts[1]]


def test_pause_action_checks_current_campaign(client, source):
    path = ingest(client, source)
    campaign = client.post("/api/v1/campaigns", json=dict(name="No cuts", no_cuts=True))
    client.post(path + "/campaign?key=" + campaign.json()["id"]).raise_for_status()
    response = client.post(
        path + "/pause-edits", json=dict(plan=dict(start=0, end=3000), editing=dict(pacing="Fast"))
    )
    assert response.status_code == 409 and "prohibited" in response.text


def test_pause_action_rechecks_cached_evidence_and_edits(client, source, monkeypatch):
    from backend import analysis
    from backend.core import DATA, atomic, db

    path = ingest(client, source)
    pid = path.split("/")[-1]
    folder = DATA / pid / "cached"
    folder.mkdir()
    atomic(folder / "0.json", dict(levels=[[t, -65] for t in range(0, 4000, 100)], frames=[]))
    atomic(
        folder / "analysis.json",
        dict(track=0, words=evidence()["words"][:2], pauses=[], chunks="cached", candidates=[]),
    )
    with db(True) as c:
        c.execute("UPDATE projects SET analysis='cached' WHERE id=?", (pid,))

    def suggest(**changes):
        plan = dict(start=0, end=4000, **changes)
        return client.post(path + "/pause-edits", json=dict(plan=plan, editing=dict(pacing="Fast")))

    # The moving test pattern must veto the cached audio-only suggestion.
    assert suggest().status_code == 409
    monkeypatch.setattr(analysis, "still_interval", lambda *_: True)
    assert suggest().json() == [[1030, 1870]]
    assert suggest(track=1).status_code == 409
    assert suggest(zoom=1500, layout="crop").status_code == 409
    assert suggest(cues=[dict(start=1100, end=1200, text="fixed", word=True)]).status_code == 409
