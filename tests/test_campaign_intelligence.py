import threading

import pytest
from conftest import ingest

from backend import main, queue, selection
from backend.analysis import Options
from backend.brief import extract, snapshot
from backend.local import find_local
from scripts.selection_examples import QA, units

BRIEF = """  Duration: 15–30 seconds
Preferred topics: cameras, exposure
Excluded phrases: gambling
Captions required
No zoom
Disclosure: #ad
Show the logo in the top right.  """


def test_confirmation_and_constraints(client, source):
    path = ingest(client, source)
    api = "/api/v1/campaigns"
    response = client.post(api + "/extract", json={"instructions": BRIEF}).json()
    assert response["manual"] == ["Show the logo in the top right."]
    rules = response["proposed"]
    assert rules == dict(
        minimum=15,
        maximum=30,
        topics="cameras, exposure",
        excluded="gambling",
        captions=True,
        no_zoom=True,
        disclosure="#ad",
    )
    proposal = dict(name="Example", instructions=BRIEF, **rules)
    assert client.post(api, json=proposal).status_code == 409
    assert not client.get(path).json()["campaign"]
    proposal.update(minimum=2, maximum=3)
    key = client.post(api + "?confirmed=true", json=proposal).json()["id"]
    assert client.get(api).json()[key]["instructions"] == BRIEF
    client.post(path + "/campaign?key=" + key).raise_for_status()
    plan = dict(start=0, end=2500, cues=[dict(start=0, end=2000, text="Camera")])

    def check(**edits):
        return client.post(path + "/check", json={**plan, **edits}).json()

    assert "disclosure" in str(check()["blocked"])
    assert "Missing disclosure" in str(check(metadata={"Reels": "#adventure"})["blocked"])
    plan["metadata"] = {"Shorts": "Example #ad"}
    assert not check()["blocked"]
    assert "Show the logo" in str(check()["review"])
    assert "duration" in str(check(end=3500)["blocked"])
    assert "captions" in str(check(burn=False)["blocked"])
    assert "Excluded" in str(check(metadata={"Shorts": "#ad Gambling"})["blocked"])
    assert "Excluded" in str(check(hook="Gambling", accept_hook=True)["blocked"])
    setup, _ = selection.selection_batches(Options(), {"campaign": snapshot(proposal)}, units(QA))
    assert "instructions" not in setup["campaign"] and "brief_digest" not in setup["campaign"]
    assert setup["campaign"]["topics"] == rules["topics"]


def test_ambiguous_instructions():
    assert not extract("Disclosure: #ad or #sponsor")["proposed"]
    result = extract(
        "Minimum: 40s\nMaximum: 25 seconds\nWin $100 after 5000 views\nDisclosure: #sponsor\nDisclosure: #ad"
    )
    assert not result["proposed"] and len(result["manual"]) == 5
    assert extract("Минимум 20 секунд\nМаксимум 40 сек.\nСубтитры обязательны\nБез склеек")[
        "proposed"
    ] == dict(minimum=20, maximum=40, captions=True, no_cuts=True)
    assert not extract("30-45\nCaptions optional\nUse music\nMaximum: 999s")["proposed"]


@pytest.mark.parametrize(
    "opening,expected",
    [
        ("In this video I fixed the camera exposure in 10 seconds.", True),
        ("In this video, I fixed the camera exposure in 10 seconds.", True),
        ("Why did the camera exposure fail?", True),
        ("In this video, I will discuss camera exposure.", False),
        ("In this video — we'll cover camera exposure.", False),
        ("In this video: we’re going to fix camera exposure.", False),
        ("Subscribe for camera exposure tips!", False),
        ("В этом видео, я расскажу про camera exposure.", False),
        ("В этом видео я исправил camera exposure.", True),
    ],
)
def test_agenda(opening, expected):
    rows = units(
        [
            opening,
            "Automatic exposure confused the camera sensor.",
            "Instead, fixed exposure kept the camera sensor stable.",
        ]
    )
    assert bool(find_local("qa", rows, 15, 15)) == expected


def test_rejection_feedback():
    rejected = []
    assert not find_local("qa", units(QA), 15, 15, {"excluded": "camera sensor"}, rejections=rejected)
    assert rejected == [dict(start=0, end=15000, reason="Excluded campaign phrase in transcript")]


@pytest.fixture
def manual_queue(monkeypatch):
    monkeypatch.setattr(main, "run", lambda *_: [])
    return lambda: queue.step(threading.Event())


@pytest.mark.parametrize("when", ["queued", "rendering"])
def test_stale_export(manual_queue, client, source, monkeypatch, when):
    path = ingest(client, source)
    rules = dict(name="QA", minimum=1, maximum=4)
    cid = client.post("/api/v1/campaigns", json=rules).json()["id"]
    client.post(path + "/campaign?key=" + cid).raise_for_status()
    rid = client.post(path + "/revisions", json=dict(start=0, end=2000)).json()["id"]
    url = "/api/v1/revisions/" + rid
    client.post(url + "/preview").raise_for_status()
    manual_queue()
    client.post(url + "/approve").raise_for_status()
    old = client.post(url + "/export").json()["id"]
    manual_queue()
    original = client.get("/api/v1/jobs/" + old + "/files/video.mp4")
    assert original.status_code == 200
    job = client.post(path + "/batch", json=[rid]).json()[0]

    def change():
        client.post("/api/v1/campaigns?replace=" + cid, json={**rules, "minimum": 3}).raise_for_status()

    calls = []
    render = queue.render

    def intercept(*args):
        calls.append(1)
        result = render(*args)
        change()
        return result

    monkeypatch.setattr(queue, "render", intercept)
    if when == "queued":
        change()
    manual_queue()
    assert len(calls) == int(when == "rendering")
    row = next(j for j in client.get("/api/v1/jobs").json() if j["id"] == job)
    assert row["state"] == "FAILED" and "Campaign changed" in row["error"] and not row["result"]
    assert client.get("/api/v1/jobs/" + job + "/files/video.mp4").status_code == 404
    assert client.get("/api/v1/jobs/" + old + "/files/video.mp4").content == original.content
    assert client.get(url).json()["approved"]
    assert client.post(url + "/export").status_code == 409
