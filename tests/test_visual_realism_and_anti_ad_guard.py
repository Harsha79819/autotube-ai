#!/usr/bin/env python3
"""
tests/test_visual_realism_and_anti_ad_guard.py
Unit tests verifying:
1. Full-Bleed 9:16 Cinema Cropping (Zero blurred letterbox smudges).
2. OCR Guard rejecting commercial ads (Jar gold ad), salary cards, and TV broadcast promo bugs.
3. Contestant Gallery prioritization over generic web/AI fallbacks.
4. Prevention of generic FLUX horror alleyways in Bigg Boss mode.
"""

import unittest
import shutil
from pathlib import Path
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent


class TestVisualRealismAndAntiAdGuard(unittest.TestCase):
    def setUp(self):
        self.tmp_dir = ROOT / "output" / "test_visual_guard_suite"
        self.tmp_dir.mkdir(parents=True, exist_ok=True)

    def tearDown(self):
        if self.tmp_dir.exists():
            shutil.rmtree(self.tmp_dir, ignore_errors=True)

    def test_full_bleed_cinema_eliminates_blurred_margins(self):
        """Landscape 16:9 images must fill the 1080x1920 frame edge-to-edge with no dark scrim or blur."""
        from providers.image import clean_and_crop_image

        test_img = self.tmp_dir / "landscape_scene.jpg"
        # Solid vibrant green 1280x720
        Image.new("RGB", (1280, 720), (30, 200, 40)).save(test_img)

        clean_and_crop_image(test_img, aspect_ratio="9:16")
        res = Image.open(test_img)
        self.assertEqual(res.size, (1080, 1920), "Must be exact 1080x1920 vertical canvas")

        # Sample center - must be vibrant green without cropping away content
        mid = res.getpixel((540, 960))
        self.assertGreater(mid[1], 150, "Center must remain vibrant original content")
        self.assertEqual(res.size, (1080, 1920), "Must be exact 1080x1920 canvas")

    def test_ocr_guard_rejects_ads_salaries_and_broadcast_bugs(self):
        """Native OCR Guard must strictly disqualify commercial ads, salary cards, and TV bugs."""
        from tools.ocr_guard import check_asset_prior_seasons
        from unittest.mock import patch

        test_p = self.tmp_dir / "sample.jpg"
        Image.new("RGB", (500, 500), (255, 255, 255)).save(test_p)

        cases = [
            ("Save in | Gold daily, | starting at 10/-", False, "commercial advertisement"),
            ("Bigg Boss Telugu 10 contestants salaries per week", False, "salary infographic"),
            ("Star Maa | BIGG BOSS | 9.30PM", False, "broadcast promo bug"),
            ("Maruti Suzuki | Star Maa 9.30 PM", False, "commercial advertisement"),
            ("Download Dream11 win cash daily", False, "commercial advertisement"),
            ("@telugufocus_updates follow for more", False, "watermark"),
            ("Mukesh Gowda Discussion Bigg Boss Telugu 10", True, "OK"),
        ]

        for mock_ocr_text, expected_clean, expected_substr in cases:
            with patch("tools.ocr_guard.scan_images_ocr", return_value={str(test_p): mock_ocr_text}):
                is_clean, detected, reason = check_asset_prior_seasons(test_p, is_bb=True)
                self.assertEqual(
                    is_clean,
                    expected_clean,
                    f"Expected is_clean={expected_clean} for '{mock_ocr_text}', got reason: {reason}",
                )
                if not expected_clean:
                    self.assertIn(
                        expected_substr.lower(),
                        reason.lower(),
                        f"Expected '{expected_substr}' in '{reason}'",
                    )

    def test_contestant_gallery_priority(self):
        """When contestant is mentioned, local gallery photo must be selected directly."""
        from agents.image_agent import find_local_contestant_image

        res_mukesh = find_local_contestant_image("ముకేష్ పూల్ టాస్క్‌లో ప్లాన్ చేశాడు")
        self.assertIsNotNone(res_mukesh, "Must identify Mukesh from Telugu text")
        slug, path = res_mukesh
        self.assertIn("mukesh", slug)
        self.assertTrue(path.exists(), f"Local image {path} must exist")

        res_thrigun = find_local_contestant_image("త్రిగుణ్ కోపంగా నిర్ణయం తీసుకున్నాడు")
        self.assertIsNotNone(res_thrigun, "Must identify Thrigun from Telugu text")
        slug, path = res_thrigun
        self.assertIn("thrigun", slug)
        self.assertTrue(path.exists(), f"Local image {path} must exist")

    def test_bb_mode_dedup_never_calls_generic_flux(self):
        """In Bigg Boss mode, dedup must use contestant galleries, stage set, or Telugu memes, NEVER FLUX."""
        from agents.visual_agent import deduplicate_consecutive_assets
        from unittest.mock import patch

        assets_dir = self.tmp_dir / "assets"
        assets_dir.mkdir(parents=True, exist_ok=True)

        # Create 4 identical images to trigger dedup
        base_img = Image.new("RGB", (1080, 1920), (100, 150, 200))
        for i in range(1, 5):
            base_img.save(assets_dir / f"{i}.jpg")

        narrations = {
            1: "ముకేష్ టాస్క్ ఆడాడు",
            2: "ముకేష్ మరో నిర్ణయం",
            3: "ముకేష్ మూడో ప్లాన్",
            4: "హౌస్‌లో గొడవ",
        }

        with patch("agents.visual_agent.generate_ai_visual") as mock_flux:
            deduplicate_consecutive_assets(
                assets_dir=assets_dir,
                section_narrations=narrations,
                visuals=["visual 1", "visual 2", "visual 3", "visual 4"],
                aspect_ratio="9:16",
                topic_category="entertainment",
                max_consecutive=2,
                target_count=4,
                show_context="Bigg Boss Telugu 10",
            )
            # generate_ai_visual (FLUX) must NOT have been called in Bigg Boss mode!
            self.assertFalse(mock_flux.called, "FLUX text-to-image must NEVER be called in Bigg Boss mode!")

    def test_render_smart_canvas_image_is_full_bleed(self):
        """render_smart_canvas_image must crop landscape images into full-bleed 1080x1920 with zero blurred letterbox."""
        from agents.video_agent import render_smart_canvas_image

        in_img = self.tmp_dir / "landscape_input.jpg"
        # 16:9 bright blue landscape
        Image.new("RGB", (1920, 1080), (20, 100, 240)).save(in_img)

        out_img = render_smart_canvas_image(in_img, target_width=1080, target_height=1920)
        res = Image.open(out_img)
        self.assertEqual(res.size, (1080, 1920), "Must be exactly 1080x1920")

        mid_pix = res.getpixel((540, 960))
        self.assertAlmostEqual(mid_pix[2], 240, delta=4, msg="Center must be original content")

    def test_canvas_engine_broll_is_full_bleed(self):
        """canvas_engine broll layout must generate full-bleed cinema background without centered bordered cards."""
        from agents.canvas_engine import compose_scene
        from agents.scene_planner import Scene

        in_photo = self.tmp_dir / "photo_cand.jpg"
        Image.new("RGB", (1280, 720), (200, 50, 50)).save(in_photo)

        scene = Scene(
            index=1,
            start=0.0,
            end=3.0,
            narration="ముకేష్ టాస్క్ ప్రారంభించాడు",
            section_ids=[1],
            visual_ids=[1],
            emotion="neutral",
            banner="MUKESH TASK",
            layout="broll",
        )
        layers = compose_scene(scene, self.tmp_dir, 1080, 1920, photo_path=in_photo, force="broll")
        self.assertEqual(layers.kind, "cinema_motion")
        # In full-bleed cinema motion, layers.layers should have 0 overlays (no centered photo card!)
        self.assertEqual(len(layers.layers), 0, "Full-bleed cinema must not have floating card overlay")
        bg_im = Image.open(layers.bg)
        self.assertEqual(bg_im.size, (1080, 1920))

    def test_ocr_guard_strictly_rejects_teaser_banners_and_past_contestants(self):
        """OCR Guard must reject 'coming soon' even with '10' present, and reject past season contestants."""
        from tools.ocr_guard import check_asset_prior_seasons
        from unittest.mock import patch

        test_p = self.tmp_dir / "teaser.jpg"
        Image.new("RGB", (500, 500), (255, 255, 255)).save(test_p)

        cases = [
            ("410 | BIGG BOSS | COMING SOON", False, "coming soon"),
            ("BIGG BOSS 10 GRAND LAUNCH", False, "grand launch"),
            ("Priyanka Jain and Amar Deep Chowdary in Bigg Boss", False, "past season personality"),
            ("Amar Deep Bigg Boss Telugu", False, "past season personality"),
        ]
        for mock_txt, expected_clean, expected_substr in cases:
            with patch("tools.ocr_guard.scan_images_ocr", return_value={str(test_p): mock_txt}):
                clean, detected, reason = check_asset_prior_seasons(test_p, is_bb=True)
                self.assertEqual(clean, expected_clean, f"Failed for '{mock_txt}': got reason {reason}")
                self.assertIn(expected_substr.lower(), reason.lower())


if __name__ == "__main__":
    unittest.main()

