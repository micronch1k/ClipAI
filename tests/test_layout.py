"""Layout V2 uses controlled observations and real FFmpeg/HTTP for revision tests."""

import numpy as np
import pytest
from conftest import fixture, ingest
from test_media import wait

from backend import framing
from backend.automatic import Settings, classify, layout
from backend.core import DATA
from backend.panels import grid_decision, panel_evidence

LANDSCAPE = dict(width=1280, height=720)


def grid_samples():
    frame = np.full((432, 768), 96, np.uint8)
    frame[214:218] = 245
    frame[:, 382:386] = 245
    evidence = panel_evidence(frame)
    return [
        dict(
            at=t,
            panels=evidence,
            faces=[[x, y, 0.084, 0.15] for y in (0.25, 0.75) for x in (0.25, 0.75)],
        )
        for t in range(0, 3000, 250)
    ]


def test_auto_respects_screen_native_and_manual_choices():
    frames = grid_samples()
    assert layout(Settings(), "Mixed", frames, LANDSCAPE)[0] == "group"
    for s in frames:
        s["faces"] = s["faces"][2:]
    assert layout(Settings(), "Interview", frames, LANDSCAPE)[0] == "group"
    for text, expected in (("Click the window", "Screen recording"), ("Покажу урок", "Educational")):
        genre, _ = classify([dict(text=text, density=0.8)], frames)
        assert genre == expected
        assert layout(Settings(), genre, frames, LANDSCAPE)[0] == "stage"
    assert layout(Settings(), "Gaming livestream", frames, LANDSCAPE)[0] == "stage"
    assert layout(Settings(), "Interview", frames, dict(width=720, height=1280))[0] == "fit"
    assert layout(Settings(framing="fit"), "Interview", frames, LANDSCAPE)[0] == "fit"
    assert layout(Settings(), "Mixed", [], LANDSCAPE)[0] == "stage"


def test_grid_contains_faces_without_following_jitter():
    samples = grid_samples()
    for i, s in enumerate(samples):
        s["faces"][2][0] += 0.024 * (-1) ** i
        if i % 3:
            s["faces"].pop(1)
    grid = grid_decision(samples)
    assert grid and grid_decision(list(reversed([dict(s, at=2750 - s["at"]) for s in samples]))) == grid
    assert sum(grid["heights"]) * 356 / (640 * 360) >= 0.75
    for sample in samples:
        for x, y, fw, fh in sample["faces"]:
            i = 2 * int(y > 0.5) + int(x > 0.5)
            left, top, width, height = grid["crops"][i]
            assert i % 2 / 2 <= left < x - fw / 2 < x + fw / 2 < left + width <= (i % 2 + 1) / 2
            assert i // 2 / 2 <= top < y - fh / 2 < y + fh / 2 < top + height <= (i // 2 + 1) / 2
            assert width * 768 / (height * 432) == pytest.approx(178 / grid["heights"][i // 2])


def test_close_lower_pair_gets_wide_reaction_space():
    samples = grid_samples()
    for i, s in enumerate(samples):
        s["faces"][2] = [0.25 + 0.046 * (-1) ** i, 0.72, 0.125, 0.22]
    grid = grid_decision(samples)
    assert grid and grid["wide"]
    for left, top, width, height in grid["crops"][2:]:
        assert width > 0.45 and width * 768 / (height * 432) == pytest.approx(360 / 170)
        assert 0.5 < top < 0.61 and top + height > 0.83


def test_unstable_or_ambiguous_grid_is_never_forced():
    assert panel_evidence(np.zeros((432, 768), np.uint8)) is None
    for change in (dict(scene=True), dict(panels=None), dict(at=14000)):
        samples = grid_samples()
        samples[5].update(change)
        assert grid_decision(samples) is None
    samples = grid_samples()
    samples[0]["faces"][0][0] = 0.49
    assert not grid_decision(samples)
    samples = grid_samples()
    for s in samples:
        s["faces"].pop()
    assert not grid_decision(samples)


@pytest.mark.parametrize("resolved", ["grid", "split", "stage"])
def test_group_revision_render_and_export(resolved, client, tmp_path, monkeypatch):
    path = ingest(client, fixture(tmp_path / "sample.mp4", audio=True))

    def observations(source, a, b, rate, panels):
        for sample in grid_samples():
            if sample["at"] >= b - a:
                return
            sample["at"] += a
            if resolved == "split":
                sample.update(panels=None, faces=[[0.25, 0.4, 0.13, 0.23], [0.75, 0.45, 0.14, 0.25]])
            if resolved == "stage":
                sample["faces"] = sample["faces"][2:]
            yield sample

    monkeypatch.setattr(framing, "frames", observations)
    body = dict(
        layout="group",
        start=0,
        end=3200,
        style="Impact",
        preset="Podcast Viral",
        cuts=[[1250, 1750]],
        cues=[dict(start=1900, end=2550, text="После", word=True)],
    )
    rid = client.post(path + "/revisions", json=body).json()["id"]
    url = "/api/v1/revisions/" + rid
    assert client.post(url + "/approve").status_code == 409
    folders = []
    for kind in ["preview", "export"]:
        if kind == "export":
            assert client.post(url + "/approve").is_success
            monkeypatch.setattr(
                framing, "frames", lambda *a, **kw: pytest.fail("should reuse verified geometry")
            )
        job = wait(client, client.post(url + "/" + kind).json()["id"])
        assert job["state"] == "COMPLETED", job
        info = job["result"]
        assert info["layout"] == resolved and info["fallback"] == (resolved == "stage")
        assert (
            info["decoded"]
            and abs(info["duration"] - 2700) < 50
            and abs(info["audio_ms"][0] - 2700) < 50
        )
        folders.append(DATA / job["project"] / job["id"])
    preview, export = folders
    ass = (preview / "text.ass").read_text("utf-8-sig")
    assert ass == (export / "text.ass").read_text("utf-8-sig")
    assert "0:00:01.40" in ass and "ПОСЛЕ" in ass and r"\t(" in ass
    assert (r"\an5\pos" in ass) == (resolved != "stage")
    saved = (export / "video.mp4").read_bytes()
    child = client.post(path + "/revisions?parent=" + rid, json={**body, "layout": "fit"}).json()["id"]
    assert client.post("/api/v1/revisions/" + child + "/export").status_code == 409
    row = client.get(url).json()
    assert row["approved"] and row["plan"]["layout"] == "group"
    assert saved == (export / "video.mp4").read_bytes()
