"""Tests for Universal Trailer/Promo Keyframe Extractor & 16:9 VS/Comparison Cards."""

import subprocess
import tempfile
import unittest
from pathlib import Path
from PIL import Image


class TestTrailerKeyframesAndComparisonCards(unittest.TestCase):
    def test_01_youtube_id_extraction(self):
        from tools.promo_video_harvester import _extract_youtube_video_id

        self.assertEqual(_extract_youtube_video_id("https://www.youtube.com/watch?v=dQw4w9WgXcQ"), "dQw4w9WgXcQ")
        self.assertEqual(_extract_youtube_video_id("https://youtu.be/dQw4w9WgXcQ?t=10"), "dQw4w9WgXcQ")
        self.assertEqual(_extract_youtube_video_id("https://www.youtube.com/shorts/aSA39-dP80M"), "aSA39-dP80M")
        self.assertEqual(_extract_youtube_video_id("aSA39-dP80M"), "aSA39-dP80M")
        self.assertIsNone(_extract_youtube_video_id("not a link"))

    def test_02_extract_keyframes_from_video_file_deduplicates_and_crops(self):
        from tools.promo_video_harvester import extract_keyframes_from_video_file

        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            vid = tmp / "sample_trailer.mp4"
            out_dir = tmp / "frames"
            # Build 6s video with 3 distinct visual color bands changing every 2s
            subprocess.run(
                [
                    "ffmpeg", "-y",
                    "-f", "lavfi", "-i", "color=c=#1e40af:s=1280x720:d=2.0",
                    "-f", "lavfi", "-i", "color=c=#b91c1c:s=1280x720:d=2.0",
                    "-f", "lavfi", "-i", "color=c=#047857:s=1280x720:d=2.0",
                    "-filter_complex", "[0:v][1:v][2:v]concat=n=3:v=1:a=0[v]",
                    "-map", "[v]", "-pix_fmt", "yuv420p", "-r", "15", str(vid),
                ],
                capture_output=True,
                check=True,
            )
            frames = extract_keyframes_from_video_file(
                vid,
                max_frames=6,
                interval_sec=1.5,
                prefix="testkf",
                crop_bottom_pct=0.10,
                out_dir=out_dir,
            )
            self.assertGreaterEqual(len(frames), 2, "Should extract distinct non-duplicate keyframes")
            with Image.open(frames[0]) as im:
                w, h = im.size
                self.assertEqual(w, 1280)
                self.assertLess(h, 720, "Bottom watermark crop should reduce height")

    def test_03_render_comparison_card_telugu_and_tech(self):
        from agents.typography_card import render_comparison_card

        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            p1 = tmp / "left.jpg"
            p2 = tmp / "right.jpg"
            Image.new("RGB", (600, 600), color=(30, 80, 140)).save(p1, "JPEG")
            Image.new("RGB", (600, 600), color=(140, 40, 60)).save(p2, "JPEG")

            out_bb = tmp / "bb_voting_vs.jpg"
            ok1 = render_comparison_card(
                left_title="త్రిగుణ్",
                right_title="దేబ్జాని",
                output_path=str(out_bb),
                header_title="WEEK 13 VOTING TRENDS",
                left_points=["మాస్ సపోర్ట్ పీక్స్", "టాస్క్ పర్ఫార్మెన్స్"],
                right_points=["ఫైనల్ కెప్టెన్సీ", "హౌస్ స్ట్రాటజీ"],
                left_pct=58,
                right_pct=42,
                left_image_path=str(p1),
                right_image_path=str(p2),
                topic_category="entertainment",
            )
            self.assertTrue(ok1)
            self.assertTrue(out_bb.exists())
            with Image.open(out_bb) as im:
                self.assertEqual(im.size, (1920, 1080))

            out_tech = tmp / "tech_specs_vs.jpg"
            ok2 = render_comparison_card(
                left_title="iPhone 17 Pro",
                right_title="OnePlus 15",
                output_path=str(out_tech),
                header_title="FLAGSHIP SPECS COMPARISON",
                left_points=["48MP Triple OIS", "A19 Pro Chip"],
                right_points=["6000mAh Battery", "100W Fast Charge"],
                topic_category="tech",
            )
            self.assertTrue(ok2)
            with Image.open(out_tech) as im:
                self.assertEqual(im.size, (1920, 1080))

    def test_04_prepare_longform_subshot_triggers_vs_card(self):
        from agents.video_agent import prepare_longform_subshot_visual

        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            img1 = tmp / "a.jpg"
            img2 = tmp / "b.jpg"
            Image.new("RGB", (1920, 1080), color=(40, 60, 100)).save(img1, "JPEG")
            Image.new("RGB", (1920, 1080), color=(110, 40, 60)).save(img2, "JPEG")

            out_p, used_broll = prepare_longform_subshot_visual(
                base_image_path=img1,
                narration="ఓటింగ్ ట్రెండ్స్ చూస్తే Thrigun vs Debjani పోటీలో 62% మరియు 38% ఓట్లు వచ్చాయి.",
                section_num=888,
                sub_idx=1,
                all_images=[img1, img2],
                category="entertainment",
                broll_budget_left=0,
            )
            self.assertFalse(used_broll)
            self.assertTrue(out_p.exists())
            self.assertIn("vs_sec888_sub1", out_p.name)
            with Image.open(out_p) as im:
                self.assertEqual(im.size, (1920, 1080))
            out_p.unlink(missing_ok=True)


if __name__ == "__main__":
    unittest.main()
