import json
import subprocess
from pathlib import Path
from unittest.mock import patch

import pytest


def test_prepare_script_for_tts_preserves_telugu_reduplication_and_punctuation():
    from edge_tts_generator import prepare_script_for_tts

    raw = "బిగ్ బాస్ హౌస్ ఇప్పుడు త్రిగుణ్ తెలివితేటలతో రచ్చ రచ్చ! త్రిగుణ్ గారు ఏకంగా ఓపెన్ అయిపోయారు."
    cleaned = prepare_script_for_tts(raw)

    assert "రచ్చ రచ్చ!" in cleaned
    assert "తెలివితేటలతో రచ్చ త్రిగుణ్" not in cleaned


def test_emotion_presets_and_voice_tuning_match_brisk_shruti_delivery():
    from edge_tts_generator import EMOTION_PRESETS
    import pipeline

    for name, preset in EMOTION_PRESETS.items():
        rate_val = int(preset["rate"].replace("%", "").replace("+", ""))
        assert 10 <= rate_val <= 18, f"EMOTION_PRESETS[{name!r}] out of brisk Shruti range: {preset['rate']}"

    assert pipeline.VOICE_TUNING["te-IN-ShrutiNeural"][0] == "+16%"
    assert pipeline.VOICE_TUNING["te-IN-ShrutiNeural-Roast"][0] == "+17%"


def test_news_verifier_rejects_mismatched_season():
    from agents.news_verifier import _is_article_season_compatible, _score_news_article

    topic = "బిగ్ బాస్ 10 లైవ్ రచ్చ రోస్ట్: త్రిగుణ్"
    bad_headline = "Bigg Boss 3 Poll Results: Who will win Season 3?"
    bad_url = "https://telugu.samayam.com/tv/bigg-boss-telugu/samayam-telugu-polls-who-will-be-the-title-winner-of-bigg-boss-season-3-telugu/articleshow/71831117.cms"

    assert _is_article_season_compatible(topic, bad_headline, url=bad_url) is False
    assert _score_news_article(topic, bad_headline, "", "Season 3 news body", "Fri, 01 Nov 2019 10:00:00 GMT") == -100
    assert _is_article_season_compatible(topic, "Bigg Boss Telugu 10 Nominations Day 70", url="https://example.com/bb10") is True


def test_audio_audit_flags_final_video_truncation_and_sync_mismatch(tmp_path):
    from agents.review_agent import audit_audio_quality

    voice_mp3 = tmp_path / "voice.mp3"
    paced_wav = tmp_path / "voice_paced.wav"
    mixed_wav = tmp_path / "mixed_audio.wav"
    final_mp4 = tmp_path / "final_video.mp4"
    script_txt = tmp_path / "script.txt"
    trans_json = tmp_path / "transcription.json"

    for p in (voice_mp3, paced_wav, mixed_wav, final_mp4):
        p.write_bytes(b"0" * 4096)
    script_txt.write_text("ఒకటి రెండు మూడు నాలుగు ఐదు ఆరు ఏడు ఎనిమిది తొమ్మిది పది", encoding="utf-8")
    trans_json.write_text(json.dumps({"text": script_txt.read_text(encoding="utf-8")}), encoding="utf-8")

    def fake_run(cmd, *args, **kwargs):
        exe = cmd[0]
        target = cmd[-1]
        if exe == "ffprobe":
            if str(paced_wav) in target or str(mixed_wav) in target:
                return subprocess.CompletedProcess(cmd, 0, stdout="94.3\n", stderr="")
            return subprocess.CompletedProcess(cmd, 0, stdout="84.0\n", stderr="")
        if exe == "ffmpeg":
            return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="mean_volume: -14.2 dB\nmax_volume: -1.5 dB\n")
        raise AssertionError(f"Unexpected cmd: {cmd}")

    with patch("subprocess.run", side_effect=fake_run):
        res = audit_audio_quality(
            voice_path=str(voice_mp3),
            script_path=str(script_txt),
            transcription_path=str(trans_json),
        )

    assert res["status"] == "POOR"
    assert res["score"] <= 35
    assert any("CRITICAL AUDIO DEFECT" in iss for iss in res["issues"])


def test_voice_agent_respects_135s_target_without_shorts_clamping_or_double_atempo(tmp_path, monkeypatch):
    import asyncio
    from agents import voice_agent

    monkeypatch.chdir(tmp_path)
    out = tmp_path / "output"
    out.mkdir(parents=True, exist_ok=True)
    (out / "script.txt").write_text("బిగ్ బాస్ హౌస్ లో త్రిగుణ్ స్ట్రాటజీ గట్టిగా ఉంది! లైక్, షేర్, సబ్‌స్క్రైబ్ చేసుకోండి!", encoding="utf-8")

    observed_speeds = []
    observed_clamp_calls = []

    async def fake_roast(**kwargs):
        (out / "voice.mp3").write_bytes(b"MP3" * 1000)
        return str(out / "voice.mp3"), [{"text": "బిగ్", "start": 0.0, "end": 0.4}]

    def fake_clean(in_p, out_p, target_speed=1.0, **kwargs):
        observed_speeds.append(target_speed)
        Path(out_p).write_bytes(b"WAV" * 1000)
        return str(out_p)

    def fake_mix(voice_path, music_path, output_path, **kwargs):
        Path(output_path).write_bytes(b"MIXED" * 1000)
        return str(output_path)

    def fake_subproc(cmd, *args, **kwargs):
        if cmd[0] == "ffprobe":
            return subprocess.CompletedProcess(cmd, 0, stdout="94.3\n", stderr="")
        if cmd[0] == "ffmpeg":
            if "-filter:a" in cmd:
                observed_clamp_calls.append(cmd)
            target = cmd[-1]
            if str(target).endswith((".wav", ".mp3")):
                Path(target).write_bytes(b"BIN" * 1000)
            return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")
        return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")

    with (
        patch("edge_tts_generator.generate_roast_speech_with_emotions", side_effect=fake_roast),
        patch("agents.voice_agent.clean_and_pace_voice", side_effect=fake_clean),
        patch("agents.voice_agent.select_mood_music", return_value="bg_music/tech_energetic_01.mp3"),
        patch("agents.voice_agent.mix_with_background_music", side_effect=fake_mix),
        patch("agents.run_report.measure_leading_silence", return_value=0.02),
        patch("subprocess.run", side_effect=fake_subproc),
    ):
        asyncio.run(
            voice_agent.create_voice(
                voice="te-IN-ShrutiNeural-Roast",
                rate="+17%",
                pitch="+0Hz",
                aspect_ratio="9:16",
                is_longform=False,
                target_duration="120-150s",
            )
        )

    assert observed_speeds == [1.0], f"Edge-TTS should not receive stacked atempo; got {observed_speeds}"
    assert observed_clamp_calls == [], f"135s video must not be Shorts-clamped at 94.3s; got {observed_clamp_calls}"


def test_final_video_agent_offsets_hook_overlay_when_poster_exists():
    src = Path("agents/final_video_agent.py").read_text(encoding="utf-8")
    assert 'hook_enable = "between(t,0.35,2.35)" if has_poster_overlay else "between(t,0,2.0)"' in src


def test_video_agent_uses_thread_pool_and_supervisor_cycles_all_images():
    v_src = Path("agents/video_agent.py").read_text(encoding="utf-8")
    assert "concurrent.futures.ThreadPoolExecutor" in v_src
    assert "concurrent.futures.ProcessPoolExecutor" not in v_src
    assert "get_audio_duration" not in v_src
    assert "get_clip_duration(cand_paced)" in v_src

    s_src = Path("supervisor.py").read_text(encoding="utf-8")
    assert "supervisor_concat.txt" in s_src


def test_roast_loanword_sanitizer_cleans_machine_translations():
    from agents.roast_engine import _sanitize_awkward_loanwords

    bad = "ఇంగ్రిడియంస్ అవసరమంటూ హౌస్ మాట్స్ ట్రోల్ చేశారు! త్రిగుణ్ యొక్క ప్లాన్ మరియు గాలికి గాలి పుట్టించారు!"
    cleaned = _sanitize_awkward_loanwords(bad)

    assert "ఇంగ్రిడియంస్" not in cleaned
    assert "హౌస్ మాట్స్" not in cleaned
    assert "హౌస్‌మేట్స్" in cleaned
    assert "గాలికి గాలి పుట్టించారు" not in cleaned
    assert " యొక్క " not in cleaned


def test_ocr_guard_rejects_clickbait_promo_thumbnails(tmp_path):
    from tools.ocr_guard import check_asset_prior_seasons

    dummy = tmp_path / "promo.jpg"
    dummy.write_bytes(b"JPG" * 500)

    for ocr_text in [
        "10 BIGG BOSS | WORST CONTESTANT | 9 PM",
        "TEMPER VAMSI ELIMINATED",
        "BIGG BOSS | Promo + live analysis",
        "DAILY NEWS & ANALYSIS | DNA",
        "W/O ANIVESH MOVIE TRAILER",
    ]:
        with patch("tools.ocr_guard.scan_images_ocr", return_value={str(dummy): ocr_text}):
            ok, _, reason = check_asset_prior_seasons(dummy, is_bb=True)
        assert ok is False, f"Expected reject for {ocr_text!r}, got reason={reason!r}"

    # Official Star Maa BB10 promo frames may have 'STAR MAA' or '9 PM', which should pass when explicitly sourcing promos
    with patch("tools.ocr_guard.scan_images_ocr", return_value={str(dummy): "STAR MAA | 10 BIGG BOSS | 9 PM"}):
        ok_promo, _, _ = check_asset_prior_seasons(dummy, is_bb=True, allow_current_promo_bug=True)
    assert ok_promo is True

    # Even in promo mode, prior seasons (BB9) or clickbait overlays must remain blocked
    with patch("tools.ocr_guard.scan_images_ocr", return_value={str(dummy): "STAR MAA | BIGG BOSS 9 | 9 PM"}):
        ok_old, _, _ = check_asset_prior_seasons(dummy, is_bb=True, allow_current_promo_bug=True)
    assert ok_old is False


def test_gtts_fallback_raises_instead_of_silent_dead_air(tmp_path):
    import sys
    import types
    import pytest
    import edge_tts_generator

    class BrokenGTTS:
        def __init__(self, *args, **kwargs):
            raise ConnectionError("offline / 403 blocked")

    fake_mod = types.ModuleType("gtts")
    fake_mod.gTTS = BrokenGTTS
    out_mp3 = tmp_path / "fail.mp3"

    with patch.dict(sys.modules, {"gtts": fake_mod}):
        with pytest.raises(RuntimeError, match="no silent|failed"):
            edge_tts_generator.generate_gtts_speech_sync("టెస్ట్", str(out_mp3), lang="te")

    assert not out_mp3.exists()


def test_final_video_agent_renders_last_1500ms_video_id_stamp(tmp_path):
    from PIL import Image
    from agents import final_video_agent

    ov = tmp_path / "video_id_overlay.png"
    res = final_video_agent._build_video_id_stamp_overlay("1202-144510", str(ov), width=1080, height=1920)
    assert res and ov.exists()
    with Image.open(ov) as im:
        assert im.size == (1080, 1920)
        assert im.mode == "RGBA"
        # Top-right corner region must contain non-transparent pixels while top-left stays transparent
        assert im.getpixel((50, 50))[3] == 0
        top_right_alpha = [im.getpixel((x, 55))[3] for x in range(850, 1050, 10)]
        assert any(a > 0 for a in top_right_alpha)

    src = Path("agents/final_video_agent.py").read_text(encoding="utf-8")
    assert "enable='between(t,{stamp_start:.2f},{stamp_end:.2f})'" in src
