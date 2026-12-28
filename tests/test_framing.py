import pytest
from conftest import ingest

from backend import framing
from backend.core import project
from backend.media import Plan, render


def boxes(n):
    return [
        dict(at=i * 500, faces=[[0.24 + i * 0.025, 0.5, 0.12, 0.2], [0.8, 0.5, 0.1, 0.2]][:n])
        for i in range(5)
    ]


def test_confidence():
    assert not framing.track(boxes(0), False)
    assert not framing.track(boxes(1), True)
    assert len(framing.track(boxes(2), True)) == 2
    points = framing.track(boxes(1), False)[0]
    assert max(abs(a[1] - b[1]) for a, b in zip(points, points[1:])) < 0.046


@pytest.mark.parametrize(
    "mode,n,actual",
    [("split", 2, "split"), ("track", 1, "track"), ("split", 0, "fit"), ("crop", 0, "crop")],
)
def test_filters(mode, n, actual, client, source, monkeypatch):
    p = project(ingest(client, source).split("/")[-1])
    monkeypatch.setattr(framing, "frames", lambda *_: iter(boxes(n)))
    plan = Plan(
        start=0,
        end=2500,
        layout=mode,
        zoom=1000,
        hook="Проверка",
        accept_hook=True,
        style="Highlight",
        cues=[
            dict(start=100, end=350, text="Первый", word=True),
            dict(start=350, end=600, text="тест", word=True),
        ],
    )
    info = render(p, plan, True, "check", lambda *_: None)
    assert info["layout"] == actual


def test_stability_containment_and_fallback():
    media = dict(width=1280, height=720)
    samples = [dict(at=i * 250, faces=[[0.44 + i * 0.01, 0.36, 0.28, 0.50]]) for i in range(20)]
    samples[8]["faces"] = []
    decision = framing.framing_decision(samples, False, media, 1.07)
    assert 0.55 <= decision["height"] < 1
    curve = decision["curves"][0]
    width = 9 / 16 * 720 / 1280 / decision["height"] / 1.07
    for s in samples:
        if s["faces"]:
            x, _, fw, _ = s["faces"][0]
            assert abs(framing.position(curve, s["at"] / 1000) - x) + fw / 2 < width / 2
    assert all(abs(x - y) <= 0.0801 * (b - a) for (a, x), (b, y) in zip(curve, curve[1:]))
    samples[9]["faces"] = [[0.9, 0.5, 0.16, 0.28]]
    assert not framing.track(samples, False)
    for s in samples:
        s["faces"] = [[0.50 + (s["at"] // 250 % 2) * 0.008, 0.4, 0.16, 0.28]]
    points = framing.track(samples, False)[0]
    assert len(set(x for _, x in points)) == 1
    samples[4]["scene"] = True
    assert not framing.track(samples, False)


def test_screen_and_interview_choices():
    from backend.automatic import Settings, layout

    media = dict(width=1280, height=720)
    assert layout(Settings(), "Interview", boxes(1), media)[0] == "track"
    assert layout(Settings(), "Interview", boxes(2), media)[0] == "split"
    assert layout(Settings(), "Screen recording", boxes(1), media)[0] == "stage"
    assert layout(Settings(), "Talking head", boxes(0), media)[0] == "stage"
    assert layout(Settings(framing="fit"), "Interview", boxes(2), media)[0] == "fit"


def test_separate_feeds_keep_divider_and_headroom():
    media = dict(width=1280, height=720)
    pair = [
        dict(at=i * 250, faces=[[0.26, 0.35, 0.27, 0.49], [0.76, 0.39, 0.26, 0.46]]) for i in range(12)
    ]
    decision = framing.framing_decision(pair, True, media, 1)
    assert decision["curves"] == [[(0, 0.25)], [(0, 0.75)]]
    assert decision["pane_scale"] == pytest.approx(1.265625)
    assert decision["pane_y"][0] == 0
    pair[1]["faces"][0][1] = 0.26
    assert not framing.framing_decision(pair, True, media, 1)["curves"]


def test_emphasis_follows_speech_without_crossing_join():
    from backend.automatic import Settings, zooms

    plan = Plan(start=0, end=11000, cuts=[(2000, 3400)], layout="track")
    samples = [dict(at=i * 500, faces=[[0.5, 0.4, 0.27, 0.48]]) for i in range(22)]
    part = [dict(start=3500, end=8200, id=1, text="Listen!", peak_at=3800)]
    assert not zooms(plan, part, {}, samples, Settings(), 1.12)
    part[0]["peak_at"] = 5900
    (event,) = zooms(plan, part, {}, samples, Settings(), 1.12)
    assert event["at"] == 5900 and plan.output_time(event["at"]) == 4500
    assert event["scale"] == 1.07
    samples[12]["scene"] = True
    assert not zooms(plan, part, {}, samples, Settings(), 1.12)


def test_local_motion_veto_even_when_global_average_is_quiet(monkeypatch):
    import numpy as np

    from backend import analysis

    images = np.zeros((12, 108, 192), dtype=np.uint8)
    monkeypatch.setattr(analysis, "capture", lambda *_: images.tobytes())
    assert analysis.still_interval("source", 1000, 2000)
    images[5:7, 20:32, 40:52] = 180
    assert images.max(axis=0).mean() / 255 < 0.01
    assert not analysis.still_interval("source", 1000, 2000)
    monkeypatch.setattr(analysis, "capture", lambda *_: b"")
    assert not analysis.still_interval("source", 1000, 2000)


def test_missing_detector_keeps_motion_and_renders_full_frame(client, source, monkeypatch):
    from backend import analysis
    from backend.core import DATA

    def missing():
        raise FileNotFoundError("Missing face cascade")

    monkeypatch.setattr(analysis, "detector", missing)
    p = project(ingest(client, source).split("/")[-1])
    samples = list(analysis.frames(DATA / p["id"] / "source", 0, 3000))
    assert all(not sample["faces"] for sample in samples)
    assert any(sample["activity"] for sample in samples)
    plan = Plan(start=0, end=3000, layout="track", preset="Podcast Viral", burn=False)
    info = render(p, plan, True, "missing-detector", lambda *_: None)
    assert info["decoded"] and info["fallback"] and info["layout"] == "stage"


def test_unobserved_retained_span_prevents_face_crop(client, source, monkeypatch):
    from backend.core import DATA

    p = project(ingest(client, source).split("/")[-1])
    plan = Plan(start=0, end=4000, cuts=[(2500, 3000)], layout="track")
    monkeypatch.setattr(framing, "frames", lambda _, a, *_args: iter(boxes(1) if a == 0 else []))
    decision = framing.focus(plan, DATA / p["id"] / "source", lambda *_: None)
    assert not decision["curves"]
