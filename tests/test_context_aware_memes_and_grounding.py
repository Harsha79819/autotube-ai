import unittest
from pathlib import Path
import json

ROOT = Path(__file__).resolve().parent.parent

class TestContextAwareMemesAndGrounding(unittest.TestCase):

    def test_meme_allocation_rules(self):
        """
        Verifies:
        - Bigg Boss topics allow memes (max_script_memes = 3)
        - Roasting and Movie Review Roasting topics allow memes (max_script_memes = 3)
        - Pure Cinema & Entertainment news strictly bans memes (max_script_memes = 0)
        - Tech News strictly bans memes (max_script_memes = 0)
        """
        from agents.script_agent import synthesize_beat_visual_plan

        delivery_plan = [
            {"beat_id": 1, "spoken_text": "ఈ రోజు బిగ్గెస్ట్ న్యూస్ మీ ముందుకు వచ్చింది!", "emotion": "hype"},
            {"beat_id": 2, "spoken_text": "ఈ ప్రకటన చూసి అందరికీ మైండ్ బ్లాంక్ అయిపోయింది, పూర్తి షాక్!", "emotion": "shocked"},
            {"beat_id": 3, "spoken_text": "అసలు ఏం జరుగుతుందో ఎవరికీ అర్థం కావడం లేదు!", "emotion": "confused"},
            {"beat_id": 4, "spoken_text": "ఈ విషయంపై మీరేమనుకుంటున్నారో కింద కామెంట్స్ లో చెప్పండి!", "emotion": "dramatic_question"},
        ]

        # 1. Pure Cinema & Entertainment News -> MUST HAVE ZERO MEMES
        cinema_visuals = synthesize_beat_visual_plan(
            delivery_plan,
            topic="Tollywood 268 Crore Movie Coming To OTT Platform",
            content_type="Cinema & Entertainment",
        )
        for v in cinema_visuals:
            self.assertNotIn("Telugu Reaction Meme", v, "Pure Cinema & Entertainment news must NOT contain memes!")
            self.assertNotIn("Brahmanandam", v, "Pure Cinema & Entertainment news must NOT contain comedian memes!")

        # 2. Tech News -> MUST HAVE ZERO MEMES
        tech_visuals = synthesize_beat_visual_plan(
            delivery_plan,
            topic="Samsung Galaxy S27 Ultra Features and Launch Leaks",
            content_type="Tech News",
        )
        for v in tech_visuals:
            self.assertNotIn("Telugu Reaction Meme", v, "Tech news must NOT contain memes!")
            self.assertNotIn("Brahmanandam", v, "Tech news must NOT contain comedian memes!")

        # 3. Bigg Boss Telugu -> MUST ALLOW REACTION MEMES FOR ROAST / SHOCK BEATS
        bb_visuals = synthesize_beat_visual_plan(
            delivery_plan,
            topic="Bigg Boss Telugu 10 Week 12 Nominations Drama & Fight",
            content_type="Bigg Boss Telugu",
        )
        has_bb_meme = any("Telugu Reaction Meme" in v or "Brahmanandam" in v for v in bb_visuals)
        self.assertTrue(has_bb_meme, "Bigg Boss topic must allow reaction memes on emotional/shock beats!")

        # 4. Roasting / Movie Review Roasts -> MUST ALLOW REACTION MEMES
        roast_visuals = synthesize_beat_visual_plan(
            delivery_plan,
            topic="Tollywood Overhyped Flop Movie Review Roast",
            content_type="Roasting",
        )
        has_roast_meme = any("Telugu Reaction Meme" in v or "Brahmanandam" in v for v in roast_visuals)
        self.assertTrue(has_roast_meme, "Roasting / Movie Review Roast must allow reaction memes!")

    def test_format_recommendation_logic(self):
        """
        Verifies:
        - Concise news (< 200 words) -> recommends Shorts (30-50s, 9:16)
        - In-depth / deep dive / multi-section topic (>= 200 words) -> recommends Long-Form (2-4m / 6-9m, 16:9)
        """
        from agents.topic_suggester import recommend_format_for_topic

        # Brief breaking news
        short_rec = recommend_format_for_topic(
            topic="Tollywood Star Hero New Movie Title Announcement",
            content_type="Cinema & Entertainment",
            source_context={"articles": [{"article_text": "Short update about movie title announcement."}]},
        )
        self.assertEqual(short_rec["recommended_format"], "Shorts")
        self.assertEqual(short_rec["target_duration"], "30-50s")
        self.assertEqual(short_rec["aspect_ratio"], "9:16")

        # In-depth deep dive topic
        deep_rec = recommend_format_for_topic(
            topic="The Complete History of Golconda Diamonds: Deep Dive",
            content_type="Custom Topic / Deep Dive",
            source_context={"articles": [{"article_text": "Detailed history word count " * 80}]},
        )
        self.assertEqual(deep_rec["recommended_format"], "Long-Form")
        self.assertIn(deep_rec["target_duration"], ("2-4m", "6-9m"))
        self.assertEqual(deep_rec["aspect_ratio"], "16:9")

        # Full Movie Review
        review_rec = recommend_format_for_topic(
            topic="Devara Detailed Movie Review and Box Office Analysis",
            content_type="Movie Reviews",
            source_context={"articles": [{"article_text": "Comprehensive critique of acting, screenplay, and technical elements " * 30}]},
        )
        self.assertEqual(review_rec["recommended_format"], "Long-Form")
        self.assertEqual(review_rec["target_duration"], "2-4m")
        self.assertEqual(review_rec["aspect_ratio"], "16:9")

    def test_image_agent_meme_restrictions(self):
        """
        Inspects agents/image_agent.py source code to ensure pure movie & entertainment
        news has max_memes = 0 and cannot fall back to external comedy memes.
        """
        img_code = (ROOT / "agents" / "image_agent.py").read_text(encoding="utf-8")

        # Verify max_memes logic
        self.assertIn("is_pure_movie_or_ent", img_code)
        self.assertIn("max_memes = 0", img_code)
        self.assertIn("elif is_bb_scene or is_roast_or_sarcastic or is_movie_review_roast:", img_code)
        self.assertIn("max_memes = 3", img_code)

        # Verify fallback guard ensures pure movie is excluded from meme fallbacks
        self.assertIn("allow_meme_fb = (is_bb_mode or is_roast_cat or is_review_roast) and not is_pure_movie", img_code)
        self.assertIn("allow_emergency_meme = (is_bb_mode or is_roast_cat or is_review_roast) and not is_pure_movie", img_code)


if __name__ == "__main__":
    unittest.main()
