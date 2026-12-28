import pytest
from conftest import ingest
from fastapi import HTTPException
from test_media import wait

from backend.core import db, init
from backend.queue import capacity, enqueue


def test_business(client, source):
    p = ingest(client, source)
    cid = client.post("/api/v1/campaigns", json=dict(name="QA", minimum=1, maximum=2)).json()["id"]
    client.post(p + "/campaign?key=" + cid)
    assert client.post(p + "/check", json=dict(start=0, end=3000)).json()["blocked"]
    ids = []
    for n in (0, 2000):
        rid = client.post(p + "/revisions", json=dict(start=n, end=n + 1500)).json()["id"]
        url = "/api/v1/revisions/" + rid
        assert client.post(url + "/approve").status_code == 409
        assert wait(client, client.post(url + "/preview").json()["id"])["state"] == "COMPLETED"
        assert client.post(url + "/approve").is_success
        ids.append(rid)
    response = client.post(p + "/batch", json=ids)
    assert response.status_code == 202, response.text
    for i, key in enumerate(response.json()):
        assert wait(client, key)["state"] == "COMPLETED"
        manifest = client.get(f"/api/v1/jobs/{key}/files/manifest.json").json()
        assert manifest["revision"] == ids[i] and manifest["context"]["campaign"]["name"] == "QA"
        record = dict(platform="Shorts", window_hours=24, published="2026-09-10", views=0 if i else None)
        assert client.post(f"/api/v1/exports/{key}/outcomes", json=record).is_success
    stats = client.get("/api/v1/analytics").json()
    assert stats["cohorts"][0]["n"] == 1 and stats["cohorts"][0]["views"] == 0
    assert stats["rows"][1]["views"] is None


def test_capacity(client, source):
    pid = ingest(client, source).split("/")[-1]
    with db(True) as c:
        for _ in range(5):
            enqueue(c, pid, "analysis", {})
        with pytest.raises(HTTPException):
            capacity(c)
        c.execute("UPDATE jobs SET state='CANCELLED' WHERE project=?", (pid,))


def test_recovery():
    init()
    with db(True) as c:
        key = enqueue(c, None, "analysis", {})
        c.execute("UPDATE jobs SET state='RUNNING' WHERE id=?", (key,))
    init()
    with db(True) as c:
        assert c.execute("SELECT state FROM jobs WHERE id=?", (key,)).fetchone()[0] == "QUEUED"
        c.execute("UPDATE jobs SET state='CANCELLED' WHERE id=?", (key,))
