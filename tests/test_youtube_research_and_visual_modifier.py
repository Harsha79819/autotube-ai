"""Tests for YouTube + Google research harvester and anti-reuse visual modifier."""

from pathlib import Path
from PIL import Image


def test_parse_vtt_to_text_dedup_and_clean(tmp_path):
    from tools.youtube_research_harvester import _parse_vtt_to_text

    vtt = tmp_path / "sample.en.vtt"
    vtt.write_text(
        "WEBVTT\nKind: captions\nLanguage: en\n\n"
        "00:00:00.000 --> 00:00:02.000\n"
        "<c>AI</c> chips are evolving fast.\n\n"
        "00:00:02.000 --> 00:00:04.000\n"
        "AI chips are evolving fast.\n\n"
        "00:00:04.000 --> 00:00:06.000\n"
        "New NPUs run local models smoothly.\n",
        encoding="utf-8",
    )
    txt = _parse_vtt_to_text(vtt)
    assert "AI chips are evolving fast." in txt
    assert txt.count("AI chips are evolving fast.") == 1
    assert "New NPUs run local models smoothly." in txt
    assert "WEBVTT" not in txt


def test_modify_visual_for_originality_crops_and_strips_exif(tmp_path):
    from tools.youtube_research_harvester import modify_visual_for_originality

    src = tmp_path / "source.jpg"
    img = Image.new("RGB", (1000, 1000), color=(40, 120, 200))
    exif = Image.Exif()
    exif[0x010F] = "OriginalCameraBrand"
    img.save(src, format="JPEG", exif=exif)

    out = modify_visual_for_originality(src, crop_margin_pct=0.06)
    assert out == src
    with Image.open(out) as mod_img:
        assert mod_img.size == (880, 880)
        assert len(mod_img.getexif()) == 0


def test_non_bb_youtube_research_wiring_present():
    sa_src = Path("/Users/v.v.k/Documents/lazy_line_Auto_tube/agents/script_agent.py").read_text(encoding="utf-8")
    assert "fetch_youtube_topic_research" in sa_src
    assert "not is_bigg_boss_topic(topic)" in sa_src

    ia_src = Path("/Users/v.v.k/Documents/lazy_line_Auto_tube/agents/image_agent.py").read_text(encoding="utf-8")
    assert "modify_visual_for_originality" in ia_src
