"""Unit tests for BB10 Telugu contestant spelling guards, CTA/padding ordering, and safe dashboard upload defaults."""

from pathlib import Path


def test_normalize_bb10_telugu_names_fixes_debjani_and_housemates():
    from data.bb10_contestants import normalize_bb10_telugu_names

    raw = (
        "బిగ్ బాస్ 10: దెబ్బజాని విన్! ట్రైగన్ మరియు సుదీర్ మధ్య వార్. "
        "వాంశీ, వర్షిని, ఆమన్ మసూద్, పొట్టి నరేష్, నాగార్జున్."
    )
    cleaned = normalize_bb10_telugu_names(raw)
    assert "దెబ్జాని" in cleaned
    assert "దెబ్బజాని" not in cleaned
    assert "త్రిగుణ్" in cleaned
    assert "ట్రైగన్" not in cleaned
    assert "సుధీర్" in cleaned
    assert "వంశీ" in cleaned
    assert "వాంశీ" not in cleaned
    assert "వర్షిణి" in cleaned
    assert "అమన్ మసూద్" in cleaned
    assert "పొట్టి నరేష్" not in cleaned
    assert "నరేష్" in cleaned
    assert "నాగార్జున" in cleaned


def test_auto_calibrate_pads_before_cta_without_raw_title_dump(tmp_path, monkeypatch):
    from agents.script_agent import auto_calibrate_script_to_profile
    from config.format_profiles import get_format_profile

    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr("providers.llm.generate_text_cascade", lambda *a, **kw: "")
    profile = get_format_profile("30-50s", "9:16", "short")
    raw_topic = "బిగ్ బాస్ 10: దెబ్బకి కెప్టెన్ అయిన దెబ్బజాని, త్రిగుణ్-అమన్ బ్యాచ్‌కు పండగేనా?"
    short_script = (
        "బిగ్ బాస్ హౌస్‌లో ఈ వారం దెబ్బజాని కెప్టెన్ అవ్వడంతో సమీకరణాలు మారిపోయాయి. "
        "ఎవరి వైపు న్యాయం ఉందో కింద కామెంట్ చేయండి! "
        "లైక్, షేర్, సబ్‌స్క్రైబ్ చేసుకోండి!"
    )

    calibrated = auto_calibrate_script_to_profile(
        short_script,
        profile,
        topic=raw_topic,
        content_type="Bigg Boss Telugu",
    )

    # Spelling healed
    assert "దెబ్జాని" in calibrated
    assert "దెబ్బజాని" not in calibrated
    # Raw noisy topic question never dumped verbatim in closing narration
    assert "చుట్టూ జరుగుతున్న పరిణామాలు రాబోయే రోజుల్లో మరిన్ని ఆసక్తికర మలుపులు తిరగనున్నాయి" not in calibrated
    assert "దెబ్బకి కెప్టెన్ అయిన" not in calibrated
    # CTA must remain at the very end, not followed by filler padding
    assert calibrated.rstrip().endswith("లైక్, షేర్, సబ్‌స్క్రైబ్ చేసుకోండి!")
    # Persisted output files must also stay spelled cleanly
    assert "దెబ్బజాని" not in (tmp_path / "output" / "script.txt").read_text(encoding="utf-8")
    assert "దెబ్బజాని" not in (tmp_path / "output" / "tts_script.txt").read_text(encoding="utf-8")


def test_metadata_post_process_heals_debbajani():
    from agents.metadata_agent import _post_process_metadata

    title, desc, tags = _post_process_metadata(
        "బిగ్ బాస్ 10: దెబ్బజాని షాకింగ్ నిర్ణయం #Shorts",
        "దెబ్బజాని కెప్టెన్సీపై త్రిగుణ్ రియాక్షన్.",
        ["Shorts", "Bigg Boss 10", "దెబ్బజాని"],
        topic="Bigg Boss Telugu 10",
        script="దెబ్బజాని కెప్టెన్.",
    )
    assert "దెబ్జాని" in title
    assert "దెబ్బజాని" not in title
    assert "దెబ్జాని" in desc
    assert "దెబ్బజాని" not in desc
    assert all("దెబ్బజాని" not in t for t in tags)


def test_dashboard_defaults_to_local_save_until_user_approval():
    src = Path("/Users/v.v.k/Documents/lazy_line_Auto_tube/dashboard.py").read_text(encoding="utf-8")
    assert 'os.getenv("ENABLE_AUTO_UPLOAD", "0").lower() in ("1", "true") else yt_mode_options[3]' in src
    assert 'st.session_state.get("declared_yt_mode", "Do Not Upload (Save Locally)")' in src


def test_verify_script_facts_rejects_stale_cutoff_bb10_false_positive(monkeypatch):
    import json
    from types import SimpleNamespace
    from agents import review_agent

    stale_resp = json.dumps({
        "passed": False,
        "score": 50,
        "issues": [
            "The script refers to 'Bigg Boss 10' as the current season. As of current public knowledge, Bigg Boss Telugu has not reached Season 10."
        ],
        "feedback": "Conflict with franchise progression.",
    })
    fake_client = SimpleNamespace(
        models=SimpleNamespace(generate_content=lambda **kw: SimpleNamespace(text=stale_resp))
    )
    monkeypatch.setattr(review_agent, "get_client", lambda: fake_client)

    res = review_agent.verify_script_facts(
        "బిగ్ బాస్ 10 హౌస్‌లో దెబ్జాని కెప్టెన్ అయ్యింది.",
        topic="Bigg Boss 10 Week 13",
    )
    assert res["passed"] is True
    assert res["issues"] == []
    assert res["score"] >= 85


def test_normalize_bb10_telugu_names_fixes_sudheer_reddy_spelling():
    from data.bb10_contestants import normalize_bb10_telugu_names

    assert "సుధీర్ రెడ్డికి" in normalize_bb10_telugu_names("బిగ్ బాస్ 10: సుధీర్ రేడీకి షాక్!")
    assert "సుధీర్ రెడ్డి" in normalize_bb10_telugu_names("సుదీర్ రేడీ గేమ్ ప్లాన్")


def test_is_too_dark_image_blocks_dark_allows_bright(tmp_path):
    from PIL import Image
    from agents.image_agent import _is_too_dark_image

    dark_path = tmp_path / "dark.jpg"
    Image.new("RGB", (400, 400), (15, 15, 15)).save(dark_path)
    bright_path = tmp_path / "bright.jpg"
    Image.new("RGB", (400, 400), (180, 180, 180)).save(bright_path)

    assert _is_too_dark_image(dark_path, min_mean_luma=40.0) is True
    assert _is_too_dark_image(bright_path, min_mean_luma=40.0) is False


def test_ocr_guard_rejects_disney_hotstar_for_bb10(tmp_path, monkeypatch):
    from tools import ocr_guard

    img = tmp_path / "1.jpg"
    img.write_bytes(b"fake")
    monkeypatch.setattr(ocr_guard, "scan_images_ocr", lambda paths: {str(img): "Disney+ Hotstar Bigg Boss"})
    is_clean, _, reason = ocr_guard.check_asset_prior_seasons(img, is_bb=True)
    assert is_clean is False
    assert "Disney+ Hotstar" in reason

    monkeypatch.setattr(ocr_guard, "scan_images_ocr", lambda paths: {str(img): "hotstar"})
    is_clean2, _, reason2 = ocr_guard.check_asset_prior_seasons(img, is_bb=True)
    assert is_clean2 is False
    assert "Disney+ Hotstar" in reason2

    monkeypatch.setattr(ocr_guard, "scan_images_ocr", lambda paths: {str(img): "JioHotstar"})
    is_clean3, _, _ = ocr_guard.check_asset_prior_seasons(img, is_bb=True)
    assert is_clean3 is True


def test_video_sync_and_exact_trim_guards_present():
    kb_src = Path("/Users/v.v.k/Documents/lazy_line_Auto_tube/ken_burns.py").read_text(encoding="utf-8")
    batch_trim_block = kb_src.split("# Trim non-final batch accurately")[1].split("batch_outputs.append")[0]
    assert '"-c", "copy"' not in batch_trim_block
    assert "get_best_h264_encoder_args" in batch_trim_block

    va_src = Path("/Users/v.v.k/Documents/lazy_line_Auto_tube/agents/video_agent.py").read_text(encoding="utf-8")
    assert "tpad=stop_mode=clone:stop_duration=" in va_src


def test_image_agent_promo_cap_and_emergency_dedup_guards():
    ia_src = Path("/Users/v.v.k/Documents/lazy_line_Auto_tube/agents/image_agent.py").read_text(encoding="utf-8")
    assert "max_promo_allowed = 14 if is_longform_run else 10" in ia_src
    assert "find_local_contestant_image(cand_scene_txt, used_hashes=used_hashes, used_dhashes=used_dhashes)" in ia_src
    assert 'find_local_contestant_image(f"{headline}", used_hashes=used_hashes, used_dhashes=used_dhashes)' in ia_src


def test_beats_match_script_rejects_stale_english_delivery_plan():
    from edge_tts_generator import beats_match_script

    stale_english_beats = [
        "Bigg బాస్ తెలుగు season 10 is heating up! After last weeks double ఎలిమినేషన్, only nine contestants remain.",
        "The final showdown has narrowed to a classic Trigun versus Mukesh battle.",
    ]
    current_telugu_script = (
        "బిగ్ బాస్ 10 హౌస్‌లో 13వ వారం ఎలిమినేషన్ గండం ఎవరికి అనేది హాట్ టాపిక్‌గా మారింది. "
        "సుధీర్ రెడ్డి ఎలిమినేషన్ అయినట్లు శనివారం అప్‌డేట్స్ వచ్చాయి."
    )
    assert beats_match_script(stale_english_beats, current_telugu_script) is False

    matching_beats = [
        "బిగ్ బాస్ 10 హౌస్‌లో 13వ వారం ఎలిమినేషన్ గండం ఎవరికి అనేది హాట్ టాపిక్‌గా మారింది.",
        "సుధీర్ రెడ్డి ఎలిమినేషన్ అయినట్లు శనివారం అప్‌డేట్స్ వచ్చాయి.",
    ]
    assert beats_match_script(matching_beats, current_telugu_script) is True


def test_ocr_guard_rejects_promo_bumper_cards(tmp_path, monkeypatch):
    from tools import ocr_guard

    img = tmp_path / "1.jpg"
    img.write_bytes(b"fake")
    monkeypatch.setattr(ocr_guard, "scan_images_ocr", lambda paths: {str(img): "Family Time"})
    ok1, _, reason1 = ocr_guard.check_asset_prior_seasons(img, is_bb=True, allow_current_promo_bug=True)
    assert ok1 is False
    assert "Family Time" in reason1

    monkeypatch.setattr(ocr_guard, "scan_images_ocr", lambda paths: {str(img): "ఈరోజు"})
    ok2, _, reason2 = ocr_guard.check_asset_prior_seasons(img, is_bb=True, allow_current_promo_bug=True)
    assert ok2 is False
    assert "bumper" in reason2.lower()


def test_image_agent_blocks_bb_memes_flux_and_blank_gradients():
    ia_src = Path("/Users/v.v.k/Documents/lazy_line_Auto_tube/agents/image_agent.py").read_text(encoding="utf-8")
    assert '"నాగ్"' in ia_src
    assert "if is_bb_scene or is_pure_movie_or_ent:" in ia_src
    assert "elif not is_longform_run and not is_current_bb:" in ia_src
    assert "[Final Visual Guard]" in ia_src


def test_clean_and_crop_16_9_preserves_portrait_head(tmp_path):
    from PIL import Image
    from providers.image import clean_and_crop_image

    # Portrait 600x1000 with bright head region near top (y=50..250)
    src = tmp_path / "portrait.jpg"
    im = Image.new("RGB", (600, 1000), color=(20, 20, 30))
    for y in range(50, 250):
        for x in range(200, 400):
            im.putpixel((x, y), (240, 210, 180))
    im.save(src, "JPEG")

    out = clean_and_crop_image(src, aspect_ratio="16:9")
    with Image.open(out) as res:
        assert res.size == (1920, 1080)
        # Center column top area (y=120, x=960) should still contain the bright head pixels (not cropped off!)
        r, g, b = res.getpixel((960, 120))
        assert r > 180 and g > 150


def test_bb10_promo_first_fast_path_present():
    ia_src = Path("/Users/v.v.k/Documents/lazy_line_Auto_tube/agents/image_agent.py").read_text(encoding="utf-8")
    assert "[BB10 Promo-First]" in ia_src
    assert "if is_bb_scene and can_use_promo:" in ia_src

    sa_src = Path("/Users/v.v.k/Documents/lazy_line_Auto_tube/agents/script_agent.py").read_text(encoding="utf-8")
    assert "effective_min_words = 92 if is_indic else 95" in sa_src

    ra_src = Path("/Users/v.v.k/Documents/lazy_line_Auto_tube/agents/review_agent.py").read_text(encoding="utf-8")
    assert "treat 'Shiv' / 'Shiva' as the same contestant" in ra_src


def test_telugu_boss_phonetic_and_no_repeated_hook():
    from telugu_phonetic_normalizer import normalize_telugu_tech_script
    norm = normalize_telugu_tech_script("బిగ్ బాస్ 10 లో బాస్ ఆట! సబసక్రైబ్ చేయండి ప్రెండ్స్!")
    assert "Bigg Boss Ten" not in norm
    assert "బిగ్ బాస్ టెన్" in norm
    assert "సబసక్రైబ్" in norm
    assert "ప్రెండ్స్" in norm

    he_src = Path("/Users/v.v.k/Documents/lazy_line_Auto_tube/agents/hook_engine.py").read_text(encoding="utf-8")
    assert "హౌస్ లో ఉన్న వాళ్లకే దిక్కు లేదు" not in he_src

    db_src = Path("/Users/v.v.k/Documents/lazy_line_Auto_tube/dashboard.py").read_text(encoding="utf-8")
    assert "Spoken Outro / CTA Style" in db_src
    assert "పార్ట్ 2 కోసం సబసక్రైబ్ చేయండి ప్రెండ్స్!" in db_src
    assert "పార్ట్ 2 కోసం సబ్‌స్క్రైబ్ చేయండి ఫ్రెండ్స్!" in db_src









