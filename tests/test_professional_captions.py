import subprocess

import pytest

from backend.automatic import Settings
from backend.media import CAPTION_DEFAULTS, FF, Plan, captions, groups, mapped, stamp


@pytest.mark.parametrize("style", CAPTION_DEFAULTS)
def test_timed_styles_after_cuts(tmp_path, style):
    cues = [
        dict(start=i * 1003 + 55, end=i * 1003 + 404, text="Слово" if i % 2 else "Word", word=True)
        for i in range(31)
    ]
    cuts = [(i * 1003 + 531, i * 1003 + 812) for i in range(30)]
    plan = Plan(start=0, end=31000, cues=cues, style=style, cuts=cuts)
    assert plan.size == Settings(style=style).resolved()["size"]
    captions(plan, tmp_path)
    ass = (tmp_path / "text.ass").read_text("utf-8-sig")
    active = [row for row in ass.splitlines() if r"\t(" in row]
    assert len(active) == len(cues)
    for i, (row, cue) in enumerate(zip(active, cues)):
        assert row.split(",")[1:3] == [stamp(cue[k] - 281 * i, True) for k in ("start", "end")]
    assert "Слово" in (tmp_path / "text.srt").read_text("utf-8-sig")
    assert ("СЛОВО" if style == "Impact" else "Слово") in ass
    assert "ScaledBorderAndShadow: yes" in ass
    assert Plan.model_validate(plan.model_dump()) == plan


@pytest.mark.parametrize("width", [720, 1080])
@pytest.mark.parametrize("style", CAPTION_DEFAULTS)
def test_portrait_bounds(tmp_path, style, width):
    plan = Plan(
        start=0,
        end=1000,
        width=width,
        style=style,
        size=78,
        margin=100,
        outline=8,
        cues=[dict(start=0, end=1000, text="Широкий WORLD", word=False)],
    )
    captions(plan, tmp_path)
    ass = (tmp_path / "text.ass").read_text("utf-8-sig")
    assert r"\t(" not in ass and r"\N" in ass
    height = width * 16 // 9
    frame = subprocess.check_output(
        [
            str(FF),
            "-v",
            "error",
            "-f",
            "lavfi",
            "-i",
            f"color=black:s={width}x{height}",
            "-vf",
            "ass=text.ass",
            "-frames:v",
            "1",
            "-pix_fmt",
            "gray",
            "-f",
            "rawvideo",
            "-",
        ],
        cwd=tmp_path,
    )
    pixels = [i for i, value in enumerate(frame) if value > 80]
    assert pixels and min(pixels) // width > height // 2
    assert max(pixels) // width < height * 0.85
    assert all(width * 0.08 < i % width < width * 0.92 for i in pixels)


def test_phrase_boundaries_and_corrections(tmp_path):
    words = "One two three four five. И ещё.".split()
    plan = Plan(
        start=0,
        end=4000,
        style="Creator",
        words_per_cue=2,
        cues=[
            dict(start=i * 300, end=i * 300 + 280, text=text, word=True) for i, text in enumerate(words)
        ],
    )
    parts = list(groups(mapped(plan), 4, plan))
    assert [len(p) for p in parts] in ([2, 3, 2], [3, 2, 2])
    manual = Plan(
        start=0,
        end=3000,
        style="Impact",
        color="#123456",
        size=49,
        cues=[dict(start=0, end=2100, text="Моя {правка}")],
    )
    captions(manual, tmp_path)
    assert "Моя {правка}" in (tmp_path / "text.srt").read_text("utf-8-sig")
    assert "｛ПРАВКА｝" in (tmp_path / "text.ass").read_text("utf-8-sig")
    with pytest.raises(ValueError, match="safe area"):
        captions(
            Plan(start=0, end=1000, style="Creator", cues=[dict(start=0, end=900, text="W" * 100)]),
            tmp_path,
        )
