import time

import pytest
from conftest import fixture, ingest

from backend.core import DATA, FF, capture
from backend.media import Plan, captions, mapped


def wait(c, key):
    for _ in range(180):
        job = next(j for j in c.get("/api/v1/jobs").json() if j["id"] == key)
        if job["state"] not in ("RUNNING", "QUEUED", "PLANNED"):
            return job
        time.sleep(0.2)
    pytest.fail("Worker timeout")


def test_doctor(client):
    assert client.get("/").status_code == 200
    assert client.get("/api/v1/health").json()["status"] == "ok"
    d = client.get("/api/v1/doctor").json()
    assert d["h264"] and d["libass"] and d["aac"], d


def test_invalid(client, source):
    assert client.post("/api/v1/projects", content=source).status_code == 403
    assert client.post("/api/v1/projects?rights=true", content=b"oops").status_code == 422
    assert client.get("/api/v1/projects", headers={"Host": "attacker"}).status_code == 403
    assert client.post("/api/v1/projects", headers={"Origin": "https://other.test"}).status_code == 403
    p = ingest(client, source)
    for start, end in [(-1, 500), (900, 900), (1000, 5000)]:
        assert client.post(p + "/revisions", json=dict(start=start, end=end)).status_code == 422


@pytest.mark.parametrize(
    "width,audio,layout,size", [(720, False, "crop", "640x360"), (1080, True, "fit", "360x640")]
)
def test_workflow(client, tmp_path, width, audio, layout, size):
    p = ingest(client, fixture(tmp_path / "input.mp4", size, audio))
    assert client.get(p + "/source", headers={"Range": "bytes=0-99"}).status_code == 206
    r = client.post(
        p + "/revisions",
        json=dict(
            start=400,
            end=3600,
            width=width,
            layout=layout,
            cuts=[[1400, 2000]],
            cues=[dict(start=500, end=2800, text="Привет • ClipAI")],
        ),
    )
    url = "/api/v1/revisions/" + r.json()["id"]
    assert client.post(url + "/export").status_code == 409
    for kind in ["preview", "export"]:
        if kind == "export":
            assert client.post(url + "/approve").is_success
        key = client.post(url + "/" + kind).json()["id"]
        j = wait(client, key)
        assert j["state"] == "COMPLETED", j["error"]
        info = j["result"]
        assert info["width"] == (width if kind == "export" else 360)
        assert abs(info["duration"] - 2600) <= 45
        assert bool(info["audio"]) == audio
        asset = "/api/v1/jobs/" + key + "/files/"
        assert client.get(asset + "video.mp4", headers={"Range": "bytes=0-15"}).status_code == 206
        assert "Привет" in client.get(asset + "text.srt").text
        capture(
            [
                FF,
                "-v",
                "error",
                "-xerror",
                "-i",
                str(DATA / j["project"] / key / "video.mp4"),
                "-f",
                "null",
                "-",
            ]
        )


def test_mapping(tmp_path):
    p = Plan(
        start=100,
        end=4000,
        cuts=[[900, 2000]],
        hook="HIDDEN",
        cues=[dict(start=100, end=3000, text="{tag}")],
    )
    assert [(c.start, c.end) for c in mapped(p)] == [(0, 800), (800, 1800)]
    captions(p, tmp_path)
    text = (tmp_path / "text.ass").read_text(encoding="utf-8-sig")
    assert "HIDDEN" not in text and "{tag}" not in text
