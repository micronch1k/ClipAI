"""Controlled synchronized observations plus real FFmpeg and local CPU inference."""

import hashlib
from pathlib import Path

import pytest
from conftest import fixture, ingest

from backend import framing, speaker
from backend.analysis import Options
from backend.automatic import plan_for
from backend.core import DATA, project
from backend.media import Cue, Plan, Zoom, render


def observations(n=60, voice=0.9, left=0.014, right=0):
    return [
        dict(
            at=i * 100,
            scene=False,
            voice=voice,
            rms=0.05,
            faces=[[0.22, 0.4, 0.1, 0.21, left], [0.77, 0.4, 0.18, 0.3, right]],
        )
        for i in range(n)
    ]


def test_voice_and_competition():
    assert speaker.attribute(observations(16), 500)["face"][0] == 0.22
    assert speaker.attribute(observations(16, voice=0), 500)["state"] == "quiet"
    assert speaker.attribute(observations(16, left=0), 500)["state"] == "unknown"
    assert speaker.attribute(observations(16, right=0.013), 500)["state"] == "ambiguous"
    rows = observations(16)
    for r in rows:
        if r["at"] < 500:
            r["voice"] = 0
        else:
            r["faces"][0][-1] = 0
    assert speaker.attribute(rows, 500)["state"] == "unknown"


def test_two_speakers_holds_and_detection_loss():
    plan = Plan(start=0, end=6000)
    rows = observations()
    for r in rows[30:]:
        r["faces"][0][-1] = 0
        r["faces"][1][-1] = 0.015
    for r in rows[10:12]:
        r["faces"] = []

    def shots():
        return speaker.direct(speaker.decisions(rows, plan), rows, plan)

    assert [s["x"] for s in shots()] == [0.22, 0.77]
    for r in rows[7:21]:
        r["faces"] = []
    assert [s["x"] for s in shots()] == [0.77]
    rows = observations()
    for r in rows[24:31]:
        r["faces"][1][-1] = 0.022
    assert all(s["x"] == 0.22 for s in shots())


@pytest.mark.parametrize(
    "genre,mode,enabled",
    [
        ("Interview", "auto", True),
        ("Educational", "auto", False),
        ("Screen recording", "auto", False),
        ("Gaming livestream", "auto", False),
        ("Interview", "group", False),
        ("Interview", "track", False),
    ],
)
def test_only_auto_conversations(genre, mode, enabled):
    p = dict(media=dict(width=1280, height=720, audio=["aac"]))
    result = dict(words=[dict(start=100, end=500, text="Hello")], sentences=[], pauses=[])
    plan = plan_for(
        p,
        Options(editing=dict(genre=genre, framing=mode, experimental_speaker=True)),
        result,
        dict(start=0, end=6000, local=True),
        observations(),
        {},
    )
    assert plan.speaker_auto is enabled
    assert not Plan(start=0, end=6000, layout="group").speaker_auto


def test_default_auto_uses_v2_and_saved_opt_in_survives():
    p = dict(media=dict(width=1280, height=720, audio=["aac"]))
    options = Options(editing=dict(genre="Interview"))
    result = dict(words=[dict(start=100, end=500, text="Hello")], sentences=[], pauses=[])
    plan = plan_for(p, options, result, dict(start=0, end=6000, local=True), observations(), {})
    assert plan.layout == "group" and not plan.speaker_auto
    saved = plan.model_dump()
    saved["speaker_auto"] = True
    assert Plan.model_validate(saved).model_dump() == saved


def test_local_inference_cache_and_failure(tmp_path, monkeypatch):
    path = tmp_path / "source"
    path.write_bytes(fixture(tmp_path / "silent.mp4", audio=True, duration=2))
    model = Path(speaker.__file__).parent / "yunet" / "yunet.onnx"
    if not model.is_file():
        pytest.skip("Optional YuNet inference requires setup.ps1 -IncludeYuNet")
    assert (
        hashlib.sha256(model.read_bytes()).hexdigest()
        == "8f2383e4dd3cfbb4553ea8718107fc0423210dc964f9f4280604804ed2552fa4"
    )
    plan = Plan(start=0, end=2000)
    meta = dict(width=640, height=360, duration=2000)

    def resolve(plan):
        return speaker.resolve(path, plan, meta, lambda *args: None)

    result = resolve(plan)
    assert not result["shots"] and len(result["votes"]) == 4
    monkeypatch.setattr(speaker, "observe", lambda *args: pytest.fail("chunk reprocessed"))
    assert resolve(plan.model_copy(update={"end": 1700}))["shots"] == []

    def missing(*args):
        raise OSError()

    monkeypatch.setattr(speaker, "evidence", missing)
    alt = plan.model_copy(update={"track": 1})
    assert resolve(alt)["state"] == "unavailable"
    monkeypatch.setattr(speaker, "evidence", lambda *args: pytest.fail("decision recomputed"))
    assert resolve(alt)["shots"] == []


def test_render_on_retained_clock(client, tmp_path, monkeypatch):
    p = project(ingest(client, fixture(tmp_path / "clip.mp4", audio=True, duration=6)).split("/")[-1])
    plan = Plan(
        start=0,
        end=6000,
        layout="stage",
        speaker_auto=True,
        cuts=[(2000, 3000)],
        cues=[Cue(start=3700, end=4500, text="Later", word=True)],
        events=[Zoom(at=3800, scale=1.06, ramp=300, hold=300, reason="test")],
    )
    rows = observations()
    for r in rows[30:]:
        r["faces"][0][-1] = 0
        r["faces"][1][-1] = 0.016
    monkeypatch.setattr(speaker, "evidence", lambda *args: rows)
    source = DATA / p["id"] / "source"
    decision = speaker.resolve(source, plan, p["media"], lambda *args: None)
    assert [s["start"] for s in decision["shots"]] == [0, 2000]
    assert all(v["source"] < 2000 or v["source"] >= 3000 for v in decision["votes"])
    for w in (360, 720):
        graph, mode, center = framing.compose(plan, w, w * 16 // 9, source, lambda *args: None)
        assert mode == "speaker" and center == 778 and "gte(t,2.0)" in graph
    info = render(p, plan, True, "directed", lambda *args: None)
    assert info["decoded"] and info["zoom_events"] == 1 and not info["fallback"]
    assert "00:00:02,700" in (source.parent / "directed" / "text.srt").read_text(encoding="utf8")
