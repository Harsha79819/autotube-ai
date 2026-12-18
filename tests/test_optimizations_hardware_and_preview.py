import sys
import unittest
from pathlib import Path

from utils.hardware_encoder import (
    detect_best_h264_encoder,
    get_best_h264_encoder_args,
)


class TestHardwareAndPreviewOptimizations(unittest.TestCase):
    def test_01_mac_hardware_encoder_detection(self):
        enc = detect_best_h264_encoder()
        if sys.platform == "darwin":
            self.assertEqual(enc, "h264_videotoolbox")
        else:
            self.assertIn(enc, ["libx264", "h264_nvenc"])

    def test_02_hardware_encoder_args_structure(self):
        args = get_best_h264_encoder_args(bitrate="6000k")
        self.assertIn("-c:v", args)
        if sys.platform == "darwin":
            self.assertIn("h264_videotoolbox", args)
            self.assertIn("6000k", args)
            self.assertNotIn("-preset", args)  # Must NOT have x264 presets
            self.assertNotIn("-crf", args)     # Must NOT have x264 crf

    def test_03_voice_audio_samples_present_and_valid(self):
        shruti_sample = Path("assets/audio/samples/sample_shruti.mp3")
        mohan_sample = Path("assets/audio/samples/sample_mohan.mp3")
        adam_sample = Path("assets/audio/samples/sample_adam.mp3")

        self.assertTrue(shruti_sample.exists(), "sample_shruti.mp3 must exist")
        self.assertTrue(mohan_sample.exists(), "sample_mohan.mp3 must exist")
        self.assertTrue(adam_sample.exists(), "sample_adam.mp3 must exist")

        self.assertGreater(shruti_sample.stat().st_size, 10000, "Shruti audio sample must be > 10KB")
        self.assertGreater(mohan_sample.stat().st_size, 10000, "Mohan audio sample must be > 10KB")
        self.assertGreater(adam_sample.stat().st_size, 10000, "Adam audio sample must be > 10KB")

    def test_04_hook_engine_short_and_vertical_trigger(self):
        from config.format_profiles import get_format_profile

        p_30s = get_format_profile("30-50s")
        p_60s = get_format_profile("60-90s")
        p_120s = get_format_profile("120-150s")

        # Verify target seconds are <= 150 for shorts/reels
        self.assertLessEqual(p_30s.target_seconds, 150)
        self.assertLessEqual(p_60s.target_seconds, 150)
        self.assertLessEqual(p_120s.target_seconds, 150)

        # Hook trigger condition logic
        for p in [p_30s, p_60s, p_120s]:
            is_shorts = (p.format_type == "short") or (getattr(p, "target_seconds", 0) <= 150)
            self.assertTrue(is_shorts, f"Profile format_type={p.format_type} target_seconds={p.target_seconds} must trigger virality hook engine")


if __name__ == "__main__":
    unittest.main()
