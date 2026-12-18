"""Tests for 16:9 Long-Form Engagement Upgrades & Workspace Cleaner Audio Protection."""

import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from PIL import Image


class TestLongformEngagementUpgrades(unittest.TestCase):
    def test_01_workspace_cleaner_protects_audio_samples(self):
        from unittest.mock import patch
        from tools import workspace_cleaner

        self.assertIn("audio", workspace_cleaner.PROTECTED_ASSET_SUBDIRS)
        with tempfile.TemporaryDirectory() as td:
            tmp_assets = Path(td)
            audio_dir = tmp_assets / "audio" / "samples"
            audio_dir.mkdir(parents=True, exist_ok=True)
            sample = audio_dir / "sample_shruti.mp3"
            sample.write_bytes(b"mp3data")
            loose_jpg = tmp_assets / "1.jpg"
            loose_jpg.write_bytes(b"loose")

            with patch.object(workspace_cleaner, "ASSETS_DIR", tmp_assets):
                workspace_cleaner.purge_scraped_assets()

            self.assertTrue(sample.exists(), "purge_scraped_assets must preserve audio/samples")
            self.assertFalse(loose_jpg.exists(), "purge_scraped_assets should clean loose scraped files")

    def test_02_compose_lower_third_visual_16_9(self):
        from agents.video_agent import compose_lower_third_visual

        with tempfile.TemporaryDirectory() as tmpdir:
            src = Path(tmpdir) / "doc_scene.jpg"
            Image.new("RGB", (1920, 1080), color=(45, 75, 110)).save(src, "JPEG")
            out = compose_lower_third_visual(
                src,
                headline="అసలు నిజం బయటపడింది",
                category="history",
                target_width=1920,
                target_height=1080,
            )
            self.assertTrue(out.exists())
            self.assertNotEqual(out.resolve(), src.resolve())
            with Image.open(out) as im:
                self.assertEqual(im.size, (1920, 1080))
            out.unlink(missing_ok=True)

    def test_03_prepare_longform_subshot_visual_stat_card_and_detail_crop(self):
        from agents.video_agent import prepare_longform_subshot_visual

        with tempfile.TemporaryDirectory() as tmpdir:
            src = Path(tmpdir) / "scene_base.jpg"
            Image.new("RGB", (1920, 1080), color=(90, 40, 30)).save(src, "JPEG")

            # Sub-shot 1 with numeric milestone -> 16:9 Stat Typography Card
            stat_out, b1 = prepare_longform_subshot_visual(
                base_image_path=src,
                narration="ఈ ప్రాజెక్ట్ మొత్తం 24,269 కోట్ల రూపాయల బడ్జెట్ తో 76 కిలోమీటర్ల మేర నిర్మించారు.",
                section_num=991,
                sub_idx=1,
                all_images=[src],
                category="tech",
                broll_budget_left=0,
            )
            self.assertFalse(b1)
            self.assertTrue(stat_out.exists())
            self.assertIn("stat_sec991_sub1", stat_out.name)
            with Image.open(stat_out) as im:
                self.assertEqual(im.size, (1920, 1080))
            stat_out.unlink(missing_ok=True)

            # Sub-shot 1 without numbers -> Distinct detail-crop framing
            crop_out, b2 = prepare_longform_subshot_visual(
                base_image_path=src,
                narration="ఈ ప్రాంతంలోని చరిత్ర చాలా ఆసక్తికరంగా ఉంటుంది.",
                section_num=992,
                sub_idx=1,
                all_images=[src],
                category="history",
                broll_budget_left=0,
            )
            self.assertFalse(b2)
            self.assertTrue(crop_out.exists())
            self.assertNotEqual(crop_out.resolve(), src.resolve())
            with Image.open(crop_out) as im:
                self.assertEqual(im.size, (1920, 1080))
            crop_out.unlink(missing_ok=True)

    def test_04_overlay_subtle_chapter_sfx(self):
        from audio_mixer import overlay_subtle_chapter_sfx

        with tempfile.TemporaryDirectory() as tmpdir:
            wav_path = Path(tmpdir) / "test_mix.wav"
            subprocess.run(
                [
                    "ffmpeg", "-y", "-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo",
                    "-t", "18.0", str(wav_path),
                ],
                capture_output=True,
                check=True,
            )
            chapters = [
                {"chapter": 1, "title": "Intro", "start_time": 0.0},
                {"chapter": 2, "title": "Twist", "start_time": 6.5},
                {"chapter": 3, "title": "Climax", "start_time": 13.0},
            ]
            ok = overlay_subtle_chapter_sfx(str(wav_path), chapters_data=chapters, voice_duration=18.0)
            self.assertTrue(ok)
            self.assertTrue(wav_path.exists())
            self.assertGreater(wav_path.stat().st_size, 1024)

    def test_05_longform_rehook_and_open_loop_rules(self):
        from agents.hook_retention_optimizer import optimize_script_for_retention

        long_lines = "\n".join([
            "గోల్కొండ కోట వెనుక ఎవరికీ తెలియని ఒక పెద్ద రహస్యం దాగి ఉంది.",
            "ఈ కోటను వందల ఏళ్ల క్రితం నిర్మించారు.",
            "ఇక్కడి రాతి గోడల్లో అద్భుతమైన అకౌస్టిక్ ఇంజనీరింగ్ ఉంది.",
            "ప్రధాన ద్వారం దగ్గర చప్పట్లు కొడితే కోట పైభాగంలో స్పష్టంగా వినిపిస్తుంది.",
            "ఇదే టెక్నాలజీ రాజులకు శత్రువుల నుంచి రక్షణ కల్పించింది.",
            "నేటి ఆధునిక ఆర్కిటెక్టులు కూడా దీనిని చూసి ఆశ్చర్యపోతున్నారు.",
        ])
        res = optimize_script_for_retention(
            long_lines,
            topic="Golconda Fort Mystery",
            aspect_ratio="16:9",
            target_duration="6-9m",
        )
        self.assertFalse(res["is_short"])
        self.assertTrue(res["rehook_inserted"])
        self.assertIn("ట్విస్ట్", res["optimized_script"])

        script_agent_src = Path("agents/script_agent.py").read_text(encoding="utf-8")
        self.assertIn("OPEN LOOP", script_agent_src)
        self.assertIn("60-SECOND PATTERN-INTERRUPT RE-HOOKS", script_agent_src)


if __name__ == "__main__":
    unittest.main()
