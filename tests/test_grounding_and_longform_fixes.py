"""
Tests for Telugu/News Source Grounding, Anti-Hallucination, and Long-Form Pipeline Fixes.
"""
import json
import subprocess
import unittest
from pathlib import Path
from unittest.mock import patch

from agents.news_verifier import _extract_topic_tokens
from agents.roast_engine import extract_topic_facts
from agents.review_agent import _format_source_grounding_context, verify_script_facts
from agents.script_agent import auto_calibrate_script_to_profile, ensure_dynamic_outro_cta
from config.format_profiles import get_format_profile
from data.bb10_contestants import get_active_contestants_prompt_context
from ken_burns import assemble_with_transitions


class TestGroundingAndLongformFixes(unittest.TestCase):
    def test_extract_topic_tokens_preserves_telugu_and_english(self):
        tokens = _extract_topic_tokens("హైదరాబాద్ మెట్రో కొత్త రూట్ update 2026")
        self.assertIn("హైదరాబాద్", tokens)
        self.assertIn("మెట్రో", tokens)
        self.assertIn("కొత్త", tokens)
        self.assertIn("రూట్", tokens)
        self.assertIn("update", tokens)
        self.assertNotIn("2026", tokens)

    def test_roast_engine_uses_headline_and_article_text(self):
        captured_prompts = []

        def fake_cascade(prompt, **kwargs):
            captured_prompts.append(prompt)
            return "- Fact one from article\n- Fact two from article"

        source_ctx = {
            "status": "SOURCES_FOUND",
            "articles": [
                {
                    "headline": "Hyderabad Metro Phase 2 Approved",
                    "snippet": "Short snippet",
                    "article_text": "Telangana cabinet approved the 76 km Hyderabad Metro Phase 2 corridor at Rs 24,269 crore.",
                }
            ],
        }
        with patch("agents.roast_engine.generate_text_cascade", side_effect=fake_cascade):
            facts = extract_topic_facts("Hyderabad Metro Phase 2", source_context=source_ctx)

        self.assertEqual(len(facts), 2)
        self.assertTrue(captured_prompts)
        self.assertIn("Hyderabad Metro Phase 2 Approved", captured_prompts[0])
        self.assertIn("24,269 crore", captured_prompts[0])

    def test_review_agent_formats_sources_and_runs_audit_even_without_digits(self):
        source_ctx = {
            "status": "SOURCES_FOUND",
            "articles": [
                {
                    "headline": "ISRO launches new weather satellite",
                    "source": "The Hindu",
                    "published_at": "Mon, 01 Dec 2026 08:00:00 GMT",
                    "snippet": "INSAT satellite lifted off from Sriharikota.",
                    "article_text": "ISRO successfully launched the INSAT weather satellite from Sriharikota.",
                }
            ],
        }
        formatted = _format_source_grounding_context(source_ctx)
        self.assertIn("ISRO launches new weather satellite", formatted)
        self.assertIn("Sriharikota", formatted)

        with patch("agents.review_agent.get_client") as mock_client:
            mock_client.return_value.models.generate_content.return_value.text = json.dumps({
                "passed": True,
                "score": 92,
                "issues": [],
                "feedback": "Grounded cleanly.",
            })
            res = verify_script_facts(
                "శ్రీహరికోట నుంచి ఇస్రో కొత్త వాతావరణ ఉపగ్రహాన్ని ప్రయోగించింది.",
                topic="ISRO satellite launch",
                context=source_ctx,
            )
        self.assertTrue(res["passed"])
        mock_client.assert_called_once()

    def test_chunked_assemble_with_transitions_over_14_clips(self):
        test_dir = Path("output/test_chunked_assembly")
        test_dir.mkdir(parents=True, exist_ok=True)
        clips = []
        durs = []
        out_path = test_dir / "merged_16.mp4"
        try:
            for i in range(16):
                c = test_dir / f"c_{i:02d}.mp4"
                dur = 0.65 if i < 15 else 0.50
                subprocess.run(
                    [
                        "ffmpeg", "-y", "-f", "lavfi",
                        "-i", f"color=c=blue:s=320x180:d={dur}",
                        "-c:v", "libx264", "-pix_fmt", "yuv420p", "-r", "30",
                        str(c),
                    ],
                    capture_output=True,
                    check=True,
                )
                clips.append(str(c))
                durs.append(0.50)

            res = assemble_with_transitions(
                scene_clips=clips,
                output_path=str(out_path),
                transition_duration=0.15,
                scene_durations=durs,
            )
            self.assertTrue(Path(res).exists())
            self.assertGreater(Path(res).stat().st_size, 1000)
        finally:
            for c in clips:
                Path(c).unlink(missing_ok=True)
            out_path.unlink(missing_ok=True)
            if test_dir.exists():
                try:
                    test_dir.rmdir()
                except Exception:
                    pass

    def test_30_50s_short_calibration_stays_under_90_words_and_no_double_cta(self):
        prof = get_format_profile("30-50s", language="Telugu")
        base_72_words = (
            "బిగ్ బాస్ పదిలో ఎనిమిది బోంబ్ బాక్స్ నామినేషన్స్ హౌస్ మొత్తాన్ని షేక్ చేశాయి! "
            "ప్రతి బాక్స్ వెనుక ఒక షాకింగ్ ట్విస్ట్ ఉండటంతో కంటెస్టెంట్ల గుండెల్లో రైళ్లు పరిగెత్తాయి! "
            "సేఫ్ గేమ్ ఆడిన వాళ్ల ముసుగులు ఒక్కొక్కటిగా బయటపడి అందరికీ మైండ్ బ్లాంక్ అయింది! "
            "ఈ వారం ఎవరు బ్లాక్ అవుట్ అవుతారో అన్న టెన్షన్ పీక్స్‌కి చేరింది! "
            "ఈ ఎనిమిది మందిలో నెక్స్ట్ ఎవరు ఎలిమినేట్ అవుతారో కామెంట్ చేయండి!"
        )
        cal = auto_calibrate_script_to_profile(
            script=base_72_words,
            profile=prof,
            topic="బిగ్ బాస్ 10: 8 బోంబ్-బాక్స్ నామినేషన్స్",
            content_type="Bigg Boss Telugu",
        )
        w_count = len(cal.split())
        self.assertGreaterEqual(w_count, 58)
        self.assertLessEqual(w_count, 90, f"30-50s Short exceeded 90 words: {w_count} words -> {cal}")
        self.assertEqual(cal.count("కామెంట్"), 1, f"Duplicate comment CTA found: {cal}")

    def test_ensure_dynamic_outro_cta_avoids_duplicate_comment_prompt(self):
        s = "హౌస్‌లో నామినేషన్స్ హీట్ పెరిగింది! మీ ప్రెడిక్షన్ ఏంటో కామెంట్ బాక్స్‌లో చెప్పండి!"
        out = ensure_dynamic_outro_cta(s, topic="బిగ్ బాస్ 10: 8 బోంబ్-బాక్స్ నామినేషన్స్", is_indic=True)
        self.assertEqual(out.count("కామెంట్"), 1, f"Should not duplicate comment CTA: {out}")
        self.assertIn("సబ్‌స్క్రైబ్", out)

    def test_bb10_context_has_no_stale_toy_dagger_storyline(self):
        ctx = get_active_contestants_prompt_context()
        self.assertNotIn("toy dagger", ctx.lower())
        self.assertNotIn("store room sit-ups", ctx.lower())
        self.assertIn("SPECIFIC EVENT", ctx)

    def test_news_verifier_rejects_old_bb10_day_18_and_week_3_recaps(self):
        from agents.news_verifier import _is_article_episode_fresh
        topic = "బిగ్ బాస్ 10: దేబ్జాని క్యాప్టెన్సీపై త్రిగుణ్ క్లాష్!"
        self.assertFalse(_is_article_episode_fresh(
            topic,
            "Bigg Boss 10 Telugu Day 18 Updates: Naresh vs Vamsi Buzzer War",
            url="https://tv9telugu.com/entertainment/tollywood/bigg-boss-10-telugu-latest-day-18-episode-updates-featured-major-high-voltage-drama-1919098.html",
            snippet="Third week captaincy contender task with Shalini and Vamsi",
        ))
        self.assertFalse(_is_article_episode_fresh(
            topic,
            "Bigg Boss Telugu 10 Captaincy Task Contenders",
            url="https://www.teluguone.com/tmdb/tvnews/bigg-boss-telugu-10-new-captain-sudheer-tl-233919c51.html",
            snippet="Selection process among Varshini, Mukesh, Ram Prasad, Vamsi, and Trigun",
        ))
        self.assertTrue(_is_article_episode_fresh(
            topic,
            "Bigg Boss Telugu 10 Week 13 Ticket to Finale: Debjani Modak vs Thrigun",
            url="https://example.com/bb10-week-13-day-86-updates",
            snippet="Current Week 13 finale race updates",
        ))

    def test_trending_roast_blacklist_blocks_surreal_gibberish(self):
        from tools.trending_roast_topics import BLACKLIST_OUTDATED_AND_NOISE
        joined = " ".join(BLACKLIST_OUTDATED_AND_NOISE).lower()
        for bad in ("quantum", "కుక్రూమ్", "గుడ్డెల", "క్వాంటం"):
            self.assertIn(bad, joined)

    def test_run_stage_with_timeout_does_not_hang_on_stuck_thread(self):
        import time
        import pipeline
        t0 = time.time()
        with self.assertRaises(TimeoutError):
            pipeline.run_stage_with_timeout("ThumbnailHangTest", 0.2, lambda: time.sleep(5.0))
        elapsed = time.time() - t0
        self.assertLess(elapsed, 1.5, f"Timeout wrapper hung waiting for stuck thread: {elapsed:.2f}s")


if __name__ == "__main__":
    unittest.main()
