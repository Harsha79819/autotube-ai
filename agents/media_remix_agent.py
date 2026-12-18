"""
Smart Media Remix Agent
Handles mixed/partial user-uploaded media (videos, images, voice audio, background music),
removes corner/edge watermarks & other-channel text, and analyzes media via OCR/audio
to generate an original Telugu script & topic even when the user provides no text.
"""

import os
import re
import shutil
import subprocess
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

VIDEO_EXTS = {".mp4", ".mov", ".m4v", ".avi", ".mkv", ".webm"}
IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp", ".bmp"}
AUDIO_EXTS = {".mp3", ".wav", ".m4a", ".aac", ".ogg", ".flac"}
MUSIC_HINTS = ("bgm", "music", "beat", "song", "track", "instrumental", "loop", "soundtrack")


def classify_uploaded_media(media_paths: List[str]) -> Dict[str, List[Path]]:
    """Classify mixed uploaded files into videos, images, voice_audios, and music."""
    grouped: Dict[str, List[Path]] = {
        "videos": [],
        "images": [],
        "audios": [],
        "music": [],
    }
    for raw in media_paths or []:
        p = Path(raw)
        if not p.exists() or not p.is_file():
            continue
        ext = p.suffix.lower()
        name_low = p.stem.lower()
        if ext in VIDEO_EXTS:
            grouped["videos"].append(p)
        elif ext in IMAGE_EXTS:
            grouped["images"].append(p)
        elif ext in AUDIO_EXTS:
            if any(h in name_low for h in MUSIC_HINTS):
                grouped["music"].append(p)
            else:
                grouped["audios"].append(p)
    return grouped


def _probe_video_dims(video_path: Path) -> Tuple[int, int]:
    try:
        out = subprocess.check_output(
            [
                "ffprobe", "-v", "error", "-select_streams", "v:0",
                "-show_entries", "stream=width,height", "-of", "csv=p=0:s=x",
                str(video_path),
            ],
            text=True,
            timeout=10,
        ).strip()
        w_s, h_s = out.split("x")
        return int(w_s), int(h_s)
    except Exception:
        return 1280, 720


def clean_video_watermarks_and_text(
    video_path: Path,
    output_path: Path,
    aspect_ratio: str = "9:16",
    remove_watermarks: bool = True,
) -> Path:
    """
    Cleans corner/edge watermarks and other-channel text banners from an uploaded video
    using smart edge-crop + corner delogo/blur and normalizes to target aspect ratio
    with cool-mode FFmpeg (-threads 2).
    """
    output_path.parent.mkdir(parents=True, exist_ok=True)
    if not remove_watermarks:
        shutil.copy2(video_path, output_path)
        return output_path

    w, h = _probe_video_dims(video_path)
    target_w, target_h = (1080, 1920) if aspect_ratio == "9:16" else (1920, 1080)

    # Smart 7% edge trim removes corner logos & top/bottom channel tickers
    vf_parts = ["crop=iw*0.86:ih*0.86:iw*0.07:ih*0.07"]

    # Check middle frame with OCR to see if residual corner text/logo remains
    sample_jpg = output_path.with_suffix(".sample.jpg")
    has_corner_text = False
    try:
        subprocess.run(
            ["ffmpeg", "-y", "-ss", "00:00:01", "-i", str(video_path), "-frames:v", "1", str(sample_jpg)],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=15,
        )
        if sample_jpg.exists():
            from tools.ocr_guard import scan_images_ocr
            ocr_map = scan_images_ocr([sample_jpg])
            txt = (ocr_map.get(str(sample_jpg)) or "").lower()
            if txt and (
                re.search(r"@[\w.]+|\b(?:www\.|\.com|\.in|subscribe|follow|channel)\b", txt)
                or len(txt.split()) >= 2
            ):
                has_corner_text = True
    except Exception:
        pass
    finally:
        sample_jpg.unlink(missing_ok=True)

    if has_corner_text and w >= 320 and h >= 240:
        # Apply gentle delogo on top-right corner of cropped frame (common channel logo spot)
        vf_parts.append("delogo=x=iw*0.72:y=ih*0.02:w=iw*0.25:h=ih*0.12")

    vf_parts.append(
        f"scale={target_w}:{target_h}:force_original_aspect_ratio=decrease,"
        f"pad={target_w}:{target_h}:(ow-iw)/2:(oh-ih)/2:color=black"
    )
    vf_chain = ",".join(vf_parts)

    from utils.hardware_encoder import get_best_h264_encoder_args
    enc_args = get_best_h264_encoder_args(bitrate="5000k", preset="fast", crf="20")
    cmd = [
        "ffmpeg", "-y", "-i", str(video_path),
        "-threads", "2",
        "-vf", vf_chain,
        *enc_args,
        "-an",  # Strip foreign channel audio/narration so user/Shruti audio replaces it cleanly
        str(output_path),
    ]
    proc = subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=180)
    if proc.returncode == 0 and output_path.exists() and output_path.stat().st_size > 5000:
        return output_path

    shutil.copy2(video_path, output_path)
    return output_path


def clean_image_watermarks(
    image_path: Path,
    output_path: Path,
    aspect_ratio: str = "9:16",
    remove_watermarks: bool = True,
) -> Path:
    """Cleans corner/edge watermarks from an uploaded image and fits target aspect ratio."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(image_path, output_path)
    if remove_watermarks:
        try:
            from providers.image import clean_and_crop_image
            clean_and_crop_image(output_path, aspect_ratio=aspect_ratio)
        except Exception:
            pass
    return output_path


def _sanitize_foreign_channel_text(raw_text: str) -> str:
    """Strips other-channel handles, URLs, and subscribe prompts from OCR/transcript text."""
    if not raw_text:
        return ""
    cleaned = re.sub(r"@[\w._-]+", "", raw_text)
    cleaned = re.sub(r"https?://\S+|\bwww\.\S+|\b\S+\.(?:com|in|org|net|tv)\b", "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(
        r"(?i)\b(?:subscribe\s+to|follow\s+us|like\s+and\s+share|channel\s+name|powered\s+by)\b[^.!\n]*",
        "",
        cleaned,
    )
    return re.sub(r"\s+", " ", cleaned).strip()


def analyze_media_for_original_script(
    videos: List[Path],
    images: List[Path],
    audios: List[Path],
    user_text: str = "",
    channel: str = "Channel 2 (Secondary)",
    target_duration: int = 40,
) -> Tuple[str, str]:
    """
    Analyzes uploaded media (video frames + images via OCR, audio via Whisper if available)
    and generates an original Telugu topic + script for the user's channel, filtering out
    foreign channel branding.
    Returns: (topic, script)
    """
    ocr_snippets: List[str] = []
    temp_frames: List[Path] = []
    try:
        from tools.ocr_guard import scan_images_ocr
        sample_targets: List[Path] = list(images[:6])
        for v_idx, vp in enumerate(videos[:3]):
            tf = Path(f"/tmp/remix_ocr_{v_idx}.jpg")
            r = subprocess.run(
                ["ffmpeg", "-y", "-ss", "00:00:01", "-i", str(vp), "-frames:v", "1", str(tf)],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=15,
            )
            if r.returncode == 0 and tf.exists():
                sample_targets.append(tf)
                temp_frames.append(tf)

        if sample_targets:
            ocr_res = scan_images_ocr(sample_targets)
            for txt in ocr_res.values():
                clean_txt = _sanitize_foreign_channel_text(txt)
                if clean_txt and len(clean_txt) > 3:
                    ocr_snippets.append(clean_txt)
    except Exception:
        pass
    finally:
        for tf in temp_frames:
            tf.unlink(missing_ok=True)

    audio_transcript = ""
    if audios:
        try:
            import whisper
            wmodel = whisper.load_model("base")
            wres = wmodel.transcribe(str(audios[0]), fp16=False)
            audio_transcript = _sanitize_foreign_channel_text(wres.get("text", ""))
        except Exception:
            pass

    context_bits = []
    if user_text and user_text.strip():
        context_bits.append(f"User Hint: {user_text.strip()}")
    if ocr_snippets:
        context_bits.append("Visual OCR Context: " + " | ".join(ocr_snippets[:5]))
    if audio_transcript:
        context_bits.append(f"Audio Context: {audio_transcript[:500]}")
    combined_ctx = "\n".join(context_bits).strip() or "Trending viral story / visual clip uploaded by creator."

    try:
        dur_str = str(target_duration or "40").strip().lower()
        if "minute" in dur_str or "long" in dur_str:
            m_num = re.search(r"(\d+(?:\.\d+)?)", dur_str)
            dur_sec = float(m_num.group(1)) * 60.0 if m_num else 360.0
        else:
            m_num = re.search(r"(\d+(?:\.\d+)?)", dur_str)
            dur_sec = float(m_num.group(1)) if m_num else 40.0
    except Exception:
        dur_sec = 40.0
    max_cap = 900 if dur_sec >= 120 else 140
    target_words = max(65, min(max_cap, int(dur_sec * 2.2)))
    prompt = (
        f"You are creating an original Telugu YouTube script for {channel}.\n"
        f"Analyze the creator's uploaded media context below and write a fresh, engaging, 100% original Telugu narration "
        f"(around {target_words} words) in natural spoken Telugu.\n"
        f"RULES:\n"
        f"1. NEVER mention any other YouTube channel name, handle, website, or watermark.\n"
        f"2. Write strictly in Telugu script (తెలుగు లిపి), punchy hook first, clear story/explanation, and end with a short CTA.\n"
        f"3. Output JSON ONLY with keys: \"topic\" (short Telugu title) and \"script\" (full Telugu narration).\n\n"
        f"MEDIA CONTEXT:\n{combined_ctx}"
    )

    try:
        from providers.llm import generate_text_cascade
        raw = generate_text_cascade(prompt, step_name="smart_media_remix", per_provider_timeout=20.0)
        if raw:
            import json
            m = re.search(r"\{[\s\S]*\}", raw)
            if m:
                data = json.loads(m.group(0))
                t_out = str(data.get("topic") or "").strip()
                s_out = str(data.get("script") or "").strip()
                if t_out and s_out and len(s_out.split()) >= 55:
                    return t_out, s_out
    except Exception:
        pass

    fallback_topic = (user_text or "").strip() or (ocr_snippets[0][:60] if ocr_snippets else "వైరల్ స్పెషల్ అప్‌డేట్")
    ocr_hint = f" ముఖ్యంగా స్క్రీన్‌పై కనిపిస్తున్న '{ocr_snippets[0][:50]}' అనే పాయింట్ ఇప్పుడు అందరి దృష్టిని ఆకర్షిస్తోంది." if ocr_snippets else ""
    fallback_script = (
        f"ఇప్పుడు సోషల్ మీడియాలో {fallback_topic} గురించి పెద్ద చర్చ నడుస్తోంది! "
        f"ఈ విజువల్స్ మరియు బయటకు వచ్చిన వివరాలు చూస్తుంటే, దీని వెనుక అసలు కథ చాలా ఆసక్తికరంగా ఉందని అర్థమవుతోంది.{ocr_hint} "
        f"మొదట్లో అందరూ ఇది సాధారణ విషయమే అనుకున్నారు, కానీ ఒక్కొక్క అప్‌డేట్ బయటకు వచ్చేకొద్దీ అసలు నిజం వేరేలా కనిపిస్తోంది. "
        f"ఫ్యాన్స్ మరియు నెటిజన్లు దీనిపై భిన్నమైన అభిప్రాయాలు వ్యక్తం చేస్తూ తెగ కామెంట్లు పెడుతున్నారు. "
        f"అసలు ఇందులో ఎవరి వాదనలో నిజం ఉంది, రాబోయే రోజుల్లో ఇది ఎలాంటి మలుపు తిరుగుతుందో చూడాలి! "
        f"మీ అభిప్రాయాన్ని కింద కామెంట్ చేయండి! more videos కావాలంటే కింద కామెంట్ చేయండి! "
        f"లైక్, షేర్, సబసక్రైబ్ చేయండి ప్రెండ్స్!"
    )
    return fallback_topic, fallback_script


def prepare_smart_media_remix(
    media_paths: List[str],
    user_text: str = "",
    aspect_ratio: str = "9:16",
    remove_watermarks: bool = True,
    channel: str = "Channel 2 (Secondary)",
    target_duration: int = 40,
) -> Dict[str, Any]:
    """
    Prepares mixed user media for pipeline execution:
    - Classifies videos, images, voice audios, music
    - Cleans watermarks / foreign channel tickers
    - Generates original Telugu topic + script if user_text is empty/short
    """
    grouped = classify_uploaded_media(media_paths)
    clean_dir = Path("output/remix_cleaned")
    shutil.rmtree(clean_dir, ignore_errors=True)
    clean_dir.mkdir(parents=True, exist_ok=True)

    cleaned_visuals: List[str] = []
    for idx, vp in enumerate(grouped["videos"], 1):
        out_v = clean_dir / f"clean_vid_{idx}.mp4"
        res_v = clean_video_watermarks_and_text(vp, out_v, aspect_ratio=aspect_ratio, remove_watermarks=remove_watermarks)
        cleaned_visuals.append(str(res_v))

    for idx, ip in enumerate(grouped["images"], 1):
        out_i = clean_dir / f"clean_img_{idx}.jpg"
        res_i = clean_image_watermarks(ip, out_i, aspect_ratio=aspect_ratio, remove_watermarks=remove_watermarks)
        cleaned_visuals.append(str(res_i))

    custom_music_path = str(grouped["music"][0]) if grouped["music"] else ""
    music_marker = Path("output/remix_custom_music.txt")
    music_marker.parent.mkdir(parents=True, exist_ok=True)
    if custom_music_path:
        music_marker.write_text(custom_music_path, encoding="utf-8")
    else:
        music_marker.unlink(missing_ok=True)

    voice_sample_path = str(grouped["audios"][0]) if grouped["audios"] else None

    clean_user_text = (user_text or "").strip()
    auto_topic = clean_user_text
    script_override: Optional[str] = None
    if len(clean_user_text.split()) >= 20:
        script_override = clean_user_text
        auto_topic = clean_user_text.splitlines()[0][:80]
    else:
        auto_topic, script_override = analyze_media_for_original_script(
            videos=grouped["videos"],
            images=grouped["images"],
            audios=grouped["audios"],
            user_text=clean_user_text,
            channel=channel,
            target_duration=target_duration,
        )

    return {
        "cleaned_media_paths": cleaned_visuals,
        "voice_sample_path": voice_sample_path,
        "custom_music_path": custom_music_path,
        "topic": auto_topic,
        "script_override": script_override,
        "summary": {
            "videos": len(grouped["videos"]),
            "images": len(grouped["images"]),
            "audios": len(grouped["audios"]),
            "music": len(grouped["music"]),
        },
    }
