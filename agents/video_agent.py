import hashlib
import json
import os
import re
import shutil
import subprocess
from pathlib import Path

import random
whisper = None
from PIL import Image, ImageFilter, ImageEnhance
from moviepy import AudioFileClip, ImageClip, VideoFileClip, concatenate_videoclips, vfx
from supervisor import autonomous_recover
from utils.hardware_encoder import get_best_h264_encoder_args


# ============================================================
# STUDIO-GRADE KEN BURNS MOTION & TRANSITIONS
# ============================================================

FPS = 30

try:
    from ken_burns import (
        TRANSITIONS,
        DIRECTIONS,
        get_clip_duration,
        _zoompan_expr,
        build_ken_burns_clip,
        prepare_scene_clip,
        assemble_with_transitions,
    )
except ImportError:
    import sys
    sys.path.append(str(Path(__file__).resolve().parent.parent))
    from ken_burns import (
        TRANSITIONS,
        DIRECTIONS,
        get_clip_duration,
        _zoompan_expr,
        build_ken_burns_clip,
        prepare_scene_clip,
        assemble_with_transitions,
    )


def _render_scene_clip_process(task_dict: dict) -> dict:
    """Top-level picklable worker for ProcessPoolExecutor scene clip rendering."""
    clip_path = Path(task_dict["clip_path"])
    if clip_path.exists() and clip_path.stat().st_size > 5000:
        return task_dict

    try:
        from ken_burns import prepare_scene_clip
        prepare_scene_clip(
            media_path=Path(task_dict["media_input"]),
            output_path=clip_path,
            duration_seconds=float(task_dict["render_dur"]),
            direction=str(task_dict["direction"]),
            width=int(task_dict["width"]),
            height=int(task_dict["height"]),
            fps=int(task_dict["fps"]),
            is_hook=bool(task_dict["is_hook"]),
        )
    except Exception as err:
        print(f"⚠️ Error rendering scene clip {clip_path.name}: {err}")
    return task_dict


def append_outro(main_video_path, outro_clip_path="assets/outro/like_share_subscribe.mp4", output_path=None):
    """Concatenate a pre-made 'Like/Share/Subscribe' outro clip
    to the end of every generated video, matching aspect ratio and audio flawlessly."""
    if output_path is None:
        output_path = main_video_path

    if not os.path.exists(outro_clip_path):
        print(f"⚠️ Outro clip not found at {outro_clip_path}, keeping main video.")
        return str(main_video_path)

    # 1. Probe main video dimensions & audio
    try:
        p_cmd = ["ffprobe", "-v", "error", "-select_streams", "v:0",
                 "-show_entries", "stream=width,height", "-of", "csv=s=x:p=0", str(main_video_path)]
        wh = subprocess.run(p_cmd, capture_output=True, text=True).stdout.strip().split("x")
        w, h = (int(wh[0]), int(wh[1])) if len(wh) == 2 else (1080, 1920)
    except Exception:
        w, h = 1080, 1920

    # 2. Probe outro clip dimensions
    try:
        p_cmd2 = ["ffprobe", "-v", "error", "-select_streams", "v:0",
                  "-show_entries", "stream=width,height", "-of", "csv=s=x:p=0", str(outro_clip_path)]
        wh2 = subprocess.run(p_cmd2, capture_output=True, text=True).stdout.strip().split("x")
        w2, h2 = (int(wh2[0]), int(wh2[1])) if len(wh2) == 2 else (1080, 1920)
    except Exception:
        w2, h2 = 1080, 1920

    temp_out = str(output_path) + ".outro_tmp.mp4"
    concat_list = "output/concat_list.txt"
    os.makedirs(os.path.dirname(concat_list), exist_ok=True)

    def _probe_stream_params(fpath):
        try:
            import json
            cmd_v = ["ffprobe", "-v", "error", "-select_streams", "v:0",
                     "-show_entries", "stream=width,height,codec_name", "-of", "json", str(fpath)]
            v_info = json.loads(subprocess.run(cmd_v, capture_output=True, text=True).stdout or "{}")
            cmd_a = ["ffprobe", "-v", "error", "-select_streams", "a:0",
                     "-show_entries", "stream=channels,sample_rate,codec_name", "-of", "json", str(fpath)]
            a_info = json.loads(subprocess.run(cmd_a, capture_output=True, text=True).stdout or "{}")
            v_s = v_info.get("streams", [{}])[0] if v_info.get("streams") else {}
            a_s = a_info.get("streams", [{}])[0] if a_info.get("streams") else {}
            return (
                int(v_s.get("width", 0)), int(v_s.get("height", 0)),
                str(v_s.get("codec_name", "")),
                str(a_s.get("codec_name", "")),
                int(a_s.get("channels", 0)),
                int(a_s.get("sample_rate", 0))
            )
        except Exception:
            return (0, 0, "", "", 0, 0)

    p1 = _probe_stream_params(main_video_path)
    p2 = _probe_stream_params(outro_clip_path)

    # Fast direct copy only when video AND audio specs match identically
    if p1[0] > 0 and p1 == p2:
        with open(concat_list, "w") as f:
            f.write(f"file '{os.path.abspath(main_video_path)}'\n")
            f.write(f"file '{os.path.abspath(outro_clip_path)}'\n")

        cmd = ["ffmpeg", "-y", "-f", "concat", "-safe", "0",
               "-i", concat_list, "-c", "copy", "-movflags", "+faststart", temp_out]
        r = subprocess.run(cmd, capture_output=True, text=True)
        if r.returncode == 0 and os.path.exists(temp_out) and os.path.getsize(temp_out) > 0:
            if os.path.exists(output_path):
                os.remove(output_path)
            os.rename(temp_out, output_path)
            return str(output_path)

    def _has_audio(fpath):
        try:
            cmd = ["ffprobe", "-v", "error", "-select_streams", "a:0",
                   "-show_entries", "stream=codec_name", "-of", "csv=p=0", str(fpath)]
            out = subprocess.run(cmd, capture_output=True, text=True).stdout.strip()
            return bool(out)
        except Exception:
            return False

    has_a0 = _has_audio(main_video_path)
    has_a1 = _has_audio(outro_clip_path)

    # Fallback to matched filter_complex concatenation with scale/pad & audio resample
    if has_a0 and has_a1:
        fc = (
            f"[1:v]scale={w}:{h}:force_original_aspect_ratio=decrease,pad={w}:{h}:(ow-iw)/2:(oh-ih)/2,setsar=1,fps=30,format=yuv420p[v1];"
            f"[0:v]setsar=1,fps=30,format=yuv420p[v0];"
            f"[0:a]aformat=sample_rates=48000:channel_layouts=stereo[a0];"
            f"[1:a]aformat=sample_rates=48000:channel_layouts=stereo[a1];"
            f"[v0][a0][v1][a1]concat=n=2:v=1:a=1[v][a]"
        )
        map_args = ["-map", "[v]", "-map", "[a]", "-c:a", "aac", "-b:a", "192k"]
    elif has_a0 and not has_a1:
        fc = (
            f"[1:v]scale={w}:{h}:force_original_aspect_ratio=decrease,pad={w}:{h}:(ow-iw)/2:(oh-ih)/2,setsar=1,fps=30,format=yuv420p[v1];"
            f"[0:v]setsar=1,fps=30,format=yuv420p[v0];"
            f"[0:a]aformat=sample_rates=48000:channel_layouts=stereo[a0];"
            f"aevalsrc=0:d=5.0:s=48000:c=stereo[a1];"
            f"[v0][a0][v1][a1]concat=n=2:v=1:a=1[v][a]"
        )
        map_args = ["-map", "[v]", "-map", "[a]", "-c:a", "aac", "-b:a", "192k"]
    else:
        fc = (
            f"[1:v]scale={w}:{h}:force_original_aspect_ratio=decrease,pad={w}:{h}:(ow-iw)/2:(oh-ih)/2,setsar=1,fps=30,format=yuv420p[v1];"
            f"[0:v]setsar=1,fps=30,format=yuv420p[v0];"
            f"[v0][v1]concat=n=2:v=1:a=0[v]"
        )
        map_args = ["-map", "[v]"]

    cmd_fc = (["ffmpeg", "-y", "-i", str(main_video_path), "-i", str(outro_clip_path),
               "-filter_complex", fc] + map_args +
              get_best_h264_encoder_args(bitrate="6000k", preset="ultrafast", crf="18") + [
              "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-color_range", "tv",
              "-shortest", "-movflags", "+faststart", temp_out])
    r_fc = subprocess.run(cmd_fc, capture_output=True, text=True)
    if r_fc.returncode == 0 and os.path.exists(temp_out) and os.path.getsize(temp_out) > 0:
        if os.path.exists(output_path):
            os.remove(output_path)
        os.rename(temp_out, output_path)
        return str(output_path)
    else:
        if os.path.exists(temp_out):
            os.remove(temp_out)
        return str(main_video_path)





# ============================================================
# PATHS
# ============================================================

ROOT = Path(__file__).resolve().parent.parent

ASSETS_DIR = ROOT / "assets"
OUTPUT_DIR = ROOT / "output"
BGM_DIR = ROOT / "assets" / "bgm"
CANVAS_DIR = OUTPUT_DIR / "canvas_assets"

SCRIPT_FILE = OUTPUT_DIR / "script.txt"
VISUAL_PLAN_FILE = OUTPUT_DIR / "visual_plan.txt"
SECTION_MAP_FILE = OUTPUT_DIR / "section_map.txt"
VOICE_FILE = OUTPUT_DIR / "voice.mp3"
VIDEO_FILE = OUTPUT_DIR / "video.mp4"


# ============================================================
# VIDEO CONFIG
# ============================================================

IMAGE_WIDTH = 640
FPS = 24

# Whisper model.
WHISPER_MODEL = "base"
_CACHED_WHISPER_MODEL = None


def get_whisper_model():
    """Cache Whisper model in memory across invocations for ultra-fast response."""
    global _CACHED_WHISPER_MODEL
    if _CACHED_WHISPER_MODEL is None:
        try:
            import whisper
            _CACHED_WHISPER_MODEL = whisper.load_model(WHISPER_MODEL)
        except Exception as e:
            print(f"⚠️ Whisper model load note: {e}")
            return None
    return _CACHED_WHISPER_MODEL


def fallback_script_word_timestamps(voice_file=None, script_file=None):
    """
    Ultra-fast, studio-quality word timestamp generator (<0.01s).
    Distributes script words across actual audio duration weighted by syllable/character
    length and natural punctuation pauses, completely bypassing heavy 15-minute CPU Whisper.
    """
    v_file = Path(voice_file) if voice_file else VOICE_FILE
    s_file = Path(script_file) if script_file else SCRIPT_FILE

    duration = 30.0
    try:
        import subprocess
        probe = subprocess.run(
            ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=noprint_wrappers=1:nokey=1", str(v_file)],
            capture_output=True, text=True, check=True
        )
        duration = float(probe.stdout.strip())
    except Exception:
        try:
            from pydub import AudioSegment
            seg = AudioSegment.from_file(str(v_file))
            duration = len(seg) / 1000.0
        except Exception:
            pass

    script_text = ""
    tts_script = Path("output/tts_script.txt")
    if tts_script.exists():
        try:
            script_text = tts_script.read_text(encoding="utf-8")
        except Exception:
            pass

    if not script_text and s_file.exists():
        try:
            script_text = s_file.read_text(encoding="utf-8")
        except Exception:
            pass

    clean_text = re.sub(r"\b(?:NARRATION|SECTION\s*\d+|VISUAL\s*\d+)\s*:?", " ", script_text, flags=re.IGNORECASE)
    clean_text = re.sub(r"[#*_~`\[\]()]", " ", clean_text)
    raw_words = [w.strip() for w in clean_text.split() if w.strip() and w.strip().upper() not in ("NARRATION:", "NARRATION", "SECTION", "VISUAL")]
    if not raw_words:
        raw_words = ["AutoTube", "AI", "Video"]

    # Calculate proportional weights based on word length and punctuation pauses
    weights = []
    for w in raw_words:
        w_len = len(w)
        base_weight = max(1.0, float(w_len ** 0.65))
        if w.endswith((".", "!", "?", "।")):
            base_weight += 2.0
        elif w.endswith((",", ";", ":", "-")):
            base_weight += 1.0
        weights.append(base_weight)

    total_weight = sum(weights) or 1.0
    words = []
    curr = 0.0
    for i, w in enumerate(raw_words):
        w_dur = (weights[i] / total_weight) * duration
        w_end = min(duration, curr + w_dur)
        clean_w = re.sub(r"[.,!?;:\"']", "", w).strip() or w
        try:
            norm = normalize_text(clean_w)
        except Exception:
            norm = re.sub(r"[^\w\s]", "", clean_w).strip()
        words.append({
            "text": w,
            "normalized": norm or w,
            "start": round(curr, 2),
            "end": round(w_end, 2),
        })
        curr = w_end

    return words


# ============================================================
# BGM ENGINE & AUTOMATED AUDIO DUCKING
# ============================================================

def detect_bgm_mood(topic="", script=""):
    """
    Classify the news/script mood to select the optimal royalty-free BGM track.
    Returns: 'energetic' | 'dramatic' | 'neutral'
    """
    text = f"{topic} {script}".lower()

    dramatic_keywords = [
        "war", "crisis", "crash", "danger", "warning", "storm", "flood",
        "tragedy", "arrest", "investigation", "tension", "disaster", "fatal",
        "drop", "plunge", "threat", "death", "conflict", "heavy rain",
    ]
    energetic_keywords = [
        "breakthrough", "launch", "ai", "tech", "nvidia", "apple", "tesla",
        "speed", "fast", "win", "victory", "record", "game", "celebration",
        "revenue", "profit", "surge", "excited", "revolution", "innovation",
    ]

    if any(w in text for w in dramatic_keywords):
        return "dramatic"
    if any(w in text for w in energetic_keywords):
        return "energetic"
    return "neutral"


def mix_audio_with_ducking(voice_path, bgm_path=None, output_audio_path=None):
    """
    Mix voiceover and background music using FFmpeg sidechain audio ducking.
    - Voiceover acts as the sidechain trigger.
    - When voice is active: BGM ducks to -24dB relative to speech.
    - When voice pauses/silent: BGM smoothly rises to base level.
    - Output is normalized to YouTube broadcast standard (-14 LUFS) with loudnorm.
    """
    voice_p = Path(voice_path)
    if not voice_p.exists() or voice_p.stat().st_size == 0:
        return False

    # Probe voice duration to strictly bound -stream_loop -1
    voice_dur = 0.0
    try:
        p_dur = subprocess.run(
            ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=nw=1:nk=1", str(voice_p)],
            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, timeout=8
        )
        voice_dur = float(p_dur.stdout.strip())
    except Exception:
        pass

    if voice_dur <= 0.1:
        print(f"⚠️ Voice file duration undefined or zero: {voice_p}")
        return str(voice_p)

    if bgm_path is None:
        bgm_path = BGM_DIR / "neutral.wav"
    bgm_p = Path(bgm_path)

    if not bgm_p.exists() or bgm_p.stat().st_size == 0:
        return str(voice_p)

    output_p = Path(output_audio_path or (OUTPUT_DIR / "mixed_audio.wav"))
    output_p.parent.mkdir(parents=True, exist_ok=True)

    duck_filter = (
        "[1:a]volume=0.10[bgm_base]; "
        "[bgm_base][0:a]sidechaincompress=threshold=0.07:ratio=7:attack=40:release=350[ducked_bgm]; "
        "[0:a][ducked_bgm]amix=inputs=2:duration=first:weights=1.0 1.0,loudnorm=I=-14:LRA=11:TP=-1.5[aout]"
    )

    cmd = [
        "ffmpeg", "-y",
        "-i", str(voice_p),
        "-stream_loop", "-1",
        "-i", str(bgm_p),
        "-filter_complex", duck_filter,
        "-map", "[aout]",
        "-t", f"{voice_dur:.2f}",
        "-c:a", "pcm_s16le",
        "-ar", "48000",
        "-ac", "2",
        str(output_p),
    ]

    try:
        res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=40)
        if res.returncode == 0 and output_p.exists() and output_p.stat().st_size > 0:
            print(f"🎵 BGM mixed with sidechain ducking ({bgm_p.name}): {output_p.name}")
            return str(output_p)
    except Exception as e:
        print(f"⚠️ Audio ducking notice: {e}. Falling back to clean voice.")

    return str(voice_p)


# ============================================================
# SMART CANVAS ENGINE (MULTI-ASPECT RATIO BLUR PADDING)
# ============================================================

def render_smart_canvas_image(image_path, target_width=720, target_height=720, output_path=None):
    """
    Smart Canvas generator for non-matching aspect ratios:
    - Generates a blurred, darkened background layer scaled to fill canvas.
    - Places the crisp, un-cropped original image centered in the foreground.
    - Eliminates harsh black bars on vertical Shorts (9:16) or landscape (16:9).
    """
    in_p = Path(image_path)
    if not in_p.exists():
        return in_p

    CANVAS_DIR.mkdir(parents=True, exist_ok=True)
    if output_path:
        out_p = Path(output_path)
        out_p.parent.mkdir(parents=True, exist_ok=True)
    else:
        out_name = f"canvas_{in_p.stem}_{target_width}x{target_height}{in_p.suffix}"
        out_p = CANVAS_DIR / out_name

    try:
        with Image.open(in_p) as im:
            im = im.convert("RGB")
            orig_w, orig_h = im.size
            orig_aspect = orig_w / max(1, orig_h)
            target_aspect = target_width / max(1, target_height)

            # If aspect ratio matches within 3%, simple high-quality resize
            if abs(orig_aspect - target_aspect) < 0.03:
                canvas = im.resize((target_width, target_height), Image.Resampling.LANCZOS)
                canvas.save(out_p, "JPEG", quality=95)
                return out_p

            # Vertical 9:16 Shorts / Reels:
            if target_width < target_height:
                if orig_aspect <= 0.65:
                    # Strict portrait: safe full-bleed cover crop
                    scale = max(target_width / float(orig_w), target_height / float(orig_h))
                    new_w, new_h = max(target_width, int(round(orig_w * scale))), max(target_height, int(round(orig_h * scale)))
                    im_scaled = im.resize((new_w, new_h), Image.Resampling.LANCZOS)
                    crop_x = max(0, (new_w - target_width) // 2)
                    crop_y = max(0, min(new_h - target_height, int((new_h - target_height) * 0.15)))
                    canvas = im_scaled.crop((crop_x, crop_y, crop_x + target_width, crop_y + target_height))
                    canvas.save(out_p, "JPEG", quality=95)
                    return out_p
                else:
                    # Landscape 16:9 on 9:16: Fit full width so zero faces/bodies are sliced off
                    from PIL import ImageFilter, ImageEnhance, ImageDraw
                    bg_scale = max(target_width / float(orig_w), target_height / float(orig_h))
                    bg_w, bg_h = int(round(orig_w * bg_scale)), int(round(orig_h * bg_scale))
                    bg = im.resize((bg_w, bg_h), Image.Resampling.LANCZOS)
                    bg_cx = (bg_w - target_width) // 2
                    bg_cy = (bg_h - target_height) // 2
                    bg = bg.crop((bg_cx, bg_cy, bg_cx + target_width, bg_cy + target_height))
                    bg = bg.filter(ImageFilter.GaussianBlur(radius=36))

                    enhancer = ImageEnhance.Brightness(bg)
                    bg = enhancer.enhance(0.55)

                    fg_w = target_width
                    fg_h = int(round(target_width / orig_aspect))
                    fg = im.resize((fg_w, fg_h), Image.Resampling.LANCZOS)
                    paste_y = (target_height - fg_h) // 2

                    res_rgba = bg.convert("RGBA")
                    shadow = Image.new("RGBA", (fg_w, fg_h + 30), (0, 0, 0, 0))
                    s_draw = ImageDraw.Draw(shadow)
                    s_draw.rectangle([0, 15, fg_w, fg_h + 15], fill=(0, 0, 0, 150))
                    shadow = shadow.filter(ImageFilter.GaussianBlur(radius=16))
                    res_rgba.paste(shadow, (0, paste_y - 15), shadow)

                    fg_rgba = fg.convert("RGBA")
                    res_rgba.paste(fg_rgba, (0, paste_y), fg_rgba)
                    canvas = res_rgba.convert("RGB")
                    canvas.save(out_p, "JPEG", quality=95)
                    return out_p
            else:
                # Landscape 16:9 Target
                scale = max(target_width / float(orig_w), target_height / float(orig_h))
                new_w, new_h = max(target_width, int(round(orig_w * scale))), max(target_height, int(round(orig_h * scale)))
                im_scaled = im.resize((new_w, new_h), Image.Resampling.LANCZOS)
                crop_x = max(0, (new_w - target_width) // 2)
                crop_y = max(0, (new_h - target_height) // 2)
                canvas = im_scaled.crop((crop_x, crop_y, crop_x + target_width, crop_y + target_height))
                canvas.save(out_p, "JPEG", quality=95)
                return out_p
    except Exception as e:
        print(f"Smart canvas notice for {in_p.name}: {e}")
        return in_p


def _has_numeric_stat_or_milestone(text: str) -> bool:
    """Return True when narration contains a concrete number, stat, percentage, or amount worth calling out."""
    if not text:
        return False
    return bool(
        re.search(
            r"\b\d[\d,\.]*\b|\d+\s*%|కోట్ల|లక్షల|వేల|సంవత్సర|crore|lakhs?|million|billion|percent",
            str(text),
            re.IGNORECASE,
        )
    )


def _extract_stat_card_headline(narration: str, max_chars: int = 85) -> str:
    """Extract a crisp 1-sentence stat/key-point headline from section narration for 16:9 callout cards."""
    clean = re.sub(r"\s+", " ", str(narration or "")).strip()
    if not clean:
        return "Key Insight"
    parts = [p.strip() for p in re.split(r"[.!?।\n]+", clean) if len(p.strip()) >= 12]
    chosen = parts[0] if parts else clean
    for p in parts:
        if _has_numeric_stat_or_milestone(p):
            chosen = p
            break
    if len(chosen) > max_chars:
        chosen = chosen[: max_chars - 3].rsplit(" ", 1)[0].strip() + "..."
    return chosen


def compose_lower_third_visual(
    base_image_path,
    headline: str,
    category: str = "general",
    channel_name: str = "",
    target_width: int = 1920,
    target_height: int = 1080,
) -> Path:
    """Composite a 16:9 broadcast lower-third bar onto a fitted documentary visual without replacing it."""
    in_p = Path(base_image_path)
    if not in_p.exists() or not headline or in_p.suffix.lower() in (".mp4", ".mov", ".webm", ".mkv", ".m4v"):
        return in_p

    try:
        from PIL import Image
        from agents.chapter_engine import render_broadcast_lower_third

        variants_dir = OUTPUT_DIR / "longform_variants"
        variants_dir.mkdir(parents=True, exist_ok=True)
        digest = hashlib.md5(f"{in_p.name}|{headline}|{category}|{target_width}x{target_height}".encode("utf-8")).hexdigest()[:10]
        out_jpg = variants_dir / f"lt_{digest}.jpg"
        if out_jpg.exists() and out_jpg.stat().st_size > 2000:
            return out_jpg

        fitted_path = render_smart_canvas_image(in_p, target_width=target_width, target_height=target_height)
        lt_png = render_broadcast_lower_third(
            headline=headline,
            channel_name=channel_name,
            category=category,
            width=target_width,
            height=target_height,
            output_path=str(variants_dir / f"lt_overlay_{digest}.png"),
        )
        with Image.open(fitted_path) as base_im, Image.open(lt_png) as lt_im:
            base_rgba = base_im.convert("RGBA")
            lt_rgba = lt_im.convert("RGBA")
            if lt_rgba.size != base_rgba.size:
                lt_rgba = lt_rgba.resize(base_rgba.size, Image.Resampling.LANCZOS)
            composited = Image.alpha_composite(base_rgba, lt_rgba).convert("RGB")
            composited.save(out_jpg, "JPEG", quality=95)
        Path(lt_png).unlink(missing_ok=True)
        if out_jpg.exists() and out_jpg.stat().st_size > 2000:
            return out_jpg
    except Exception as err:
        print(f"⚠️ Broadcast lower-third composite notice: {err}")
    return in_p


def build_cinema_detail_crop(
    base_image_path,
    variant_idx: int = 1,
    target_width: int = 1920,
    target_height: int = 1080,
) -> Path:
    """Create a secondary editorial detail-crop + subtle contrast polish so sub-shots never repeat identically."""
    in_p = Path(base_image_path)
    if not in_p.exists() or in_p.suffix.lower() in (".mp4", ".mov", ".webm", ".mkv", ".m4v"):
        return in_p

    try:
        from PIL import Image, ImageEnhance

        variants_dir = OUTPUT_DIR / "longform_variants"
        variants_dir.mkdir(parents=True, exist_ok=True)
        st_info = in_p.stat()
        digest = hashlib.md5(
            f"{in_p.name}|{st_info.st_size}|{st_info.st_mtime_ns}|crop|{variant_idx}|{target_width}x{target_height}".encode("utf-8")
        ).hexdigest()[:10]
        out_jpg = variants_dir / f"detail_{digest}.jpg"
        if out_jpg.exists() and out_jpg.stat().st_size > 2000:
            return out_jpg

        fitted_path = render_smart_canvas_image(in_p, target_width=target_width, target_height=target_height)
        with Image.open(fitted_path) as im:
            rgb = im.convert("RGB")
            w, h = rgb.size
            crop_w = int(w * 0.78)
            crop_h = int(h * 0.78)
            # Alternate left/right/upper-center focal regions across sub-shots
            anchors = [
                (int((w - crop_w) * 0.18), int((h - crop_h) * 0.25)),
                (int((w - crop_w) * 0.82), int((h - crop_h) * 0.25)),
                (int((w - crop_w) * 0.50), int((h - crop_h) * 0.12)),
            ]
            x0, y0 = anchors[variant_idx % len(anchors)]
            cropped = rgb.crop((x0, y0, x0 + crop_w, y0 + crop_h)).resize(
                (target_width, target_height), Image.Resampling.LANCZOS
            )
            cropped = ImageEnhance.Contrast(cropped).enhance(1.06)
            cropped.save(out_jpg, "JPEG", quality=95)
        if out_jpg.exists() and out_jpg.stat().st_size > 2000:
            return out_jpg
    except Exception as err:
        print(f"⚠️ Detail crop variant notice: {err}")
    return in_p


def _parse_comparison_from_narration(narration: str) -> dict | None:
    """
    Detects comparison / versus / voting / specs splits in narration and extracts
    left/right titles, optional percentages, and bullet points for 16:9 VS cards.
    """
    clean = re.sub(r"\s+", " ", str(narration or "")).strip()
    if not clean or len(clean) < 12:
        return None

    m = re.search(
        r"([A-Za-z0-9\u0C00-\u0C7F][A-Za-z0-9\u0C00-\u0C7F\s\-]{1,28}?)\s*(?:\bvs\.?\b|\bversus\b|వర్సెస్|పోలిస్తే)\s*([A-Za-z0-9\u0C00-\u0C7F][A-Za-z0-9\u0C00-\u0C7F\s\-]{1,28})",
        clean,
        re.IGNORECASE,
    )
    if not m:
        return None

    left_title = " ".join(m.group(1).strip().split()[-3:])
    right_title = " ".join(m.group(2).strip().split()[:3])
    if len(left_title) < 2 or len(right_title) < 2:
        return None

    pct_matches = re.findall(r"(\d{1,3}(?:\.\d+)?)\s*%", clean)
    left_pct = float(pct_matches[0]) if len(pct_matches) >= 1 else None
    right_pct = float(pct_matches[1]) if len(pct_matches) >= 2 else (round(100.0 - left_pct, 1) if left_pct is not None and left_pct <= 100.0 else None)

    header = "HEAD-TO-HEAD COMPARISON"
    if any(k in clean.lower() for k in ("voting", "ఓటింగ్", "poll", "పోల్")):
        header = "VOTING TREND COMPARISON"
    elif any(k in clean.lower() for k in ("box office", "collection", "కోట్ల", "crore")):
        header = "BOX OFFICE COMPARISON"
    elif any(k in clean.lower() for k in ("camera", "battery", "chip", "processor", "ram", "phone")):
        header = "SPECS COMPARISON"

    return {
        "header_title": header,
        "left_title": left_title,
        "right_title": right_title,
        "left_pct": left_pct,
        "right_pct": right_pct,
    }


def prepare_longform_subshot_visual(
    base_image_path,
    narration: str,
    section_num: int,
    sub_idx: int,
    all_images: list,
    category: str = "general",
    target_width: int = 1920,
    target_height: int = 1080,
    broll_budget_left: int = 0,
) -> tuple[Path, bool]:
    """
    Generate visual variety for 16:9 multi-subshot sections so viewers never stare at identical repeated frames.
    Returns (effective_media_path, used_broll).
    """
    in_p = Path(base_image_path)
    if sub_idx <= 0 or in_p.suffix.lower() in (".mp4", ".mov", ".webm", ".mkv", ".m4v"):
        return in_p, False

    # When a rich pool of unique visuals is supplied (20+ images), use distinct non-repeating images
    # directly for sub-shots instead of repeating the first 10 images or generating text cards.
    if len(all_images) >= 20:
        pool_offset = 10 + ((section_num - 1) * 3 + (sub_idx - 1))
        cand_p = Path(all_images[pool_offset % len(all_images)])
        if cand_p.exists() and cand_p.resolve() != in_p.resolve():
            return cand_p, False

    variants_dir = OUTPUT_DIR / "longform_variants"
    variants_dir.mkdir(parents=True, exist_ok=True)

    # Sub-shot 1: Render a 16:9 VS / Poll / Spec Comparison Card when narration compares two contenders/products
    if sub_idx == 1:
        comp_info = _parse_comparison_from_narration(narration)
        if comp_info:
            try:
                from agents.typography_card import render_comparison_card

                comp_out = variants_dir / f"vs_sec{section_num:03d}_sub{sub_idx}.jpg"
                right_img = None
                if len(all_images) >= 2:
                    alt_cand = Path(all_images[(section_num + 1) % len(all_images)])
                    if alt_cand.exists() and alt_cand.resolve() != in_p.resolve():
                        right_img = str(alt_cand)
                ok = render_comparison_card(
                    left_title=comp_info["left_title"],
                    right_title=comp_info["right_title"],
                    output_path=str(comp_out),
                    header_title=comp_info["header_title"],
                    left_pct=comp_info["left_pct"],
                    right_pct=comp_info["right_pct"],
                    left_image_path=str(in_p),
                    right_image_path=right_img,
                    topic_category=category,
                    width=target_width,
                    height=target_height,
                )
                if ok and comp_out.exists() and comp_out.stat().st_size > 2000:
                    return comp_out, False
            except Exception as comp_err:
                print(f"⚠️ Long-form VS card notice: {comp_err}")

    # Sub-shot 1: Render a 16:9 Stat/Key-Point Typography Callout Card when narration has concrete numbers/facts
    if sub_idx == 1 and _has_numeric_stat_or_milestone(narration) and len(str(narration or "").strip()) >= 15:
        try:
            from agents.typography_card import generate_typography_card

            headline = _extract_stat_card_headline(narration)
            card_out = variants_dir / f"stat_sec{section_num:03d}_sub{sub_idx}.jpg"
            ok = generate_typography_card(
                headline_text=headline,
                output_path=str(card_out),
                topic_category=category,
                aspect_ratio="16:9",
                badge_label="KEY INSIGHT",
                bg_image_path=str(in_p),
            )
            if ok and card_out.exists() and card_out.stat().st_size > 2000:
                return card_out, False
        except Exception as card_err:
            print(f"⚠️ Long-form stat card notice: {card_err}")

    # Optional Pexels landscape B-roll clip on atmospheric/general topics when key is available
    cat_low = str(category or "").lower()
    _topic_txt_p = OUTPUT_DIR / "topic.txt"
    _topic_txt_low = _topic_txt_p.read_text(encoding="utf-8").strip().lower() if _topic_txt_p.exists() else ""
    try:
        from utils.season_guard import is_bigg_boss_topic
        _is_bb_broll = is_bigg_boss_topic(f"{cat_low} {_topic_txt_low} {narration}")
    except Exception:
        _is_bb_broll = False
    is_person_sensitive = _is_bb_broll or any(
        k in f"{cat_low} {_topic_txt_low}"
        for k in ("bigg boss", "biggboss", "బిగ్ బాస్", "cinema", "movie", "roast", "celebrity", "entertainment", "reality", "news", "sports", "politics")
    )
    if (
        broll_budget_left > 0
        and sub_idx == 1
        and not is_person_sensitive
        and os.getenv("PEXELS_API_KEY")
        and os.getenv("AUTOTUBE_16_9_BROLL", "true").lower() in ("true", "1", "yes")
    ):
        try:
            from agents.short_clip_fetcher import extract_keywords_from_scene_text, fetch_priority2_pexels_clip

            kw = extract_keywords_from_scene_text(narration, overall_context=category or "documentary")
            ctx_q = kw.get("context_query") or ""
            emo_q = kw.get("emotion_query") or ""
            if any(k in f"{cat_low} {_topic_txt_low}" for k in ("tech", "ai", "science", "finance", "crypto", "software", "code", "browser")):
                broll_q = ctx_q if (ctx_q and "reaction" not in ctx_q.lower()) else "futuristic technology network data screen"
            else:
                broll_q = ctx_q or emo_q or "cinematic abstract background"
            broll_out = variants_dir / f"broll_sec{section_num:03d}_sub{sub_idx}.mp4"
            if fetch_priority2_pexels_clip(broll_q, broll_out, duration=5.0, width=target_width, height=target_height):
                return broll_out, True
        except Exception as broll_err:
            print(f"⚠️ 16:9 B-roll fallback notice: {broll_err}")

    # For sub_idx >= 2, try a non-adjacent alternate visual from all_images if pool is rich
    if sub_idx >= 2 and len(all_images) >= 5:
        alt_idx = (section_num + sub_idx * 2) % len(all_images)
        alt_p = Path(all_images[alt_idx])
        if alt_p.exists() and alt_p.resolve() != in_p.resolve():
            return alt_p, False

    return build_cinema_detail_crop(
        in_p,
        variant_idx=sub_idx,
        target_width=target_width,
        target_height=target_height,
    ), False



# ============================================================
# HELPERS
# ============================================================

def get_images():
    """
    Return numbered visual assets in exact numeric order.
    Prefers video clips (e.g. assets/1.mp4) when available, otherwise images (assets/1.jpg).

    Visual 1 -> assets/1.mp4 or assets/1.jpg
    Visual 2 -> assets/2.mp4 or assets/2.jpg
    ...
    Visual N -> assets/N.mp4 or assets/N.jpg
    """

    if not ASSETS_DIR.exists():
        return []

    asset_map = {}

    for path in ASSETS_DIR.iterdir():

        if not path.is_file():
            continue

        match = re.fullmatch(
            r"(\d+)\.(mp4|mov|webm|mkv|jpg|jpeg|png|webp)",
            path.name,
            re.IGNORECASE,
        )

        if not match:
            continue

        num = int(match.group(1))
        ext = match.group(2).lower()

        # If a video clip exists, prefer it over a static image
        if num in asset_map:
            existing_ext = asset_map[num].suffix.lower()
            if existing_ext in (".jpg", ".jpeg", ".png", ".webp") and ext in (".mp4", ".mov", ".webm", ".mkv"):
                asset_map[num] = path
        else:
            asset_map[num] = path

    if not asset_map:
        return []

    visual_plan = get_visual_plan()
    sections = get_section_map()
    needed_count = max(len(visual_plan), len(sections), max(asset_map.keys()), 4)

    # Ensure every single slot from 1 to needed_count has a valid file without gaps
    result = []
    fallback_dir = ASSETS_DIR / "fallback"
    _t_p = OUTPUT_DIR / "topic.txt"
    _s_p = OUTPUT_DIR / "script.txt"
    _ctx_bb = (_t_p.read_text(encoding="utf-8") if _t_p.exists() else "") + " " + (_s_p.read_text(encoding="utf-8")[:300] if _s_p.exists() else "")
    try:
        from utils.season_guard import is_bigg_boss_topic
        _is_bb_fb = is_bigg_boss_topic(_ctx_bb)
    except Exception:
        _is_bb_fb = False
    kf_dir = ASSETS_DIR.parent / "data" / "cache" / "keyframes"
    kf_pool = sorted(kf_dir.glob("yt_*.jpg"), key=lambda x: x.stat().st_mtime, reverse=True)[:30] if (_is_bb_fb and kf_dir.exists()) else []
    fallback_pool = kf_pool if kf_pool else (sorted(fallback_dir.glob("*.jpg")) if fallback_dir.exists() else [])

    for i in range(1, needed_count + 1):
        if i in asset_map and asset_map[i].exists() and asset_map[i].stat().st_size > 1000:
            result.append(asset_map[i])
        else:
            target_jpg = ASSETS_DIR / f"{i}.jpg"
            if not target_jpg.exists() or target_jpg.stat().st_size < 1000:
                if fallback_pool:
                    src_fb = fallback_pool[(i - 1) % len(fallback_pool)]
                    shutil.copyfile(src_fb, target_jpg)
                elif result and result[-1].exists():
                    shutil.copyfile(result[-1], target_jpg)
            result.append(target_jpg if target_jpg.exists() else (ASSETS_DIR / f"{i}.mp4"))

    return result


def get_visual_plan():
    """
    Read visual_plan.txt with flexible matching.
    Handles numeric bullets (1., 1)), markdown lists (* 1., - 1., **1.**),
    and 'Visual 1:' prefixes.
    """
    if not VISUAL_PLAN_FILE.exists():
        return []

    visuals = []

    with open(
        VISUAL_PLAN_FILE,
        "r",
        encoding="utf-8",
    ) as file:
        for raw_line in file:
            line = raw_line.strip()
            if not line:
                continue

            cleaned = re.sub(r"^[\*\-\#\>\s]+", "", line).strip()
            match = re.match(
                r"^(?:\*?\*?visual\s*)?(\d+)[\.\)\:\-]\*?\*?\s*(.+)$",
                cleaned,
                re.IGNORECASE,
            )
            if match:
                visual = match.group(2).strip().strip("*").strip()
                if visual:
                    visuals.append(visual)
            elif cleaned and len(cleaned) > 10 and not cleaned.lower().startswith("visual plan"):
                visuals.append(cleaned)

    # Fallback to section map or script if visual plan was empty or unparseable
    if not visuals and SECTION_MAP_FILE.exists():
        try:
            sections = get_section_map()
            for sec in sections:
                narration = sec.get("narration", "")
                if narration:
                    words = narration.split()
                    visuals.append(" ".join(words[:8]))
        except Exception:
            pass

    return visuals


def ensure_visual_assets_exist(needed_count=None):
    """
    Self-healing safeguard: guarantee assets/ has numbered visuals 1..N.
    If video clips (e.g. 1.mp4) exist without 1.jpg, extract the frame.
    If visual assets are missing or assets/ is empty, automatically
    populate from assets/fallback/ or generate clean placeholder slides.
    """
    if not ASSETS_DIR.exists():
        ASSETS_DIR.mkdir(parents=True, exist_ok=True)

    fallback_dir = ASSETS_DIR / "fallback"
    fallback_pool = sorted(fallback_dir.glob("*.jpg")) if fallback_dir.exists() else []

    if needed_count is None or needed_count <= 0:
        visual_plan = get_visual_plan()
        sections = get_section_map()
        needed_count = max(len(visual_plan), len(sections), 4)

    # Scan existing assets
    existing_images = {}
    for path in ASSETS_DIR.iterdir():
        if not path.is_file():
            continue
        m = re.fullmatch(r"(\d+)\.(mp4|mov|webm|mkv|jpg|jpeg|png|webp)", path.name, re.IGNORECASE)
        if m:
            num = int(m.group(1))
            ext = f".{m.group(2).lower()}"
            if ext in (".mp4", ".mov", ".webm", ".mkv"):
                # If mp4 exists, make sure a jpg keyframe also exists
                jpg_path = ASSETS_DIR / f"{num}.jpg"
                if not jpg_path.exists() or jpg_path.stat().st_size == 0:
                    try:
                        subprocess.run(
                            ["ffmpeg", "-y", "-ss", "00:00:01", "-i", str(path), "-vframes", "1", "-q:v", "2", str(jpg_path)],
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False, timeout=8
                        )
                    except Exception:
                        pass
                existing_images[num] = path
            elif ext in (".jpg", ".jpeg", ".png", ".webp"):
                if num not in existing_images:
                    existing_images[num] = path

    # Populate any missing numbers from 1 to needed_count with strict size validation
    for i in range(1, needed_count + 1):
        target_jpg = (ASSETS_DIR / f"{i}.jpg").resolve()
        target_mp4 = (ASSETS_DIR / f"{i}.mp4").resolve()
        jpg_ok = target_jpg.exists() and target_jpg.stat().st_size > 1000
        mp4_ok = target_mp4.exists() and target_mp4.stat().st_size > 5000

        # If mp4 exists without jpg, extract frame 0 via ffmpeg
        if mp4_ok and not jpg_ok:
            try:
                subprocess.run(
                    ["ffmpeg", "-y", "-ss", "00:00:00.100", "-i", str(target_mp4), "-vframes", "1", "-q:v", "2", str(target_jpg)],
                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False, timeout=8
                )
                jpg_ok = target_jpg.exists() and target_jpg.stat().st_size > 1000
                if jpg_ok:
                    print(f"🎬 [Self-Healing] Extracted frame 0 from {target_mp4.name} -> {target_jpg.name}")
            except Exception:
                pass

        if not jpg_ok and not mp4_ok:
            if fallback_pool:
                src_fallback = fallback_pool[(i - 1) % len(fallback_pool)]
                shutil.copyfile(src_fallback, target_jpg)
                print(f"[Self-Healing] Populated missing Visual {i} from fallback: {src_fallback.name} -> {i}.jpg")
            else:
                # Emergency generation of typography card or solid placeholder canvas
                try:
                    from agents.typography_card import generate_typography_card
                    generate_typography_card(
                        headline_text=f"Scene {i} Key Concept",
                        output_path=str(target_jpg),
                        topic_category="general",
                        aspect_ratio=aspect_ratio,
                        subtext=f"Scene {i}",
                    )
                    print(f"[Self-Healing] Synthesized distinct typography card -> {i}.jpg")
                except Exception:
                    from PIL import Image
                    img = Image.new("RGB", (1080, 1920), color=(15, 23, 42))
                    target_jpg.parent.mkdir(parents=True, exist_ok=True)
                    img.save(target_jpg, "JPEG")
                print(f"[Self-Healing] Generated fallback slate for Visual {i} -> {i}.jpg")


def get_section_map():
    """
    Read the exact SECTION -> VISUAL -> NARRATION mapping.

    Expected format:

        SECTION 1 | VISUAL 1
        narration...

        SECTION 2 | VISUAL 2
        narration...

    Returns a list of dictionaries.
    """

    if not SECTION_MAP_FILE.exists():
        return []

    with open(
        SECTION_MAP_FILE,
        "r",
        encoding="utf-8",
    ) as file:

        text = file.read()

    pattern = re.compile(
        r"SECTION\s+(\d+)\s*\|\s*VISUAL\s+(\d+)\s*\n"
        r"(.*?)(?=\n\s*SECTION\s+\d+\s*\|\s*VISUAL\s+\d+|\Z)",
        flags=re.IGNORECASE | re.DOTALL,
    )

    sections = []

    for match in pattern.finditer(text):

        section_number = int(
            match.group(1)
        )

        visual_number = int(
            match.group(2)
        )

        narration = match.group(3).strip()

        if not narration:
            continue

        sections.append(
            {
                "section": section_number,
                "visual": visual_number,
                "narration": narration,
            }
        )

    sections.sort(
        key=lambda item: item["section"]
    )

    for idx, item in enumerate(sections, start=1):
        item["section"] = idx
        item["visual"] = idx

    return sections


# ============================================================
# TEXT NORMALIZATION
# ============================================================

def normalize_text(text):
    """
    Normalize text so section narration can be matched
    against Whisper transcription.

    Example:

        "twenty-five"
        ->
        "twenty five"

    Punctuation is removed and repeated spaces are collapsed.
    """

    text = text.lower()

    # Normalize common dash characters.
    text = text.replace(
        "–",
        " ",
    )
    text = text.replace(
        "—",
        " ",
    )
    text = text.replace(
        "-",
        " ",
    )

    # Remove punctuation, preserving alphanumeric, Telugu, and Devanagari characters
    text = re.sub(
        r"[^\w\s\u0C00-\u0C7F\u0900-\u097F]",
        " ",
        text,
    )

    # Collapse whitespace.
    text = re.sub(
        r"\s+",
        " ",
        text,
    )

    return text.strip()


def normalize_words(text):
    """
    Convert text into normalized individual words.
    """

    normalized = normalize_text(text)

    if not normalized:
        return []

    return normalized.split()


# ============================================================
# VALIDATION
# ============================================================

def validate_mapping(
    images,
    visual_plan,
    sections,
):
    """
    Make absolutely sure:

        Section 1 -> Visual 1 -> 1.jpg
        Section 2 -> Visual 2 -> 2.jpg
        ...
    """

    print()
    print("=" * 60)
    print("VALIDATING VISUAL / SECTION MAPPING")
    print("=" * 60)

    print()
    print(
        f"Images       : {len(images)}"
    )

    print(
        f"Visual plan  : {len(visual_plan)}"
    )

    print(
        f"Sections     : {len(sections)}"
    )

    # Auto-expand visual_plan if sections has more items
    if len(visual_plan) < len(sections):
        print(f"⚠️ Auto-expanding visual_plan from {len(visual_plan)} to {len(sections)} items using section text...")
        for idx in range(len(visual_plan) + 1, len(sections) + 1):
            sec_narration = sections[idx - 1].get("narration", "")
            words = sec_narration.split()[:8]
            visual_plan.append(f"Scene {idx}: " + (" ".join(words) if words else f"Visual {idx}"))

    # Auto-populate images if fewer than sections
    if len(images) < len(sections):
        print(f"⚠️ Auto-populating missing visual assets from {len(images)} to {len(sections)}...")
        ensure_visual_assets_exist(needed_count=len(sections))
        images.clear()
        images.extend(get_images())

    min_count = min(len(images), len(visual_plan), len(sections))
    if min_count < 2:
        raise RuntimeError(
            f"Too few elements to generate video: "
            f"images={len(images)}, visual_plan={len(visual_plan)}, sections={len(sections)} (minimum 2 required)."
        )

    if len(images) != min_count or len(visual_plan) != min_count or len(sections) != min_count:
        print(
            f"⚠️ Auto-reconciling count mismatch: "
            f"images={len(images)}, visual_plan={len(visual_plan)}, sections={len(sections)} -> aligning to {min_count} items."
        )
        del images[min_count:]
        del visual_plan[min_count:]
        del sections[min_count:]

        for idx, sec in enumerate(sections, start=1):
            sec["section"] = idx
            sec["visual"] = idx

    print(
        f"Aligned items: {min_count}"
    )

    for index, asset in enumerate(
        images,
        start=1,
    ):

        if asset.stem != str(index):
            raise RuntimeError(
                f"Expected Visual {index} to have stem "
                f"'{index}', but found "
                f"'{asset.name}'"
            )

    expected = list(
        range(
            1,
            min_count + 1,
        )
    )

    print()
    print("MAPPING CHECK PASSED")

    for index in expected:

        image = images[index - 1]
        section = sections[index - 1]

        print()
        print(
            f"SECTION {section['section']}"
        )

        print(
            f"VISUAL  {section['visual']}"
        )

        print(
            f"IMAGE   {image.name}"
        )

        print(
            f"NARRATION: "
            f"{section['narration'][:160]}"
        )


# ============================================================
# WHISPER TRANSCRIPTION
# ============================================================

def transcribe_audio():
    """
    Transcribe voice.mp3 using Whisper with word timestamps.

    Returns:

        {
            "text": "...",
            "segments": [...],
            "words": [...]
        }
    """

    cache_file = OUTPUT_DIR / "transcription.json"
    if cache_file.exists() and VOICE_FILE.exists():
        try:
            if cache_file.stat().st_mtime >= VOICE_FILE.stat().st_mtime:
                with open(cache_file, "r", encoding="utf-8") as f:
                    cached = json.load(f)
                cached_words = cached.get("words", [])
                if cached_words:
                    print()
                    print("=" * 60)
                    print("USING CACHED WHISPER TRANSCRIPTION")
                    print("=" * 60)
                    print(f"Whisper words loaded from cache: {len(cached_words)}")
                    return cached
        except Exception:
            pass

    print()
    print("=" * 60)
    print("WHISPER AUDIO TRANSCRIPTION")
    print("=" * 60)

    words = []
    result = {"segments": [], "text": ""}

    # Check if running in cloud container or CPU-only environment where Whisper blocks for 15+ minutes
    is_cloud = (
        os.path.exists("/mount/src")
        or any(os.environ.get(k) for k in (
            "STREAMLIT_SH_ENVIRONMENT",
            "STREAMLIT_SERVER_BASE_URL",
            "SPACE_ID",
            "RENDER",
            "DYNO",
            "AUTOTUBE_CLOUD_MODE",
        ))
    )

    has_cuda = False
    try:
        import torch
        has_cuda = torch.cuda.is_available()
    except Exception:
        pass

    if is_cloud or (not has_cuda and os.environ.get("FAST_SUBTITLES", "1") == "1"):
        print("⚡ Cloud / CPU mode active: Using instant script-based word timestamp alignment (0.01s) instead of slow CPU Whisper...")
        words = fallback_script_word_timestamps(VOICE_FILE, SCRIPT_FILE)
        result = {"segments": [], "text": "", "words": words}
    else:
        model = get_whisper_model()
        if model is not None:
            try:
                whisper_lang = "en"
                if SCRIPT_FILE.exists():
                    try:
                        with open(SCRIPT_FILE, "r", encoding="utf-8") as f:
                            script_content = f.read()
                        if re.search(r"[\u0C00-\u0C7F]", script_content):
                            whisper_lang = "te"
                        elif re.search(r"[\u0900-\u097F]", script_content):
                            whisper_lang = "hi"
                    except Exception:
                        pass

                print()
                print(f"Transcribing voice.mp3 (language={whisper_lang})...")

                result = model.transcribe(
                    str(VOICE_FILE),
                    language=whisper_lang,
                    fp16=False,
                    word_timestamps=True,
                    verbose=False,
                )

                for segment in result.get("segments", []):
                    for word in segment.get("words", []):
                        word_text = word.get("word", "").strip()
                        start = word.get("start")
                        end = word.get("end")
                        if not word_text or start is None or end is None:
                            continue

                        words.append(
                            {
                                "text": word_text,
                                "normalized": normalize_text(word_text),
                                "start": float(start),
                                "end": float(end),
                            }
                        )
            except Exception as trans_err:
                print(f"⚠️ Whisper transcription note: {trans_err}. Falling back to script-based timing...")
                words = []

    if not words:
        print("ℹ️ Using resilient script-based word timings...")
        words = fallback_script_word_timestamps(VOICE_FILE, SCRIPT_FILE)

    # Save to transcription cache for subtitle agent & video agent reuse
    try:
        with open(cache_file, "w", encoding="utf-8") as f:
            json.dump(
                {
                    "words": words,
                    "segments": result.get("segments", []),
                    "text": result.get("text", ""),
                },
                f,
            )
        print("Cached Whisper transcription: output/transcription.json")
    except Exception as cache_err:
        print(f"Cache write note: {cache_err}")

    print()
    print(
        f"Whisper words: {len(words)}"
    )

    print(
        f"Whisper text: "
        f"{result.get('text', '').strip()[:300]}"
    )

    return {
        "text": result.get(
            "text",
            "",
        ),
        "segments": result.get(
            "segments",
            [],
        ),
        "words": words,
    }


# ============================================================
# SECTION TIMESTAMP MATCHING
# ============================================================

def find_section_timestamps(
    sections,
    whisper_words,
    audio_duration,
):
    """
    Match each section narration against Whisper's
    word-level timestamps.

    This uses sequential matching because the narration
    occurs in the same order as section_map.txt.

    Returns:

        [
            {
                "section": 1,
                "visual": 1,
                "narration": "...",
                "start": 0.0,
                "end": 17.9,
            },
            ...
        ]
    """

    print()
    print("=" * 60)
    print("MATCHING SECTIONS TO WHISPER TIMESTAMPS")
    print("=" * 60)

    # --------------------------------------------------------
    # Normalize Whisper words.
    # --------------------------------------------------------

    usable_words = []

    for word in whisper_words:

        normalized = word["normalized"]

        if not normalized:
            continue

        usable_words.append(
            word
        )

    if not usable_words:
        raise RuntimeError(
            "No usable Whisper words found."
        )

    # --------------------------------------------------------
    # Build normalized narration words.
    # --------------------------------------------------------

    section_word_lists = []

    for section in sections:

        words = normalize_words(
            section["narration"]
        )

        if not words:
            words = [f"section_{section.get('section', 1)}"]

        section_word_lists.append(
            words
        )

    # --------------------------------------------------------
    # Sequential matching.
    # --------------------------------------------------------

    results = []

    search_index = 0

    for section, target_words in zip(
        sections,
        section_word_lists,
    ):

        target_count = len(
            target_words
        )

        best_start = None
        best_end = None
        best_score = 0

        # ----------------------------------------------------
        # Search for the best matching window.
        #
        # We use a slightly larger window than the exact
        # narration length because Whisper can occasionally
        # split or merge words.
        # ----------------------------------------------------

        max_window_extra = max(
            8,
            int(
                target_count * 0.20
            ),
        )

        max_window = (
            target_count
            + max_window_extra
        )

        remaining = (
            len(usable_words)
            - search_index
        )

        if remaining <= 0:
            print(
                f"Note: No remaining audio words for Section {section['section']}. "
                "Using proportional duration distribution."
            )
            remaining_sections = len(sections) - len(results)
            prev_end = results[-1]["end"] if results else 0.0
            remaining_duration = max(1.0, audio_duration - prev_end)
            fallback_duration = remaining_duration / max(1, remaining_sections)
            fallback_start = prev_end
            fallback_end = min(audio_duration, fallback_start + fallback_duration)
            results.append(
                {
                    "section": section["section"],
                    "visual": section["visual"],
                    "narration": section.get("narration", ""),
                    "start": round(fallback_start, 2),
                    "end": round(fallback_end, 2),
                    "duration": round(max(0.5, fallback_end - fallback_start), 2),
                    "words_matched": 0,
                }
            )
            continue

        # ----------------------------------------------------
        # First try exact-ish sequential matching.
        # ----------------------------------------------------

        for start_index in range(
            search_index,
            len(usable_words),
        ):

            if (
                start_index
                >= len(usable_words)
            ):
                break

            # Avoid searching infinitely far ahead.
            if (
                start_index
                - search_index
                > max_window_extra * 2
            ):
                break

            for window_size in range(
                max(
                    1,
                    target_count
                    - max_window_extra,
                ),
                min(
                    max_window,
                    len(usable_words)
                    - start_index,
                )
                + 1,
            ):

                candidate = usable_words[
                    start_index:
                    start_index + window_size
                ]

                candidate_text = [
                    item["normalized"]
                    for item in candidate
                ]

                # ------------------------------------------------
                # Compare using ordered word overlap.
                # ------------------------------------------------

                target_set = set(
                    target_words
                )

                candidate_set = set(
                    candidate_text
                )

                if not candidate_set:
                    continue

                intersection = (
                    target_set
                    & candidate_set
                )

                score = (
                    len(intersection)
                    / max(
                        1,
                        len(target_set),
                    )
                )

                # Bonus for first/last word matching.
                if (
                    candidate_text[0]
                    == target_words[0]
                ):
                    score += 0.10

                if (
                    candidate_text[-1]
                    == target_words[-1]
                ):
                    score += 0.10

                if score > best_score:

                    best_score = score

                    best_start = (
                        candidate[0]["start"]
                    )

                    best_end = (
                        candidate[-1]["end"]
                    )

                    best_match_end_index = (
                        start_index
                        + window_size
                    )

        # ----------------------------------------------------
        # If matching failed, use a fallback based on the
        # remaining audio.
        # ----------------------------------------------------

        if (
            best_start is None
            or best_end is None
            or best_score < 0.35
        ):

            print()
            print(
                f"WARNING: Weak Whisper match "
                f"for Section {section['section']} "
                f"(score={best_score:.2f})"
            )

            # Fallback:
            # Take the next proportional portion of the
            # remaining Whisper timeline.

            remaining_sections = (
                len(sections)
                - len(results)
            )

            remaining_duration = (
                audio_duration
                - (
                    results[-1]["end"]
                    if results
                    else 0.0
                )
            )

            fallback_duration = (
                remaining_duration
                / max(
                    1,
                    remaining_sections,
                )
            )

            fallback_start = (
                results[-1]["end"]
                if results
                else 0.0
            )

            best_start = fallback_start

            best_end = min(
                audio_duration,
                fallback_start
                + fallback_duration,
            )

            best_match_end_index = (
                search_index
                + target_count
            )

        # ----------------------------------------------------
        # Ensure timestamps are valid.
        # ----------------------------------------------------

        best_start = max(
            0.0,
            float(best_start),
        )

        best_end = min(
            audio_duration,
            float(best_end),
        )

        if best_end <= best_start:
            best_end = min(audio_duration, best_start + 1.0)
            if best_end <= best_start:
                best_start = max(0.0, best_end - 1.0)

        results.append(
            {
                "section": section["section"],
                "visual": section["visual"],
                "narration": section["narration"],
                "start": best_start,
                "end": best_end,
            }
        )

        print()
        print(
            f"SECTION {section['section']}"
        )

        print(
            f"VISUAL  {section['visual']}"
        )

        print(
            f"START   {best_start:.2f}s"
        )

        print(
            f"END     {best_end:.2f}s"
        )

        print(
            f"DURATION "
            f"{best_end - best_start:.2f}s"
        )

        print(
            f"MATCH SCORE: "
            f"{best_score:.2f}"
        )

        # ----------------------------------------------------
        # Continue searching after this section.
        # ----------------------------------------------------

        if (
            "best_match_end_index"
            in locals()
        ):

            search_index = max(
                search_index + 1,
                best_match_end_index,
            )

    # ========================================================
    # FORCE CLEAN CONTINUOUS TIMELINE
    # ========================================================
    #
    # Whisper matching can produce tiny gaps/overlaps.
    # We convert the matched boundaries into a clean,
    # continuous visual timeline.
    #
    # The first visual always starts at 0.
    # The last visual always ends at audio_duration.
    #
    # Internal boundaries use Whisper-derived timestamps.
    # ========================================================

    if not results:
        raise RuntimeError(
            "No section timestamps generated."
        )

    results[0]["start"] = 0.0

    for index in range(
        1,
        len(results),
    ):
        previous_end = results[index - 1]["end"]
        current_start = results[index]["start"]

        # Seamlessly bridge boundaries at the midpoint between previous end and current start
        midpoint = round((previous_end + current_start) / 2.0, 3)

        # Guarantee strictly positive duration for previous section
        if midpoint <= results[index - 1]["start"]:
            midpoint = round(results[index - 1]["start"] + 0.5, 3)

        results[index - 1]["end"] = midpoint
        results[index]["start"] = midpoint

    results[-1]["end"] = round(audio_duration, 3)
    if results[-1]["end"] <= results[-1]["start"]:
        results[-1]["start"] = round(max(0.0, results[-1]["end"] - 0.5), 3)

    # Strictly enforce exact boundary continuity across all adjacent sections
    for index in range(1, len(results)):
        results[index]["start"] = results[index - 1]["end"]

    # --------------------------------------------------------
    # Final validation.
    # --------------------------------------------------------

    for index, item in enumerate(results):
        if index > 0:
            previous = results[index - 1]
            # Auto-heal any boundary discrepancy to guarantee 100% continuity
            if abs(item["start"] - previous["end"]) > 0.001:
                item["start"] = previous["end"]

        if item["end"] <= item["start"]:
            item["end"] = round(item["start"] + 1.0, 3)

    print()
    print("=" * 60)
    print("FINAL SECTION TIMELINE")
    print("=" * 60)

    for item in results:

        print(
            f"SECTION {item['section']} "
            f"| VISUAL {item['visual']} "
            f"| "
            f"{item['start']:.2f}s → "
            f"{item['end']:.2f}s "
            f"| "
            f"{item['end'] - item['start']:.2f}s"
        )

    return results


# ============================================================
# VIDEO CREATION
# ============================================================

@autonomous_recover("video_agent")
def create_video(aspect_ratio="9:16"):

    print()
    print("=" * 60)
    print(f"AUTOTUBE AI - WHISPER TIMED VIDEO ({aspect_ratio})")
    print("=" * 60)

    # --------------------------------------------------------
    # Resolution preset
    # --------------------------------------------------------
    if aspect_ratio == "9:16":
        target_w, target_h = 1080, 1920
    elif aspect_ratio == "16:9":
        target_w, target_h = 1920, 1080
    else:
        target_w, target_h = 1080, 1080

    # --------------------------------------------------------
    # Required files
    # --------------------------------------------------------

    if not VOICE_FILE.exists():

        raise FileNotFoundError(
            f"Voice file not found: {VOICE_FILE}"
        )

    if not SCRIPT_FILE.exists():

        raise FileNotFoundError(
            f"Script file not found: {SCRIPT_FILE}"
        )

    if not VISUAL_PLAN_FILE.exists():
        if SCRIPT_FILE.exists():
            print("⚠️ Visual plan missing. Auto-generating fallback visual plan from script...")
            s_lines = [l.strip() for l in SCRIPT_FILE.read_text(encoding="utf-8").splitlines() if l.strip()]
            vp_text = "\n".join([f"Scene {i}: Visual illustration for {l[:50]}" for i, l in enumerate(s_lines, 1)])
            VISUAL_PLAN_FILE.write_text(vp_text, encoding="utf-8")
        else:
            raise FileNotFoundError(f"Visual plan not found: {VISUAL_PLAN_FILE}")

    if not SECTION_MAP_FILE.exists():
        if SCRIPT_FILE.exists():
            print("⚠️ Section map missing. Auto-generating fallback section map from script...")
            s_lines = [l.strip() for l in SCRIPT_FILE.read_text(encoding="utf-8").splitlines() if l.strip()]
            sec_text = "\n\n".join([f"SECTION {i}\n{l}" for i, l in enumerate(s_lines, 1)])
            SECTION_MAP_FILE.write_text(sec_text, encoding="utf-8")
        else:
            raise FileNotFoundError(f"Section map not found: {SECTION_MAP_FILE}")

    # --------------------------------------------------------
    # Load data with self-healing asset assurance
    # --------------------------------------------------------

    visual_plan = get_visual_plan()

    sections = get_section_map()

    needed_count = max(len(visual_plan), len(sections), 4)

    ensure_visual_assets_exist(needed_count)

    images = get_images()

    if not images:
        raise RuntimeError(
            "No numbered images found in assets/"
        )

    if not visual_plan:
        raise RuntimeError(
            "No visual concepts found."
        )

    if not sections:
        raise RuntimeError(
            "No section mapping found."
        )

    # --------------------------------------------------------
    # Validate mapping.
    # --------------------------------------------------------

    validate_mapping(
        images,
        visual_plan,
        sections,
    )

    # --------------------------------------------------------
    # Validate script.
    # --------------------------------------------------------

    with open(
        SCRIPT_FILE,
        "r",
        encoding="utf-8",
    ) as file:

        script = file.read().strip()

    if not script:

        raise RuntimeError(
            "Script is empty."
        )

    # --------------------------------------------------------
    # Load audio.
    # --------------------------------------------------------

    audio = AudioFileClip(
        str(VOICE_FILE)
    )

    audio_duration = audio.duration

    print()
    print(
        f"Voice duration: "
        f"{audio_duration:.2f} seconds"
    )

    # --------------------------------------------------------
    # Whisper.
    # --------------------------------------------------------

    transcription = transcribe_audio()

    whisper_words = transcription[
        "words"
    ]

    # --------------------------------------------------------
    # Match sections to actual speech timing.
    # --------------------------------------------------------

    timed_sections = find_section_timestamps(
        sections,
        whisper_words,
        audio_duration,
    )

    # --------------------------------------------------------
    # --------------------------------------------------------
    # Build visual clips with Ken Burns motion & dynamic pacing
    # --------------------------------------------------------

    scene_clips_dir = OUTPUT_DIR / "scene_clips"
    scene_clips_dir.mkdir(parents=True, exist_ok=True)

    print()
    print("=" * 60)
    print("BUILDING KEN BURNS & TRANSITION SCENE CLIPS")
    print("=" * 60)

    transition_dur = 0.35

    # --------------------------------------------------------
    # Creator Canvas Engine (8-10 layered scenes) vs legacy per-sentence slideshow.
    # Auto-on when data/entities/ has curated cutouts; AUTOTUBE_CANVAS=1/0 forces it.
    # --------------------------------------------------------
    use_canvas = False
    # User Requirement: 16:9 Long-Form NEVER uses Creator Canvas cards (must use cinematic documentary visuals)
    if aspect_ratio != "16:9" and target_w <= target_h:
        try:
            from agents.canvas_ladder import canvas_enabled, build_scene_clips
            use_canvas = canvas_enabled()
        except Exception as canvas_import_err:
            print(f"Creator Canvas unavailable, using legacy visuals: {canvas_import_err}")

    if use_canvas:
        print("Creator Canvas Engine: ON (scene consolidation + emotion cutouts + layered 9:16 compositing)")
        scene_clips, scene_durations, _planned_scenes = build_scene_clips(
            timed_sections=timed_sections,
            images=images,
            scene_clips_dir=scene_clips_dir,
            width=target_w,
            height=target_h,
            fps=FPS,
            transition_dur=transition_dur,
            assets_dir=ASSETS_DIR,
            overrides_path=OUTPUT_DIR / "scene_overrides.json",
        )
    else:
        motion_directions = [
            "zoom_in", "slow_cinematic_push", "pan_left", "zoom_in_tilt_up",
            "zoom_out", "pan_right", "zoom_in_tilt_down"
        ]
        dir_idx = 0
        scene_clips = []
        scene_durations = []

        # Long-Form Chapter Bumpers & Broadcast Lower-Thirds Integration (16:9)
        # Bumper cards ("అధ్యాయం 1") are STRICTLY disabled for videos < 300s, roasts, comedy, entertainment, and Bigg Boss
        chapter_bumpers_map = {}
        chapter_titles_by_sec = {}
        script_low = str(script or "").lower()
        topic_hint = ""
        try:
            if (OUTPUT_DIR / "topic.txt").exists():
                topic_hint = (OUTPUT_DIR / "topic.txt").read_text(encoding="utf-8").strip()
        except Exception:
            pass
        longform_category = f"{topic_hint} {script_low[:400]}".strip() or "general"

        if aspect_ratio == "16:9" and (OUTPUT_DIR / "chapters.json").exists():
            try:
                import json
                ch_list = json.loads((OUTPUT_DIR / "chapters.json").read_text(encoding="utf-8"))
                for ch in ch_list:
                    c_title = str(ch.get("title", "")).strip()
                    s_target = int(ch.get("section_index", 0)) + 1
                    if c_title:
                        chapter_titles_by_sec[s_target] = c_title
            except Exception as lt_ch_err:
                print(f"⚠️ Chapter lower-third map notice: {lt_ch_err}")

        is_roast_or_entertainment = any(
            k in script_low for k in ("roast", "funny", "comedy", "bigg boss", "biggboss", "sarcastic", "రోస్ట్", "కామెడీ", "బిగ్ బాస్")
        )
        should_render_bumpers = (
            aspect_ratio == "16:9"
            and (OUTPUT_DIR / "chapters.json").exists()
            and (audio_duration >= 300.0)
            and not is_roast_or_entertainment
            and os.getenv("ENABLE_CHAPTER_BUMPERS", "false").lower() in ("true", "1", "yes")
        )

        if should_render_bumpers:
            try:
                import json
                from agents.chapter_engine import render_chapter_bumper
                ch_list = json.loads((OUTPUT_DIR / "chapters.json").read_text(encoding="utf-8"))
                for ch in ch_list:
                    c_num = int(ch.get("chapter", 1))
                    c_title = str(ch.get("title", ""))
                    s_target = int(ch.get("section_index", 0)) + 1
                    bmp_p = render_chapter_bumper(
                        chapter_num=c_num,
                        title=c_title,
                        width=target_w,
                        height=target_h,
                    )
                    chapter_bumpers_map[s_target] = Path(bmp_p)
                print(f"🎬 [16:9 Director] Prepared {len(chapter_bumpers_map)} chapter title slates.")
            except Exception as ch_bmp_err:
                print(f"⚠️ Chapter bumper preparation notice: {ch_bmp_err}")
        else:
            print("🎬 [16:9 Director] Skipping chapter bumper title cards (clean authentic visuals preserved).")

        broll_budget_left = 4 if aspect_ratio == "16:9" else 0

        # Flatten timed_sections into calibrated shots
        scene_jobs = []
        for item in timed_sections:
            sec_num = item["section"]
            vis_num = item["visual"]
            start = item["start"]
            end = item["end"]
            duration = max(0.5, end - start)
            img_idx = vis_num - 1

            if img_idx < 0 or img_idx >= len(images):
                audio.close()
                raise RuntimeError(
                    f"Visual {vis_num} does not have a corresponding image."
                )

            img_path = images[img_idx]

            # Pacing Calibration: 1.8-2.2s for 9:16 Shorts, 5.0-6.5s for 16:9 Long-Form
            if aspect_ratio == "16:9":
                max_shot_len = 6.5
                target_sub_len = 5.0
            else:
                max_shot_len = 2.2
                target_sub_len = 1.8

            # Check if this section begins a new chapter
            has_bumper = (sec_num in chapter_bumpers_map)
            bumper_img = chapter_bumpers_map.get(sec_num)
            chapter_hl = chapter_titles_by_sec.get(sec_num, "")
            narration_text = item.get("narration", "")

            if duration > max_shot_len or (has_bumper and duration >= 4.0):
                num_sub = max(2, int(round(duration / target_sub_len)))
                sub_len = duration / num_sub
                for s_i in range(num_sub):
                    if s_i == 0 and has_bumper:
                        effective_img = bumper_img
                    elif s_i == 0 and aspect_ratio == "16:9" and chapter_hl:
                        effective_img = compose_lower_third_visual(
                            img_path,
                            headline=chapter_hl,
                            category=longform_category,
                            target_width=target_w,
                            target_height=target_h,
                        )
                    elif s_i > 0 and aspect_ratio == "16:9":
                        effective_img, used_broll = prepare_longform_subshot_visual(
                            base_image_path=img_path,
                            narration=narration_text,
                            section_num=sec_num,
                            sub_idx=s_i,
                            all_images=images,
                            category=longform_category,
                            target_width=target_w,
                            target_height=target_h,
                            broll_budget_left=broll_budget_left,
                        )
                        if used_broll:
                            broll_budget_left = max(0, broll_budget_left - 1)
                    else:
                        effective_img = img_path

                    scene_jobs.append({
                        "section": sec_num,
                        "visual": vis_num,
                        "image_path": effective_img,
                        "duration": sub_len,
                        "narration": narration_text,
                        "sub_idx": s_i + 1,
                        "is_chapter_bumper": (s_i == 0 and has_bumper),
                    })
            else:
                if has_bumper:
                    effective_img = bumper_img
                elif aspect_ratio == "16:9" and chapter_hl:
                    effective_img = compose_lower_third_visual(
                        img_path,
                        headline=chapter_hl,
                        category=longform_category,
                        target_width=target_w,
                        target_height=target_h,
                    )
                else:
                    effective_img = img_path

                scene_jobs.append({
                    "section": sec_num,
                    "visual": vis_num,
                    "image_path": effective_img,
                    "duration": duration,
                    "narration": narration_text,
                    "sub_idx": 1,
                    "is_chapter_bumper": has_bumper,
                })

        transition_dur = 0.35

        render_tasks = []
        for idx, job in enumerate(scene_jobs):
            is_last = (idx == len(scene_jobs) - 1)
            job_dur = job["duration"]
            # Render extra overlap frames for smooth xfade transition if not the last clip
            render_dur = job_dur + transition_dur if not is_last else job_dur

            is_hook = (idx == 0) and (aspect_ratio == "9:16")
            if job.get("is_chapter_bumper"):
                direction = "slow_cinematic_push"
            elif is_hook:
                direction = "hook_snap_zoom"
            else:
                direction = motion_directions[dir_idx % len(motion_directions)]
                dir_idx += 1

            media_input = job["image_path"]
            if media_input.suffix.lower() in (".jpg", ".jpeg", ".png", ".webp"):
                try:
                    with Image.open(media_input) as img_inspect:
                        w, h = img_inspect.size
                        orig_aspect = w / max(1, h)
                        tgt_aspect = target_w / max(1, target_h)
                        # If aspect ratio mismatch is noticeable (> 0.35 difference)
                        # Use Smart Canvas to avoid aggressive 70% cropping and provide blurred background
                        if abs(orig_aspect - tgt_aspect) > 0.35:
                            media_input = Path(render_smart_canvas_image(
                                media_input,
                                target_width=target_w,
                                target_height=target_h
                            ))
                except Exception as canvas_err:
                    print(f"Smart canvas check notice for {media_input.name}: {canvas_err}")

            try:
                mtime = media_input.stat().st_mtime
                fsize = media_input.stat().st_size
            except Exception:
                mtime = 0
                fsize = 0
            fingerprint = hashlib.md5(f"{media_input.name}_{mtime}_{fsize}_{render_dur:.2f}_{direction}_{target_w}_{target_h}_{is_hook}".encode("utf-8")).hexdigest()[:10]
            clip_filename = f"scene_{idx:03d}_sec{job['section']}_vis{job['visual']}_{direction}_{fingerprint}.mp4"
            clip_path = scene_clips_dir / clip_filename

            render_tasks.append({
                "idx": idx,
                "media_input": str(media_input.resolve()),
                "clip_path": str(clip_path.resolve()),
                "render_dur": float(render_dur),
                "job_dur": float(job_dur),
                "direction": str(direction),
                "is_hook": bool(is_hook),
                "section": int(job["section"]),
                "visual": int(job["visual"]),
                "width": int(target_w),
                "height": int(target_h),
                "fps": int(FPS),
                "media_name": media_input.name,
            })

        # Hook ensure_visual_assets_exist immediately BEFORE FFmpeg Ken Burns rendering loop
        ensure_visual_assets_exist(needed_count)

        # Verify each task input exists before launching Ken Burns workers
        for t in render_tasks:
            m_path = Path(t["media_input"])
            if not m_path.exists() or m_path.stat().st_size <= 1000:
                primary_asset = ASSETS_DIR / "1.jpg"
                if primary_asset.exists() and primary_asset.stat().st_size > 1000:
                    t["media_input"] = str(primary_asset.resolve())
                else:
                    fb_pool = sorted((ASSETS_DIR / "fallback").glob("*.jpg"))
                    if fb_pool:
                        t["media_input"] = str(fb_pool[0].resolve())

        tasks_to_render = []
        for t in render_tasks:
            cp = Path(t["clip_path"])
            if cp.exists() and cp.stat().st_size > 5000:
                print(f"⚡ [Scene Clip Cache Hit] Reusing cached scene clip for section {t['section']} visual {t['visual']}: {cp.name}")
            else:
                tasks_to_render.append(t)

        if tasks_to_render:
            import concurrent.futures
            max_workers = 1
            print(f"⚡ [Video Workers] Sequentially rendering {len(tasks_to_render)}/{len(render_tasks)} scene clips ({max_workers} worker, cool-mode FFmpeg)...")
            with concurrent.futures.ThreadPoolExecutor(max_workers=max_workers) as ex:
                list(ex.map(_render_scene_clip_process, tasks_to_render))
        else:
            print(f"⚡ [Video Acceleration] All {len(render_tasks)} scene clips found in disk cache! Zero rendering needed.")

        # Maintain strictly ordered sequence with verified disk validation
        for t in sorted(render_tasks, key=lambda x: x["idx"]):
            cp = Path(t["clip_path"])
            if not cp.exists() or cp.stat().st_size <= 1000:
                print(f"⚠️ [Scene Clip Recovery] Scene clip {cp.name} is missing or empty. Running immediate self-healing render...")
                media_p = Path(t["media_input"])
                if not media_p.exists() or media_p.stat().st_size <= 1000:
                    fb_pool = sorted((ASSETS_DIR / "fallback").glob("*.jpg"))
                    media_p = fb_pool[0] if fb_pool else (ASSETS_DIR / "1.jpg")
                try:
                    from ken_burns import prepare_scene_clip
                    prepare_scene_clip(
                        media_path=media_p,
                        output_path=cp,
                        duration_seconds=float(t["render_dur"]),
                        direction=str(t["direction"]),
                        width=int(t["width"]),
                        height=int(t["height"]),
                        fps=int(t["fps"]),
                        is_hook=bool(t["is_hook"]),
                    )
                except Exception as rec_err:
                    print(f"⚠️ Recovery render error for {cp.name}: {rec_err}")
                    valid_clips = [Path(ot["clip_path"]) for ot in render_tasks if Path(ot["clip_path"]).exists() and Path(ot["clip_path"]).stat().st_size > 5000]
                    if valid_clips:
                        shutil.copyfile(valid_clips[0], cp)

            if cp.exists() and cp.stat().st_size > 1000:
                scene_clips.append(str(cp.resolve()))
                scene_durations.append(t["job_dur"])
                print(
                    f"[{t['idx']+1}/{len(render_tasks)}] Section {t['section']} | Visual {t['visual']} | "
                    f"{t['media_name']} -> {t['direction']}{' ⚡ [VIRAL HOOK PUNCH-IN & FLASH]' if t['is_hook'] else ''} | {t['job_dur']:.2f}s (render: {t['render_dur']:.2f}s)"
                )

    if not scene_clips:
        audio.close()
        raise RuntimeError("No video clips were created.")

    # Persist actual rendered visual cut count for downstream validation/review
    try:
        (OUTPUT_DIR / "render_metrics.json").write_text(
            json.dumps({
                "visual_cuts": len(scene_clips),
                "aspect_ratio": aspect_ratio,
                "audio_duration_sec": round(float(audio_duration), 2),
            }, indent=2),
            encoding="utf-8",
        )
    except Exception:
        pass

    # --------------------------------------------------------
    # Assemble with Transitions
    # --------------------------------------------------------
    print()
    print("=" * 60)
    print("ASSEMBLING SCENES WITH DYNAMIC XFADE TRANSITIONS")
    print("=" * 60)

    raw_assembled = OUTPUT_DIR / "assembled_raw.mp4"
    assemble_with_transitions(
        scene_clips=scene_clips,
        output_path=str(raw_assembled),
        transition_duration=transition_dur,
        scene_durations=scene_durations,
    )

    # --------------------------------------------------------
    # BGM Engine with Automated Audio Ducking & Adaptive Mixing
    # --------------------------------------------------------
    mixed_audio_file = OUTPUT_DIR / "mixed_audio.wav"
    final_audio_path = VOICE_FILE
    try:
        import audio_mixer
        ch_data = None
        if (OUTPUT_DIR / "chapters.json").exists():
            try:
                import json
                ch_data = json.loads((OUTPUT_DIR / "chapters.json").read_text(encoding="utf-8"))
            except Exception:
                pass

        # Use clean voice_paced.wav ONLY when its duration matches VOICE_FILE (prevents desync & -shortest cutoffs)
        voice_clean_path = VOICE_FILE
        cand_paced = OUTPUT_DIR / "voice_paced.wav"
        if cand_paced.exists() and cand_paced.stat().st_size > 1000:
            paced_dur = get_clip_duration(cand_paced)
            if paced_dur > 0 and abs(paced_dur - audio_duration) <= 0.35:
                voice_clean_path = cand_paced
            else:
                print(f"⚠️ [Audio Sync Guard] Skipping voice_paced.wav ({paced_dur:.2f}s != voice.mp3 {audio_duration:.2f}s); using voice.mp3 to prevent cutoff/desync.")

        if aspect_ratio == "16:9" or audio_duration >= 90.0:
            print("🎵 [Audio Mixer] Using chapter-aware multi-track long-form BGM progression...")
            mixed_res = audio_mixer.mix_longform_background_music(
                voice_path=str(voice_clean_path),
                output_path=str(mixed_audio_file),
                chapters_data=ch_data,
            )
        else:
            mood_track = audio_mixer.select_mood_music()
            mixed_res = audio_mixer.mix_with_background_music(
                voice_path=str(voice_clean_path),
                music_path=mood_track,
                output_path=str(mixed_audio_file),
            )
        if mixed_res and os.path.exists(mixed_res) and os.path.getsize(mixed_res) > 1024:
            final_audio_path = Path(mixed_res)
    except Exception as bgm_err:
        print(f"⚠️ Audio mixer notice: {bgm_err}. Using voiceover directly.")

    # --------------------------------------------------------
    # Audio/Video Duration Sync Guard: NEVER allow shorter video to truncate audio mid-word
    # --------------------------------------------------------
    try:
        v_raw_dur = get_clip_duration(raw_assembled)
        a_final_dur = get_clip_duration(final_audio_path)
        if v_raw_dur > 0 and a_final_dur > 0 and (v_raw_dur + 0.05) < a_final_dur:
            pad_needed = (a_final_dur - v_raw_dur) + 0.15
            padded_raw = OUTPUT_DIR / "assembled_raw_padded.mp4"
            print(f"⚠️ [Sync Guard] Padding video tail by +{pad_needed:.2f}s ({v_raw_dur:.2f}s -> {a_final_dur + 0.15:.2f}s) so audio is never truncated.")
            r_pad = subprocess.run(
                [
                    "ffmpeg", "-y", "-i", str(raw_assembled),
                    "-vf", f"tpad=stop_mode=clone:stop_duration={pad_needed:.3f}",
                    "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p",
                    "-an", str(padded_raw),
                ],
                capture_output=True, text=True, timeout=120,
            )
            if r_pad.returncode == 0 and padded_raw.exists() and padded_raw.stat().st_size > 1000:
                shutil.move(str(padded_raw), str(raw_assembled))
    except Exception as pad_err:
        print(f"⚠️ [Sync Guard] Padding notice: {pad_err}")

    # --------------------------------------------------------
    # Multiplex Audio & Video
    # --------------------------------------------------------
    print()
    print("=" * 60)
    print("MULTIPLEXING AUDIO & VIDEO")
    print("=" * 60)

    mux_cmd = [
        "ffmpeg", "-y",
        "-i", str(raw_assembled),
        "-i", str(final_audio_path),
        "-c:v", "copy",
        "-c:a", "aac",
        "-b:a", "192k",
        "-ar", "48000",
        "-ac", "2",
        "-shortest",
        "-movflags", "+faststart",
        str(VIDEO_FILE),
    ]
    r_mux = subprocess.run(mux_cmd, capture_output=True, text=True, timeout=90)
    if r_mux.returncode != 0 or not VIDEO_FILE.exists() or VIDEO_FILE.stat().st_size == 0:
        raise RuntimeError(f"Audio/video multiplexing failed: {r_mux.stderr or 'No output file'}")

    # --------------------------------------------------------
    # Outro Call-To-Action note:
    # Managed in agents/final_video_agent.py per user's include_outro setting.
    # --------------------------------------------------------

    # --------------------------------------------------------
    # Cleanup temporary scene clips
    # --------------------------------------------------------
    try:
        shutil.rmtree(scene_clips_dir, ignore_errors=True)
        if raw_assembled.exists():
            raw_assembled.unlink(missing_ok=True)
    except Exception:
        pass

    try:
        audio.close()
    except Exception:
        pass

    # --------------------------------------------------------
    # Done.
    # --------------------------------------------------------

    print()
    print("=" * 60)
    print("VIDEO CREATED SUCCESSFULLY")
    print("=" * 60)

    print()
    print(
        f"Saved: {VIDEO_FILE}"
    )

    print(
        f"Duration: "
        f"{audio_duration:.2f}s"
    )

    print(
        f"Visuals used: "
        f"{len(scene_clips)}"
    )

    print(
        "Timing source: Whisper word timestamps"
    )

    return str(VIDEO_FILE)


# ============================================================
# MAIN
# ============================================================

if __name__ == "__main__":
    create_video()