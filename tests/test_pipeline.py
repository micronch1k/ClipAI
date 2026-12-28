import json

import numpy as np
from conftest import fixture, ingest
from test_analysis import pick
from test_media import wait

from backend import analysis, selection


def test_mocked_end_to_end(client, tmp_path, monkeypatch):
    path = ingest(client, fixture(tmp_path / "track.mp4", audio=True))
    for k, v in {
        "GEMINI_API_KEY": "mock",
        "GEMINI_MODEL": "mock",
        "GEMINI_FREE_TIER_CONFIRMED": "true",
        "GEMINI_MAX_REQUESTS_PER_MINUTE": "100",
        # Other SDK fixtures share this temporary ledger. Only this mock needs headroom.
        "GEMINI_MAX_REQUESTS_PER_DAY": "100",
    }.items():
        monkeypatch.setitem(selection.config, k, v)
    words = [
        dict(start=100, end=1450, text="Question?", word=True, confidence=0.82),
        dict(start=1650, end=3350, text="Answer.", word=True, confidence=0.93),
    ]
    monkeypatch.setattr(analysis, "audio", lambda *_: np.ones(64000))
    monkeypatch.setattr(analysis, "load_model", lambda *_: object())
    monkeypatch.setattr(analysis, "recognize", lambda *_: (words, "en"))
    calls = []

    def fake(instruction, body, images, schema):
        calls.append(body)
        return json.dumps({"candidates": [pick()]}), 50

    monkeypatch.setattr(selection, "generate", fake)
    for _ in range(2):
        key = client.post(
            path + "/analyze", json=dict(consent=True, minimum=1, maximum=4, refine=True)
        ).json()["id"]
        j = wait(client, key)
        assert j["state"] == "COMPLETED", j["error"]
        result = client.get(path + "/analysis").json()
        assert result["candidates"][0]["score"] == 81
        assert result["coverage"] == [1, 1]
        draft = result["draft"]
        preview = next(
            x for x in client.get("/api/v1/jobs").json() if x["payload"].get("revision") == draft
        )
        assert wait(client, preview["id"])["state"] == "COMPLETED"
    assert len(calls) == 2
    assert len(client.get(path).json()["revisions"]) == 1
    assert "Answer." in client.get(path + "/original.srt").text
    url = "/api/v1/revisions/" + draft
    assert client.post(url + "/approve").is_success
    key = client.post(url + "/export").json()["id"]
    assert wait(client, key)["state"] == "COMPLETED"
    manifest = client.get("/api/v1/jobs/" + key + "/files/manifest.json").json()
    assert manifest["context"]["candidate"]["prompt"] == "refine_v2"
    assert not manifest["plan"]["accept_hook"]

    response = client.post(url + "/variant", json={"preset": "Clean Minimal"})
    assert response.status_code == 202, response.text
    child = response.json()["id"]
    copy = client.get("/api/v1/revisions/" + child).json()
    assert not copy["approved"] and copy["parent"] == draft
    assert copy["plan"]["candidate"] == manifest["plan"]["candidate"]
    assert copy["plan"]["style"] == "Clean" and not copy["plan"]["events"]
    assert copy["plan"]["cues"] == manifest["plan"]["cues"]
    assert client.post("/api/v1/revisions/" + child + "/export").status_code == 409
    j = next(j for j in client.get("/api/v1/jobs").json() if j["payload"].get("revision") == child)
    assert wait(client, j["id"])["result"]["caption_frames"] > 0
    assert len(calls) == 2


def test_pending_submissions_are_idempotent(client, source):
    from backend.core import db
    from backend.queue import enqueue_once

    pid = ingest(client, source).split("/")[-1]
    with db(True) as connection:
        for kind in ("analysis", "preview", "export"):
            payload = {"revision": "first"}
            key = enqueue_once(connection, pid, kind, payload)
            assert enqueue_once(connection, pid, kind, payload) == key
            connection.execute("UPDATE jobs SET state='CANCELLED' WHERE id=?", (key,))
            retry = enqueue_once(connection, pid, kind, payload)
            assert retry != key
            connection.execute("UPDATE jobs SET state='CANCELLED' WHERE id=?", (retry,))
