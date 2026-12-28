import numpy as np
import pytest
from conftest import fixture, ingest
from test_analysis import pick
from test_media import wait

from backend import analysis, selection
from backend.analysis import Options
from backend.automatic import Settings, classify, layout, plan_for, webcam
from backend.core import DATA, FF, capture, project
from backend.media import Plan, mapped, render
from backend.queue import Wait


def camera_samples():
    return [
        dict(at=i * 500, faces=[[0.13, 0.16, 0.09, 0.16]], activity=0.1, scene=False) for i in range(10)
    ]


def test_classification_and_conservative_layout():
    samples = camera_samples()
    media = dict(width=1280, height=720)
    assert classify([{"text": "gaming"}], samples)[0] == "Gaming livestream"
    assert layout(Settings(), "Gaming livestream", samples, media) == ("stage", None)
    gaming = Settings(preset="Gaming and Streamer")
    assert layout(gaming, "Reaction", samples, media) == ("stage", None)
    cam = webcam(samples)
    assert cam and layout(Settings(camera=cam), "Gaming livestream", samples, media) == ("stream", cam)
    assert layout(Settings(), "Reaction", samples, media) == ("stream", cam)
    for x in samples[5:]:
        x["faces"][0][0] = 0.9
    assert not webcam(samples)
    assert layout(Settings(), "Gaming livestream", samples, media) == ("stage", None)
    assert layout(Settings(preset="Clean Minimal"), "Mixed", samples, media) == ("fit", None)
    with pytest.raises(ValueError):
        Settings(framing="stream", camera=dict(x=0.9, y=0, w=0.3, h=0.3))


def test_edit_clock_and_campaign():
    item = dict(start=0, end=9000, categories=[], evidence=[1], local=True, title="Selected range")
    words = [
        dict(start=100, end=1000, text="First.", word=True),
        dict(start=4000, end=6500, text="Next?", word=True),
    ]
    result = dict(words=words, pauses=[[1200, 3800]], sentences=analysis.sentences(words, [], []))

    def plan(rules):
        return plan_for(
            dict(media=dict(audio=["aac"], width=1280, height=720)),
            Options(minimum=1),
            result,
            item,
            [],
            rules,
        )

    p = plan({})
    assert p.cuts == [(1340, 3660)] and p.output_time(2000) is None
    assert list(mapped(p))[1].start == 1680
    assert len(p.events) == 1 and p.output_time(p.events[0].at) == 2100
    assert not p.accept_hook and "Selected range" not in p.suggestions
    safe = plan({"no_zoom": True, "no_cuts": True})
    assert not safe.events and not safe.cuts
    item["categories"] = ["humor"]
    assert not plan({}).cuts


@pytest.mark.parametrize("mode", ["stream", "stage", "crop", "track"])
def test_render_edl(client, tmp_path, mode):
    p = project(ingest(client, fixture(tmp_path / "audio.mp4", duration=5, audio=True)).split("/")[-1])
    plan = Plan(
        start=0,
        end=4750,
        cuts=[(400, 701), (1100, 1611)],
        preset="Gaming and Streamer",
        layout=mode,
        level=True,
        style="Gaming",
        warmth=0.025,
        fade_ms=150,
        box=True,
        camera=webcam(camera_samples()),
        events=[dict(at=2550, scale=1.08, hold=500, ramp=400, reason="Test")],
        cues=[dict(start=2200, end=3400, text="Проверка", word=True)],
        hook="Test",
        accept_hook=True,
    )
    info = render(p, plan, True, "edl", lambda *_: None)
    assert info["decoded"] and info["zoom_events"] == 1 and abs(info["caption_frames"] - 36) <= 1
    assert abs(info["audio_ms"][0] - plan.length()) < 25
    assert info["layout"] == ("stage" if mode == "track" else mode)
    assert info["fallback"] == (mode == "track")
    path = DATA / p["id"] / "edl"
    assert "00:00:01,388" in (path / "text.srt").read_text("utf-8-sig")
    assert "Проверка" in (path / "text.ass").read_text("utf-8-sig")


def test_offline_safety_and_preview_integrity(client, source):
    path = ingest(client, source)
    for options in [
        dict(local_range=[0, 3000], consent=True),
        dict(local_range=[1000, 500]),
        dict(local_range=[0, 10000]),
    ]:
        assert client.post(path + "/analyze", json=options).status_code == 422
    plan = dict(start=0, end=3000, preset="Clean Minimal", cues=[dict(start=400, end=2000, text="Test")])
    rid = client.post(path + "/revisions", json=plan).json()["id"]
    route = "/api/v1/revisions/" + rid
    assert client.post(route + "/approve").status_code == 409
    preview = wait(client, client.post(route + "/preview").json()["id"])
    assert preview["state"] == "COMPLETED"
    assert client.post(route + "/approve").is_success
    (DATA / preview["project"] / preview["id"] / "video.mp4").write_bytes(b"broken")
    assert client.post(route + "/export").status_code == 409


def test_partial_discovery(client, tmp_path, monkeypatch):
    path = ingest(client, fixture(tmp_path / "a.mp4", duration=8, audio=True))
    words = [
        dict(start=i * 1000, end=(i + 1) * 1000, text=f"word{i}.", word=True, confidence=0.9)
        for i in range(8)
    ]
    monkeypatch.setattr(analysis, "audio", lambda *_: np.ones(128000))
    monkeypatch.setattr(analysis, "load_model", lambda *_: object())
    monkeypatch.setattr(analysis, "recognize", lambda *_: (words, "en"))
    monkeypatch.setattr(selection, "windows", lambda s, b: [s[:4], s[3:]])
    monkeypatch.setitem(selection.config, "GEMINI_MODEL", "fixture")

    def request(p, stage, payload, *args):
        if payload["sentences"][0]["id"]:
            raise Wait("WAITING_FOR_QUOTA", "Quota")
        return [pick(), {**pick(), "first": 2, "last": 3, "anchor": 2, "evidence": [3]}]

    monkeypatch.setattr(selection, "request", request)
    key = client.post(path + "/analyze", json=dict(minimum=1, consent=True)).json()["id"]
    assert wait(client, key)["state"] == "WAITING_FOR_QUOTA"
    result = client.get(path + "/analysis").json()
    assert result["coverage"] == [1, 2] and len(result["candidates"]) == 2
    for item in result["candidates"]:
        j = next(
            x for x in client.get("/api/v1/jobs").json() if x["payload"].get("revision") == item["draft"]
        )
        job = wait(client, j["id"])
        assert job["state"] == "COMPLETED", job["error"]
        assert job["result"]["caption_frames"] > 0


def test_black_warning(client, tmp_path):
    path = tmp_path / "dark.mp4"
    capture(
        [
            FF,
            "-v",
            "error",
            "-f",
            "lavfi",
            "-i",
            "color=black:s=640x360:r=30:d=1",
            "-c:v",
            "libx264",
            str(path),
        ]
    )
    p = project(ingest(client, path.read_bytes()).split("/")[-1])
    result = render(p, Plan(start=0, end=1000), True, "dark", lambda *_: None)
    assert "black" in result["warnings"][0]


def test_offline_structural_selection():
    from backend.local import find_local

    text = [
        "Reliable cameras require stable exposure.",
        "Why is stable exposure important?",
        "Changing exposure disrupts cameras.",
        "Instead, stable exposure keeps cameras readable.",
    ]
    sentences = [
        dict(id=i, start=i * 5000, end=(i + 1) * 5000, density=0.85, text=t) for i, t in enumerate(text)
    ]
    found = find_local("fixture", sentences, 15, 40)
    assert len(found) == 1 and found[0]["local"] and "score" not in found[0]
    # Prefer the self-contained question over a weaker introductory sentence.
    assert found[0]["start"] == 5000 and found[0]["end"] == 20000
    assert not find_local("fixture", sentences, 25, 40)
    assert not find_local("fixture", [dict(s, text="One short sentence.") for s in sentences], 15, 40)


def test_phrase_fallback():
    from types import SimpleNamespace

    seg = SimpleNamespace(start=0.25, end=1.55, text="Real phrase", words=None)
    model = SimpleNamespace(transcribe=lambda *args, **kw: ([seg], SimpleNamespace(language="en")))
    result, _ = analysis.recognize(model, [], "en", 2000, 5000, lambda *_: None, 5000)
    assert result == [dict(start=2250, end=3550, text="Real phrase", word=False, confidence=None)]


def test_backlog(client, source):
    from backend.core import db
    from backend.review import schedule

    pid = ingest(client, source).split("/")[-1]
    p = project(pid)
    with db(True) as c:
        ids = [schedule(c, p, Plan(start=0, end=700 + i * 100), {}) for i in range(6)]
        assert (
            c.execute(
                "SELECT count(*) FROM jobs WHERE project=? AND state='PLANNED'", (pid,)
            ).fetchone()[0]
            == 6
        )
    queued = [j for j in client.get("/api/v1/jobs").json() if j["payload"].get("revision") in ids]
    assert len(queued) == 6
    assert all(wait(client, j["id"])["state"] == "COMPLETED" for j in queued)
