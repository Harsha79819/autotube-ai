"""YouTube + Google Research Harvester & Anti-Copy Visual Modifier for Non-BB Topics.

Fetches top YouTube video transcripts/descriptions + Google/DDG web context for any
non-Bigg-Boss topic (Tech, AI, Viral, Facts, History, Cinema) so script_agent can
rewrite the facts in 100% original Telugu style, and modifies sourced YouTube/Google
images (edge crop, metadata strip, editorial color/contrast grade) to avoid raw reuse.
"""

from __future__ import annotations

import json
import re
import subprocess
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Optional

from PIL import Image, ImageEnhance, ImageOps

ROOT = Path(__file__).resolve().parent.parent


def _get_yt_dlp_bin() -> str:
    venv_bin = ROOT / ".venv" / "bin" / "yt-dlp"
    return str(venv_bin) if venv_bin.exists() else "yt-dlp"


def _parse_vtt_to_text(vtt_path: Path, max_chars: int = 1800) -> str:
    """Extract clean, deduplicated spoken lines from a .vtt subtitle file."""
    try:
        raw = vtt_path.read_text(encoding="utf-8", errors="ignore")
    except Exception:
        return ""

    lines: List[str] = []
    seen = set()
    for line in raw.splitlines():
        s = line.strip()
        if (
            not s
            or s.startswith("WEBVTT")
            or s.startswith("Kind:")
            or s.startswith("Language:")
            or "-->" in s
            or s.isdigit()
        ):
            continue
        # Strip inline VTT tags like <00:00:01.200><c>word</c>
        s = re.sub(r"<[^>]+>", "", s).strip()
        s = re.sub(r"\s+", " ", s)
        if len(s) < 4:
            continue
        norm = s.lower()
        if norm not in seen:
            seen.add(norm)
            lines.append(s)

    joined = " ".join(lines)
    if len(joined) > max_chars:
        joined = joined[:max_chars].rsplit(" ", 1)[0] + "..."
    return joined


def modify_visual_for_originality(
    image_path: Path,
    crop_margin_pct: float = 0.06,
    contrast: float = 1.08,
    color: float = 1.10,
    sharpness: float = 1.08,
) -> Path:
    """Transform a sourced YouTube/Google image in-place so it is visually distinct & metadata-free.

    - Strips all EXIF/ICC/metadata by saving a fresh RGB JPEG.
    - Trims outer edges (default 6% per side) to drop channel bugs/watermarks and alter framing.
    - Applies subtle editorial contrast, color, and sharpness grading.
    - Never mirrors horizontally so embedded text/charts/logos remain readable.
    """
    p = Path(image_path)
    if not p.exists() or p.stat().st_size == 0:
        return p

    with Image.open(p) as img:
        img = ImageOps.exif_transpose(img).convert("RGB")
        w, h = img.size
        if w >= 200 and h >= 200 and 0.0 < crop_margin_pct < 0.20:
            dx = int(w * crop_margin_pct)
            dy = int(h * crop_margin_pct)
            if (w - 2 * dx) >= 120 and (h - 2 * dy) >= 120:
                img = img.crop((dx, dy, w - dx, h - dy))

        img = ImageEnhance.Contrast(img).enhance(contrast)
        img = ImageEnhance.Color(img).enhance(color)
        img = ImageEnhance.Sharpness(img).enhance(sharpness)

        # Save fresh RGB JPEG without EXIF metadata
        out_path = p if p.suffix.lower() in (".jpg", ".jpeg") else p.with_suffix(".jpg")
        img.save(out_path, format="JPEG", quality=92, optimize=True)
        return out_path


def fetch_youtube_topic_research(
    topic: str,
    max_videos: int = 3,
    timeout_sec: int = 18,
) -> Dict[str, Any]:
    """Search YouTube for a non-BB topic and extract titles, descriptions & auto-subtitles.

    Returns:
        {
            "topic": str,
            "videos": [{"id": str, "title": str, "channel": str, "transcript": str, "description": str}],
            "research_summary": str,
        }
    """
    clean_topic = (topic or "").strip()
    if not clean_topic:
        return {"topic": topic, "videos": [], "research_summary": ""}

    yt_dlp = _get_yt_dlp_bin()
    videos: List[Dict[str, Any]] = []

    with tempfile.TemporaryDirectory(prefix="yt_research_") as tmpdir:
        tmp_path = Path(tmpdir)
        cmd = [
            yt_dlp,
            f"ytsearch{max_videos}:{clean_topic}",
            "--skip-download",
            "--write-auto-sub",
            "--write-sub",
            "--sub-lang", "en,te",
            "--sub-format", "vtt",
            "--write-info-json",
            "--no-playlist",
            "--quiet",
            "--no-warnings",
            "-o", str(tmp_path / "%(id)s.%(ext)s"),
        ]
        try:
            subprocess.run(cmd, capture_output=True, text=True, timeout=timeout_sec)
        except Exception as e:
            print(f"⚠️ [YouTube Research] yt-dlp timeout/notice for '{clean_topic[:40]}': {e}")

        for info_file in sorted(tmp_path.glob("*.info.json"))[:max_videos]:
            try:
                info = json.loads(info_file.read_text(encoding="utf-8", errors="ignore"))
            except Exception:
                continue
            vid = str(info.get("id") or "").strip()
            title = str(info.get("title") or "").strip()
            channel = str(info.get("channel") or info.get("uploader") or "").strip()
            desc = re.sub(r"\s+", " ", str(info.get("description") or "")).strip()[:400]

            transcript = ""
            for vtt_file in sorted(tmp_path.glob(f"{vid}*.vtt")):
                transcript = _parse_vtt_to_text(vtt_file, max_chars=1200)
                if transcript:
                    break

            if title or transcript or desc:
                videos.append({
                    "id": vid,
                    "title": title,
                    "channel": channel,
                    "description": desc,
                    "transcript": transcript,
                })

    summary_parts: List[str] = []
    for idx, v in enumerate(videos, 1):
        block = f"[YouTube Source {idx}] {v['title']}"
        if v.get("channel"):
            block += f" (by {v['channel']})"
        if v.get("transcript"):
            block += f"\nKey spoken points: {v['transcript'][:700]}"
        elif v.get("description"):
            block += f"\nSummary: {v['description'][:350]}"
        summary_parts.append(block)

    # Also pull concise Google/DuckDuckGo web snippets if available
    try:
        from duckduckgo_search import DDGS
        with DDGS() as ddgs:
            web_hits = list(ddgs.text(clean_topic, max_results=3))
        for w_idx, hit in enumerate(web_hits, 1):
            snippet = str(hit.get("body") or "").strip()
            w_title = str(hit.get("title") or "").strip()
            if snippet:
                summary_parts.append(f"[Web/Google Source {w_idx}] {w_title}: {snippet[:350]}")
    except Exception:
        pass

    return {
        "topic": clean_topic,
        "videos": videos,
        "research_summary": "\n\n".join(summary_parts)[:3200],
    }
