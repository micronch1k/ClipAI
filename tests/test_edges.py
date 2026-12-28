import time

import pytest
from conftest import fixture, ingest
from test_media import wait

from backend.core import DATA, FF, capture, project
from backend.media import Plan, probe, render


@pytest.mark.parametrize("mode", ["rotation", "odd", "vfr"])
def test_timing(client, tmp_path, mode):
    out = tmp_path / "variant.mp4"
    if mode == "rotation":
        fixture(tmp_path / "input.mp4")
        capture(
            [
                FF,
                "-v",
                "error",
                "-display_rotation",
                "90",
                "-i",
                str(tmp_path / "input.mp4"),
                "-c",
                "copy",
                str(out),
            ]
        )
        assert probe(out)["width"] == 360
    elif mode == "odd":
        capture(
            [
                FF,
                "-v",
                "error",
                "-f",
                "lavfi",
                "-i",
                "testsrc=size=381x235:rate=24:duration=3",
                "-pix_fmt",
                "yuv444p",
                "-c:v",
                "libx264",
                str(out),
            ]
        )
    else:
        capture(
            [
                FF,
                "-v",
                "error",
                "-f",
                "lavfi",
                "-i",
                "testsrc2=size=640x360:rate=30:duration=3",
                "-vf",
                r"select='if(lt(t,1),1,not(mod(n,3)))'",
                "-fps_mode",
                "vfr",
                "-c:v",
                "libx264",
                str(out),
            ]
        )
    p = project(ingest(client, out.read_bytes()).split("/")[-1])
    info = render(p, Plan(start=333, end=2433), True, "sample", lambda *_: None)
    assert abs(info["duration"] - 2100) < 70 and info["fps"] == "30/1"


def test_cancel_resume(client, source):
    path = ingest(client, source)
    rid = client.post(path + "/revisions", json=dict(start=0, end=4000, width=1080)).json()["id"]
    endpoint = "/api/v1/revisions/" + rid
    client.post(endpoint + "/approve")
    key = client.post(endpoint + "/export").json()["id"]
    for _ in range(100):
        j = next(x for x in client.get("/api/v1/jobs").json() if x["id"] == key)
        if j["stage"] == "Encoding":
            break
        time.sleep(0.05)
    assert j["stage"] == "Encoding"
    assert client.post("/api/v1/jobs/" + key + "/cancel").is_success
    for _ in range(50):
        j = next(x for x in client.get("/api/v1/jobs").json() if x["id"] == key)
        if j["state"] == "CANCELLED":
            break
        time.sleep(0.1)
    assert j["state"] == "CANCELLED"
    assert not (DATA / j["project"] / key / "video.mp4").exists()
    assert client.post("/api/v1/jobs/" + key + "/resume").is_success
    assert wait(client, key)["state"] == "COMPLETED"


def test_pixels(client, tmp_path):
    path = tmp_path / "blank.mp4"
    capture(
        [
            FF,
            "-v",
            "error",
            "-f",
            "lavfi",
            "-i",
            "color=black:s=360x640:r=30:d=4",
            "-c:v",
            "libx264",
            str(path),
        ]
    )
    p = project(ingest(client, path.read_bytes()).split("/")[-1])
    plan = Plan(
        start=0,
        end=4000,
        cuts=[[1000, 2000]],
        hook="Not approved",
        cues=[dict(start=2500, end=3000, text="Субтитры")],
    )
    render(p, plan, True, "pixels", lambda *_: None)

    def frame(t):
        return capture(
            [
                FF,
                "-v",
                "error",
                "-ss",
                str(t),
                "-i",
                str(DATA / p["id"] / "pixels/video.mp4"),
                "-frames:v",
                "1",
                "-pix_fmt",
                "gray",
                "-f",
                "rawvideo",
                "-",
            ]
        )

    assert max(frame(0.5)) < 20
    assert max(frame(1.7)) > 180
    assert max(frame(2.4)) < 20


def test_cleanup(client, tmp_path):
    original = tmp_path / "original.mp4"
    source = fixture(original)
    path = ingest(client, source)
    pid = path.split("/")[-1]
    assert client.delete(path + "?confirm=wrong", headers={"Content-Length": "0"}).status_code == 409
    assert client.delete(
        path + "?confirm=delete-managed-" + pid, headers={"Content-Length": "0"}
    ).is_success
    assert original.read_bytes() == source and not (DATA / pid).exists()
