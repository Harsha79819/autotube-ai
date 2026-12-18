"""Unit tests for dual-channel routing, Viral Today/Tech feeds, Wikipedia fact-pack, and Long-Form visual guards."""

from pathlib import Path
from types import SimpleNamespace


def test_resolve_target_channel_strict_tech_vs_viral():
    from agents.youtube_agent import resolve_target_channel

    # Channel 1: Strictly Tech / AI / Cyber / Phones
    assert resolve_target_channel(content_type="Tech News", topic="New AI Agents 2026") == "Channel 1 (Primary)"
    assert resolve_target_channel(topic="Digital Arrest Cyber Scam Alert India") == "Channel 1 (Primary)"
    assert resolve_target_channel(topic="iPhone 17 Pro vs Samsung Galaxy S26 Camera") == "Channel 1 (Primary)"

    # Channel 2: Bigg Boss (preserved) + Viral Today + History + Facts + Cinema + fallback
    assert resolve_target_channel(content_type="Bigg Boss Telugu", topic="Bigg Boss 10 Sudheer") == "Channel 2 (Secondary)"
    assert resolve_target_channel(content_type="Viral Today", topic="Trending Telugu Buzz") == "Channel 2 (Secondary)"
    assert resolve_target_channel(content_type="History", topic="Ellora Kailasa Temple Mystery") == "Channel 2 (Secondary)"
    assert resolve_target_channel(content_type="Interesting Facts", topic="Deep Ocean Mystery") == "Channel 2 (Secondary)"
    assert resolve_target_channel(content_type="Cinema & Entertainment", topic="Pushpa 3 Update") == "Channel 2 (Secondary)"
    assert resolve_target_channel(topic="Random viral video today") == "Channel 2 (Secondary)"


def test_topic_suggester_viral_today_and_tech_feeds():
    from agents.topic_suggester import CATEGORY_FEEDS, _normalize_category_key

    assert "Viral Today" in CATEGORY_FEEDS
    assert "Tech News" in CATEGORY_FEEDS
    assert "Bigg Boss Telugu" in CATEGORY_FEEDS
    assert _normalize_category_key("Viral Today") == "Viral Today"
    assert _normalize_category_key("Cyber Security") == "Tech News"
    assert _normalize_category_key("Bigg Boss Telugu") == "Bigg Boss Telugu"


def test_fetch_wikipedia_fact_pack_parses_summary(monkeypatch):
    from agents import news_verifier

    def fake_get(url, timeout=6, headers=None):
        if "action=query" in url:
            return SimpleNamespace(
                status_code=200,
                json=lambda: {"query": {"search": [{"title": "Kailasa temple, Ellora"}]}},
            )
        return SimpleNamespace(
            status_code=200,
            json=lambda: {
                "title": "Kailasa temple, Ellora",
                "extract": "The Kailasa temple is the largest of the rock-cut Hindu temples at the Ellora Caves in Maharashtra, India. Carved top-down from a single basalt rock.",
                "originalimage": {"source": "https://upload.wikimedia.org/example.jpg"},
                "content_urls": {"desktop": {"page": "https://en.wikipedia.org/wiki/Kailasa_temple,_Ellora"}},
            },
        )

    monkeypatch.setattr(news_verifier.requests, "get", fake_get)
    pack = news_verifier.fetch_wikipedia_fact_pack("Ellora Kailasa Temple Mystery")
    assert pack is not None
    assert pack["headline"] == "Kailasa temple, Ellora"
    assert "single basalt rock" in pack["article_text"]
    assert pack["media"]["images"][0]["url"] == "https://upload.wikimedia.org/example.jpg"


def test_image_agent_longform_skips_pollinations_and_scopes_vision_query():
    src = Path("/Users/v.v.k/Documents/lazy_line_Auto_tube/agents/image_agent.py").read_text(encoding="utf-8")
    assert "elif not is_longform_run:" in src
    assert 'vision_target = f"{entity_name or s_primary_ent} in Telugu Bigg Boss 10" if is_bb_scene else' in src


def test_thumbnail_auto_adjusts_all_aspect_ratios(tmp_path):
    from PIL import Image
    from agents.thumbnail_agent import create_thumbnail

    assets_dir = tmp_path / "assets"
    assets_dir.mkdir()
    Image.new("RGB", (1280, 720), (40, 80, 120)).save(assets_dir / "1.jpg")

    for ratio, poster_name, poster_size in [
        ("16:9", None, None),
        ("9:16", "thumbnail_916_poster.png", (1080, 1920)),
        ("1:1", "thumbnail_1_1_poster.png", (1080, 1080)),
    ]:
        out_dir = tmp_path / f"out_{ratio.replace(':', '_')}"
        thumb = create_thumbnail("Test Topic 10", aspect_ratio=ratio, assets_dir=assets_dir, output_dir=out_dir, use_playwright=False)
        assert Path(thumb).exists()
        with Image.open(thumb) as im:
            assert im.size == (1280, 720), f"Expected 1280x720 YouTube API thumb for {ratio}, got {im.size}"
        if poster_name:
            poster = out_dir / poster_name
            assert poster.exists(), f"Missing poster {poster_name}"
            with Image.open(poster) as pim:
                assert pim.size == poster_size

