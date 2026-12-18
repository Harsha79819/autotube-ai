"""Tests for Pipeline Speed Optimizations (LLM failover/cooldown, SigLIP2/Vision, YouTube 16MB upload)."""

import time
import unittest
from pathlib import Path
from unittest.mock import patch


class TestPipelineSpeedOptimizations(unittest.TestCase):
    def test_01_groq_rate_limit_enables_fast_cooldown(self):
        import providers.llm as llm
        from unittest.mock import MagicMock

        llm._GROQ_EXHAUSTED_UNTIL = 0.0
        fake_resp = MagicMock(status_code=429, text="rate limit exceeded")
        with patch.dict("os.environ", {"GROQ_API_KEY": "test_key"}):
            with patch("providers.llm.requests.post", return_value=fake_resp):
                with self.assertRaises(RuntimeError):
                    llm.call_groq("hello")
        self.assertGreater(llm._GROQ_EXHAUSTED_UNTIL, time.time())
        llm._GROQ_EXHAUSTED_UNTIL = 0.0

    def test_02_image_agent_fast_siglip_and_16mb_youtube_chunks(self):
        img_src = Path("agents/image_agent.py").read_text(encoding="utf-8")
        self.assertIn("google/siglip2-base-patch16-224", img_src)
        self.assertIn("_VISION_DEAD_MODELS", img_src)
        self.assertIn("img.thumbnail((768, 768))", img_src)

        yt_src = Path("agents/youtube_agent.py").read_text(encoding="utf-8")
        self.assertIn("chunksize=16 * 1024 * 1024", yt_src)

    def test_03_env_prioritizes_gemini_before_groq_and_disables_automation(self):
        env_txt = Path(".env").read_text(encoding="utf-8")
        self.assertIn("LLM_PROVIDER_ORDER=gemini,groq", env_txt)
        self.assertIn("DAILY_AUTO_GENERATE=false", env_txt)
        self.assertIn("ENABLE_AUTO_UPLOAD=0", env_txt)

    def test_04_non_blocking_executor_shutdown_on_timeout(self):
        pipe_src = Path("pipeline.py").read_text(encoding="utf-8")
        self.assertIn("executor.shutdown(wait=not timed_out_parallel, cancel_futures=True)", pipe_src)

        img_src = Path("agents/image_agent.py").read_text(encoding="utf-8")
        self.assertIn("executor.shutdown(wait=False, cancel_futures=True)", img_src)
        self.assertIn("as_completed(futures, timeout=batch_timeout)", img_src)
        self.assertIn("cancel_active_visual_sourcing", img_src)

    def test_05_validate_visual_assets_handles_missing_file_race(self):
        import errno
        import tempfile
        from agents import news_verifier

        with tempfile.TemporaryDirectory() as td:
            tmp_assets = Path(td)
            f1 = tmp_assets / "1.jpg"
            f1.write_bytes(b"corrupt")
            orig_stat = Path.stat
            calls = {"n": 0}

            def flaky_stat(self_p, *args, **kwargs):
                if self_p == f1:
                    calls["n"] += 1
                    if calls["n"] >= 2:
                        raise FileNotFoundError(errno.ENOENT, "No such file or directory", str(f1))
                return orig_stat(self_p, *args, **kwargs)

            with patch.object(Path, "stat", flaky_stat):
                res = news_verifier.validate_visual_assets(assets_dir=tmp_assets)
            self.assertIn("valid", res)
            self.assertGreaterEqual(res["corrupt_count"], 1)


if __name__ == "__main__":
    unittest.main()
