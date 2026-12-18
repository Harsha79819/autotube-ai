#!/usr/bin/env python3
"""
tools/promo_video_harvester.py - Automated Star Maa YouTube Promo Harvester

Fetches official HD promo thumbnails and keyframes from official Star Maa,
Disney+ Hotstar Telugu, and Bigg Boss Telugu YouTube uploads.
"""

import os
import re
import json
import time
import subprocess
import threading
from pathlib import Path
from typing import List, Optional
from io import BytesIO

import requests
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
CACHE_DIR = ROOT / "data" / "cache" / "promo_frames"
CACHE_DIR.mkdir(parents=True, exist_ok=True)

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/128.0.0.0 Safari/537.36"
}


def search_youtube_promo_videos(query: str, max_results: int = 3) -> List[dict]:
    """
    Queries YouTube using yt-dlp flat playlist extraction for current Star Maa Bigg Boss 10 promos.
    """
    try:
        from data.bb10_contestants import CURRENT_WEEK
    except Exception:
        CURRENT_WEEK = 13

    clean_q = re.sub(r"[^\w\s]", " ", query).strip()
    if not clean_q:
        clean_q = f"Star Maa Bigg Boss Telugu 10 Week {CURRENT_WEEK} promo today"
    elif "star maa" not in clean_q.lower() and "bigg boss" not in clean_q.lower():
        clean_q = f"Star Maa Bigg Boss Telugu 10 {clean_q} promo"
    elif "promo" not in clean_q.lower():
        clean_q = f"{clean_q} Week {CURRENT_WEEK} promo"

    yt_query = f"ytsearch{max(max_results * 3, 12)}:{clean_q}"
    yt_dlp_bin = ROOT / ".venv" / "bin" / "yt-dlp"
    if not yt_dlp_bin.exists():
        yt_dlp_bin = Path("yt-dlp")

    cmd = [
        str(yt_dlp_bin),
        yt_query,
        "--dump-json",
        "--no-warnings",
        "--flat-playlist",
        "--default-search", "ytsearch",
    ]

    prior_block = re.compile(r"\b(?:bigg\s*boss\s*(?:telugu\s*)?[1-9]|bb\s*[1-9]|season\s*[1-9]|hindi|malayalam|tamil|kannada|marathi)\b", re.I)
    noise_block = re.compile(r"\b(?:trolls?|roasts?|reactions?|reviews?|memes?|parody|spoof|fake|voting|poll|unseen)\b|ఎర్రి|బూతు", re.I)
    official_chan_re = re.compile(r"(?:star\s*maa|jiohotstar|hotstar|disney)", re.I)

    # 0. Priority: Fetch LIVE latest promos directly from Official Star Maa YouTube RSS (always chronological newest-first!)
    rss_promos = []
    seen_ids = set()
    try:
        import xml.etree.ElementTree as ET
        rss_url = "https://www.youtube.com/feeds/videos.xml?channel_id=UCJF4y2nyCCrDKTgA7dxz1Qw"
        r = requests.get(rss_url, headers=HEADERS, timeout=6)
        if r.status_code == 200 and r.content:
            root = ET.fromstring(r.content)
            ns = {"atom": "http://www.w3.org/2005/Atom", "yt": "http://www.youtube.com/xml/schemas/2015"}
            for entry in root.findall("atom:entry", ns):
                vid = entry.findtext("yt:videoId", default="", namespaces=ns)
                title = entry.findtext("atom:title", default="", namespaces=ns)
                if not vid or not title or prior_block.search(title):
                    continue
                t_low = title.lower()
                if "bigg boss" in t_low and "promo" in t_low and not noise_block.search(title):
                    seen_ids.add(vid)
                    rss_promos.append({
                        "video_id": vid,
                        "title": title,
                        "channel": "Star Maa",
                    })
                    if len(rss_promos) >= max_results:
                        break
    except Exception as rss_err:
        print(f"Notice during Star Maa live RSS promo fetch: {rss_err}")

    if len(rss_promos) >= max_results:
        return rss_promos[:max_results]

    candidates = []
    try:
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=12,
            check=False,
        )
        for line in proc.stdout.splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                data = json.loads(line)
                vid = data.get("id")
                title = data.get("title", "")
                channel = data.get("channel", "") or data.get("uploader", "")
                is_official = bool(official_chan_re.search(channel) or official_chan_re.search(title))
                if not vid or prior_block.search(title) or not is_official:
                    continue
                day_nums = [int(d) for d in re.findall(r"\bday\s*(\d{1,3})\b", title, re.I)]
                max_day = max(day_nums) if day_nums else 0
                rank = (1000 if is_official else 0) + (max_day * 5 if max_day >= 50 else max_day)
                candidates.append((rank, {
                    "video_id": vid,
                    "title": title,
                    "channel": channel,
                }))
            except Exception:
                continue
    except Exception as e:
        print(f"Notice during yt-dlp promo search ({query[:30]}): {e}")

    candidates.sort(key=lambda item: item[0], reverse=True)
    results = list(rss_promos)
    for item in candidates:
        v_obj = item[1]
        if v_obj["video_id"] not in seen_ids:
            seen_ids.add(v_obj["video_id"])
            results.append(v_obj)
            if len(results) >= max_results:
                break
    if not results and "promo" in query.lower() and query.strip().lower() != f"star maa bigg boss telugu 10 week {CURRENT_WEEK} promo":
        return search_youtube_promo_videos(f"Star Maa Bigg Boss Telugu 10 Week {CURRENT_WEEK} promo", max_results=max_results)
    return results[:max_results]


def download_promo_thumbnail(video_id: str, prefix: str = "promo") -> Optional[Path]:
    """
    Downloads the highest-resolution available thumbnail for a YouTube video.
    """
    resolutions = [
        "maxresdefault.jpg",
        "hq720.jpg",
        "sddefault.jpg",
        "hqdefault.jpg",
    ]

    out_path = CACHE_DIR / f"{prefix}_{video_id}.jpg"
    if out_path.exists() and out_path.stat().st_size > 10000:
        return out_path

    for res in resolutions:
        url = f"https://i.ytimg.com/vi/{video_id}/{res}"
        try:
            r = requests.get(url, headers=HEADERS, timeout=6)
            if r.status_code == 200 and len(r.content) > 10000:
                with Image.open(BytesIO(r.content)) as im:
                    w, h = im.size
                    if w >= 480 and h >= 360:
                        im.convert("RGB").save(out_path, "JPEG", quality=92)
                        return out_path
        except Exception:
            continue

    return None


KEYFRAME_CACHE_DIR = ROOT / "data" / "cache" / "keyframes"
KEYFRAME_CACHE_DIR.mkdir(parents=True, exist_ok=True)
_KEYFRAME_HARVEST_CACHE = {}
_KEYFRAME_HARVEST_LOCK = threading.Lock()


def _extract_youtube_video_id(url_or_id: str) -> Optional[str]:
    """Extract 11-char YouTube video ID from full URL, shorts link, or bare ID."""
    val = str(url_or_id or "").strip()
    if not val:
        return None
    if re.fullmatch(r"[A-Za-z0-9_-]{11}", val):
        return val
    m = re.search(r"(?:v=|youtu\.be/|shorts/|embed/)([A-Za-z0-9_-]{11})", val)
    return m.group(1) if m else None


def search_youtube_trailers_or_promos(query: str, is_bb: bool = False, max_results: int = 3) -> List[dict]:
    """
    Universal YouTube video search for BOTH Bigg Boss promos (is_bb=True) and
    Tollywood trailers / tech launch promos / explainers (is_bb=False).
    """
    if is_bb:
        return search_youtube_promo_videos(query, max_results=max_results)

    clean_q = re.sub(r"[^\w\s\-]", " ", str(query or "")).strip()
    if not clean_q:
        return []
    is_movie_q = any(m in clean_q.lower() for m in ("movie", "cinema", "tollywood", "film", "teaser", "trailer"))
    if is_movie_q and not any(k in clean_q.lower() for k in ("trailer", "teaser", "promo", "official", "review", "launch")):
        clean_q = f"{clean_q} official trailer OR teaser"

    yt_query = f"ytsearch{max(max_results * 2, 5)}:{clean_q}"
    yt_dlp_bin = ROOT / ".venv" / "bin" / "yt-dlp"
    if not yt_dlp_bin.exists():
        yt_dlp_bin = Path("yt-dlp")

    cmd = [
        str(yt_dlp_bin),
        yt_query,
        "--dump-json",
        "--no-warnings",
        "--flat-playlist",
        "--default-search", "ytsearch",
    ]
    results = []
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=12, check=False)
        if proc.returncode == 0 and proc.stdout:
            for line in proc.stdout.splitlines():
                line = line.strip()
                if not line:
                    continue
                try:
                    data = json.loads(line)
                    vid = data.get("id")
                    title = data.get("title", "")
                    channel = data.get("channel", "") or data.get("uploader", "")
                    if vid:
                        results.append({"video_id": vid, "title": title, "channel": channel})
                        if len(results) >= max_results:
                            break
                except Exception:
                    continue
    except Exception as e:
        print(f"Notice during trailer/promo search ({query[:30]}): {e}")
    return results


def extract_keyframes_from_video_file(
    video_path: Path,
    max_frames: int = 12,
    interval_sec: float = 2.5,
    prefix: str = "kf",
    crop_bottom_pct: float = 0.08,
    out_dir: Optional[Path] = None,
) -> List[Path]:
    """
    Extracts clean, deduplicated HD keyframes from a local video file using FFmpeg.
    Crops bottom ticker/watermark bands and discards near-identical consecutive frames.
    """
    v_p = Path(video_path)
    if not v_p.exists() or v_p.stat().st_size < 1024:
        return []

    target_dir = Path(out_dir) if out_dir else KEYFRAME_CACHE_DIR
    target_dir.mkdir(parents=True, exist_ok=True)
    existing = sorted(target_dir.glob(f"{prefix}_*.jpg"))
    if len(existing) >= max_frames:
        return existing[:max_frames]

    raw_pattern = str(target_dir / f"{prefix}_raw_%03d.jpg")
    crop_ratio = max(0.75, min(1.0, 1.0 - float(crop_bottom_pct)))
    vf = f"fps=1/{max(1.0, float(interval_sec)):.2f},crop=iw:ih*{crop_ratio:.3f}:0:0,scale=1280:-2"
    cmd = [
        "ffmpeg", "-y", "-i", str(v_p),
        "-vf", vf,
        "-frames:v", str(max(max_frames * 2, 16)),
        "-q:v", "3",
        raw_pattern,
    ]
    try:
        subprocess.run(cmd, capture_output=True, text=True, timeout=45, check=False)
    except Exception as ff_err:
        print(f"⚠️ Keyframe FFmpeg extraction notice: {ff_err}")
        return []

    raw_frames = sorted(target_dir.glob(f"{prefix}_raw_*.jpg"))
    kept = []
    prev_sig = None
    for idx, rf in enumerate(raw_frames, start=1):
        try:
            with Image.open(rf) as im:
                rgb = im.convert("RGB")
                w, h = rgb.size
                if w < 480 or h < 270:
                    rf.unlink(missing_ok=True)
                    continue
                # Fast perceptual 8x8 RGB signature to drop near-identical frames or black fades
                tiny_rgb = list(rgb.resize((8, 8)).getdata())
                avg_luma = sum((r + g + b) / 3.0 for r, g, b in tiny_rgb) / len(tiny_rgb)
                if avg_luma < 14 or avg_luma > 245:
                    rf.unlink(missing_ok=True)
                    continue
                if prev_sig is not None:
                    diff = sum(
                        (abs(a[0] - b[0]) + abs(a[1] - b[1]) + abs(a[2] - b[2])) / 3.0
                        for a, b in zip(tiny_rgb, prev_sig)
                    ) / len(tiny_rgb)
                    if diff < 6.0:
                        rf.unlink(missing_ok=True)
                        continue
                prev_sig = tiny_rgb
                final_p = target_dir / f"{prefix}_{len(kept)+1:02d}.jpg"
                rgb.save(final_p, "JPEG", quality=92)
                kept.append(final_p)
            rf.unlink(missing_ok=True)
            if len(kept) >= max_frames:
                break
        except Exception:
            rf.unlink(missing_ok=True)
            continue

    for leftover in target_dir.glob(f"{prefix}_raw_*.jpg"):
        leftover.unlink(missing_ok=True)
    return kept


def extract_keyframes_from_youtube_video(
    video_url_or_id: str,
    max_frames: int = 12,
    interval_sec: float = 2.5,
    prefix: Optional[str] = None,
    crop_bottom_pct: float = 0.08,
    out_dir: Optional[Path] = None,
) -> List[Path]:
    """
    Downloads the active first ~65s segment of a YouTube promo/trailer via yt-dlp
    and extracts clean HD keyframes. Caches by video ID so repeated calls are instant.
    """
    vid = _extract_youtube_video_id(video_url_or_id)
    if not vid:
        return []

    eff_prefix = prefix or f"yt_{vid}"
    target_dir = Path(out_dir) if out_dir else KEYFRAME_CACHE_DIR
    target_dir.mkdir(parents=True, exist_ok=True)
    cached = sorted(target_dir.glob(f"{eff_prefix}_*.jpg"))
    if len(cached) >= min(4, max_frames):
        return cached[:max_frames]

    clip_mp4 = target_dir / f"{eff_prefix}_seg.mp4"
    if not clip_mp4.exists() or clip_mp4.stat().st_size < 20000:
        yt_dlp_bin = ROOT / ".venv" / "bin" / "yt-dlp"
        if not yt_dlp_bin.exists():
            yt_dlp_bin = Path("yt-dlp")
        yt_url = f"https://www.youtube.com/watch?v={vid}"
        cmd = [
            str(yt_dlp_bin),
            "--no-warnings", "--quiet",
            "--no-playlist",
            "--max-filesize", "35M",
            "-f", "bv*[height<=480][ext=mp4]/bv*[height<=720][ext=mp4]/bv*[height<=720]/b[height<=720]/best",
            "-o", str(clip_mp4),
            yt_url,
        ]
        try:
            subprocess.run(cmd, capture_output=True, text=True, timeout=65, check=False)
        except Exception as dl_err:
            print(f"⚠️ Keyframe yt-dlp notice ({vid}): {dl_err}")

    if clip_mp4.exists() and clip_mp4.stat().st_size >= 20000:
        frames = extract_keyframes_from_video_file(
            clip_mp4,
            max_frames=max_frames,
            interval_sec=interval_sec,
            prefix=eff_prefix,
            crop_bottom_pct=crop_bottom_pct,
            out_dir=target_dir,
        )
        clip_mp4.unlink(missing_ok=True)
        if frames:
            return frames
    clip_mp4.unlink(missing_ok=True)
    return []


def harvest_trailer_and_promo_keyframes(
    query_or_url: str,
    max_frames: int = 16,
    is_bb: bool = False,
    interval_sec: float = 2.5,
) -> List[Path]:
    """
    Universal Trailer & Promo Keyframe Extractor:
    Accepts either a direct YouTube URL/video ID or a search query (BB10 promos OR
    Tollywood movie trailers/teasers/tech launches) and extracts up to max_frames
    real HD action keyframes, falling back safely to HD thumbnails if video download fails.
    """
    cache_key = f"{is_bb}|{max_frames}|{query_or_url.strip().lower()}"
    with _KEYFRAME_HARVEST_LOCK:
        if cache_key in _KEYFRAME_HARVEST_CACHE:
            valid = [p for p in _KEYFRAME_HARVEST_CACHE[cache_key] if p.exists()]
            if valid:
                return valid

        collected: List[Path] = []
        direct_vid = _extract_youtube_video_id(query_or_url)
        if direct_vid:
            collected.extend(
                extract_keyframes_from_youtube_video(
                    direct_vid, max_frames=max_frames, interval_sec=interval_sec
                )
            )
            if not collected:
                thumb = download_promo_thumbnail(direct_vid, prefix="ytthumb")
                if thumb:
                    collected.append(thumb)
        else:
            videos = search_youtube_trailers_or_promos(query_or_url, is_bb=is_bb, max_results=2)
            per_vid = max(4, (max_frames + max(1, len(videos)) - 1) // max(1, len(videos)))
            for v in videos:
                vid = v.get("video_id")
                if not vid:
                    continue
                kfs = extract_keyframes_from_youtube_video(vid, max_frames=per_vid, interval_sec=interval_sec)
                if kfs:
                    collected.extend(kfs)
                else:
                    thumb = download_promo_thumbnail(vid, prefix="starmaa" if is_bb else "trailer")
                    if thumb:
                        collected.append(thumb)
                if len(collected) >= max_frames:
                    break

        res = collected[:max_frames]
        if res:
            _KEYFRAME_HARVEST_CACHE[cache_key] = res
        return res


def harvest_promo_visuals(query: str, max_results: int = 3) -> List[Path]:
    """
    Searches YouTube for Star Maa / Bigg Boss promos matching query and downloads HD thumbnails.
    Returns list of local Path objects.
    """
    videos = search_youtube_promo_videos(query, max_results=max_results)
    harvested = []
    for v in videos:
        vid = v["video_id"]
        p = download_promo_thumbnail(vid, prefix="starmaa")
        if p and p.exists() and p.stat().st_size > 5000:
            harvested.append(p)
            if len(harvested) >= max_results:
                break

    return harvested


if __name__ == "__main__":
    import sys
    test_q = sys.argv[1] if len(sys.argv) > 1 else "Bigg Boss Telugu 10 Day 48 promo"
    print(f"Testing Promo Video Harvester with: '{test_q}'...")
    res = harvest_promo_visuals(test_q, max_results=3)
    print(f"Harvested {len(res)} promo visuals:")
    for p in res:
        print(f"  • {p} ({p.stat().st_size // 1024} KB)")
