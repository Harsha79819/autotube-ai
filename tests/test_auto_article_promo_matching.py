"""Unit tests for zero-URL article grounding and beat-matched promo keyframe selection."""

import json
import threading
import time
from pathlib import Path
from PIL import Image


def _make_sample_jpg(path: Path, color: tuple):
    # Add distinct pattern stripes so perceptual hashes differ cleanly between test images
    img = Image.new("RGB", (640, 360), color)
    px = img.load()
    for x in range(0, 640, 4):
        for y in range(0, 180):
            if color[0] > color[2]:
                px[x, y] = (20, 220, 40)
            elif color[1] > color[0]:
                px[x, 359 - y] = (240, 40, 200)
            else:
                px[639 - x, y] = (255, 230, 30)
    img.save(path, "JPEG", quality=92)


def test_load_article_visual_context_reads_embedded_promos(tmp_path, monkeypatch):
    from agents.image_agent import _load_article_visual_context

    monkeypatch.chdir(tmp_path)
    (tmp_path / "output").mkdir(parents=True, exist_ok=True)
    ctx_payload = {
        "topic": "Bigg Boss 10 Week 13",
        "updated_at": time.time(),
        "promo_urls": ["https://www.youtube.com/watch?v=dQw4w9WgXcQ"],
        "article_images": ["https://example.com/photo1.jpg"],
        "articles": [{"headline": "Debjani wins final captaincy task", "article_text": "Full story"}],
    }
    (tmp_path / "output" / "article_context.json").write_text(json.dumps(ctx_payload), encoding="utf-8")

    loaded = _load_article_visual_context("Bigg Boss 10")
    assert loaded["promo_urls"] == ["https://www.youtube.com/watch?v=dQw4w9WgXcQ"]
    assert loaded["article_images"] == ["https://example.com/photo1.jpg"]
    assert "Debjani wins final captaincy task" in loaded["headline_anchor"]

    # Expired (>2h) context is ignored
    ctx_payload["updated_at"] = time.time() - 8000
    (tmp_path / "output" / "article_context.json").write_text(json.dumps(ctx_payload), encoding="utf-8")
    assert _load_article_visual_context("Bigg Boss 10")["promo_urls"] == []


def test_select_best_promo_frame_picks_highest_siglip_match_and_dedups(tmp_path, monkeypatch):
    from agents.image_agent import _select_best_promo_frame

    f1 = tmp_path / "frame_01.jpg"
    f2 = tmp_path / "frame_02.jpg"
    f3 = tmp_path / "frame_03.jpg"
    _make_sample_jpg(f1, (220, 40, 40))
    _make_sample_jpg(f2, (40, 220, 40))
    _make_sample_jpg(f3, (40, 40, 220))

    scores = {str(f1): 0.42, str(f2): 0.91, str(f3): 0.63}
    calls = []

    def fake_score(img_path, query_text, allow_meme_shortcut=True):
        calls.append((img_path, query_text, allow_meme_shortcut))
        return scores[img_path]

    monkeypatch.setattr("agents.image_agent.score_visual_relevance", fake_score)

    used_paths = set()
    used_hashes = set()
    used_dhashes = []
    used_promos = set()
    lock = threading.Lock()

    chosen1, s1 = _select_best_promo_frame(
        [f1, f2, f3],
        match_query="Debjani captaincy reaction shock",
        is_current_bb=False,
        used_harvested_paths=used_paths,
        used_hashes=used_hashes,
        used_dhashes=used_dhashes,
        hash_lock=lock,
        used_promo_images=used_promos,
        max_promo_allowed=6,
    )
    assert chosen1 == f2
    assert s1 == 0.91
    assert all(c[2] is False for c in calls)

    # Next beat must pick next best unused frame (f3 at 0.63), never repeat f2
    chosen2, s2 = _select_best_promo_frame(
        [f1, f2, f3],
        match_query="Thrigun kitchen argument",
        is_current_bb=False,
        used_harvested_paths=used_paths,
        used_hashes=used_hashes,
        used_dhashes=used_dhashes,
        hash_lock=lock,
        used_promo_images=used_promos,
        max_promo_allowed=6,
    )
    assert chosen2 == f3
    assert s2 == 0.63


def test_roast_engine_extract_topic_facts_keeps_full_article_body(monkeypatch):
    from agents import roast_engine

    captured = {}

    def fake_llm(prompt, **kwargs):
        captured["prompt"] = prompt
        return "- Fact 1 grounded\n- Fact 2 grounded"

    monkeypatch.setattr(roast_engine, "generate_text_cascade", fake_llm)
    long_article = ("A" * 600) + " KEY_DETAIL_AT_CHAR_900 " + ("B" * 400)
    facts = roast_engine.extract_topic_facts(
        "Bigg Boss 10 Week 13",
        source_context={"articles": [{"headline": "Task shock", "article_text": long_article, "snippet": "short"}]},
    )
    assert len(facts) == 2
    assert "KEY_DETAIL_AT_CHAR_900" in captured["prompt"]


def test_promo_harvester_cache_and_lock(monkeypatch, tmp_path):
    from tools import promo_video_harvester as pvh

    assert hasattr(pvh, "_KEYFRAME_HARVEST_LOCK")
    fake_frame = tmp_path / "cached_01.jpg"
    _make_sample_jpg(fake_frame, (120, 120, 120))
    search_calls = []

    def fake_search(query, is_bb=False, max_results=3):
        search_calls.append(query)
        return [{"video_id": "abc12345678", "title": "Promo", "channel": "Star Maa"}]

    monkeypatch.setattr(pvh, "search_youtube_trailers_or_promos", fake_search)
    monkeypatch.setattr(pvh, "extract_keyframes_from_youtube_video", lambda *a, **kw: [fake_frame])
    pvh._KEYFRAME_HARVEST_CACHE.clear()

    res1 = pvh.harvest_trailer_and_promo_keyframes("unique_test_promo_query", max_frames=4, is_bb=True)
    res2 = pvh.harvest_trailer_and_promo_keyframes("unique_test_promo_query", max_frames=4, is_bb=True)
    assert res1 == [fake_frame] and res2 == [fake_frame]
    assert len(search_calls) == 1


def test_promo_search_filters_troll_and_prefers_official_recent_day(monkeypatch):
    import json
    from types import SimpleNamespace
    from tools import promo_video_harvester as pvh

    fake_lines = "\n".join([
        json.dumps({"id": "troll1234567", "title": "BIGG BOSS DAY 75 TROLL ఎర్రి పప్పని చేసాడు", "channel": "Random Trollz"}),
        json.dumps({"id": "day13old1234", "title": "Bigg Boss Season 10 Telugu | Day 13 Promo 1", "channel": "Star Maa and JioHotstar Telugu"}),
        json.dumps({"id": "day85new1234", "title": "Bigg Boss Season 10 Telugu | Day 85 Promo 1", "channel": "Star Maa and JioHotstar Telugu"}),
    ])
    monkeypatch.setattr(pvh.subprocess, "run", lambda *a, **kw: SimpleNamespace(returncode=0, stdout=fake_lines))

    results = pvh.search_youtube_promo_videos("Star Maa Bigg Boss Telugu 10 promo", max_results=4)
    ids = [r["video_id"] for r in results]
    assert "troll1234567" not in ids
    assert ids[0] == "day85new1234"
