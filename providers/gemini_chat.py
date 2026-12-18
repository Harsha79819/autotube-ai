"""
Real-Time Multimodal Gemini Chat Engine for AutoTube AI's ✨ Gemini Studio tab.
Supports multi-turn conversation, streaming responses, multi-image Vision analysis,
YouTube Channel 1 & 2 live data integration, pure spoken [SCRIPT] sanitization,
and beat-by-beat image resolution/preview.
"""

from __future__ import annotations

import os
import re
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Generator, List, Optional, Tuple

from dotenv import load_dotenv

load_dotenv(override=True)

STUDIO_MODELS = [
    "gemini-2.5-flash",
    "gemini-2.0-flash",
    "gemini-2.0-flash-lite",
    "gemini-flash-latest",
    "gemini-3.1-flash-lite",
    "gemini-2.5-pro",
]


def get_studio_api_key() -> str:
    """Returns the dedicated Gemini Studio API key, falling back to GEMINI_API_KEY."""
    load_dotenv(override=True)
    key = (os.getenv("GEMINI_STUDIO_API_KEY") or "").strip()
    if key:
        return key
    try:
        from providers.llm import get_gemini_api_key
        return (get_gemini_api_key() or "").strip()
    except Exception:
        return (os.getenv("GEMINI_API_KEY") or "").strip()


def clean_spoken_script(raw_script: str) -> str:
    """
    Strips stage directions, timestamps, and structural labels from Gemini [SCRIPT]
    so TTS never reads '(Hook: 0-5s)', 'Substance:', '[Beat 1]', or markdown out loud.
    """
    if not raw_script:
        return ""
    text = str(raw_script).strip()
    # Remove bracketed/parenthesized stage cues & timestamps e.g. (Hook: 0-5s), (Body: 5s - 5m), (Closing/CTA: 7m - 9m)
    text = re.sub(
        r"[\(\[]\s*(?:hook|opening|intro|body|main\s*content|substance|climax|twist|closing(?:/cta)?|conclusion|cta|outro|beat\s*\d*|scene\s*\d*|visual\s*\d*|voiceover|\d+\s*(?:s|m|min|sec)?\s*[-–]\s*\d+\s*(?:s|m|min|sec)?)\b[^\)\]]*[\)\]]",
        " ",
        text,
        flags=re.IGNORECASE,
    )
    # Remove line-leading labels like "Hook (0-5s):", "**Substance:**", "Beat 1:", "CTA:"
    cleaned_lines = []
    for line in text.splitlines():
        l = line.strip()
        if not l:
            continue
        l = re.sub(
            r"^(?:\*\*|\*)?\s*(?:hook|opening|intro|body|main\s*content|substance|main\s*point|climax|twist|closing(?:/cta)?|conclusion|cta|outro|narration|script|beat\s*\d*|scene\s*\d*)\b(?:\s*\([^\)]*\))?\s*[:\-–—]\s*(?:\*\*|\*)?\s*",
            "",
            l,
            flags=re.IGNORECASE,
        )
        # Strip bold/italic markdown markers and stray block quotes around segments
        l = l.replace("**", "").replace("__", "").strip()
        l = re.sub(r'(?:^|\s)"([^"]{15,})"(?=\s|$)', r' \1', l)
        l = l.strip().strip('"').strip()
        if l:
            cleaned_lines.append(l)
    out = " ".join(cleaned_lines)
    out = re.sub(r"[ \t]{2,}", " ", out).strip()
    return out


def fetch_live_channels_data() -> Dict[str, Any]:
    """
    Fetches live YouTube statistics and recent videos for Channel 1 & Channel 2
    using existing OAuth credentials.
    """
    result: Dict[str, Any] = {"channels": [], "summary_text": ""}
    try:
        from agents.youtube_agent import get_channel_credential_paths
        from analytics.channel_monitor import fetch_channel_stats, _build_youtube_service
    except Exception as e:
        result["error"] = str(e)
        return result

    summaries = []
    for ch_label in ("Channel 1 (Primary)", "Channel 2 (Secondary)"):
        try:
            token_path, secret_path = get_channel_credential_paths(ch_label)
            stats = fetch_channel_stats(ch_label, token_path, secret_path)
            recent_videos: List[Dict[str, Any]] = []
            if stats.get("status") == "healthy":
                service, _ = _build_youtube_service(token_path, secret_path)
                if service:
                    try:
                        search_resp = service.search().list(
                            forMine=True,
                            part="id,snippet",
                            type="video",
                            order="date",
                            maxResults=5,
                        ).execute()
                        vid_ids = [
                            it["id"]["videoId"]
                            for it in search_resp.get("items", [])
                            if it.get("id", {}).get("videoId")
                        ]
                        if vid_ids:
                            v_resp = service.videos().list(
                                id=",".join(vid_ids),
                                part="snippet,statistics",
                            ).execute()
                            for vit in v_resp.get("items", []):
                                vsnip = vit.get("snippet", {})
                                vstat = vit.get("statistics", {})
                                recent_videos.append({
                                    "id": vit.get("id", ""),
                                    "title": vsnip.get("title", ""),
                                    "views": int(vstat.get("viewCount", 0)),
                                    "likes": int(vstat.get("likeCount", 0)),
                                    "comments": int(vstat.get("commentCount", 0)),
                                })
                    except Exception:
                        pass
            stats["recent_videos"] = recent_videos
            result["channels"].append(stats)

            if stats.get("status") == "healthy":
                v_lines = "; ".join(
                    f"'{v['title'][:50]}' ({v['views']} views)"
                    for v in recent_videos[:4]
                )
                summaries.append(
                    f"- {stats.get('title')} [{ch_label}]: "
                    f"{stats.get('subscribers', 0):,} subs, {stats.get('total_views', 0):,} total views, "
                    f"{stats.get('video_count', 0)} videos. Recent: {v_lines or 'N/A'}"
                )
        except Exception as ch_err:
            result["channels"].append({
                "channel_name": ch_label,
                "status": "error",
                "error": str(ch_err),
                "subscribers": 0,
                "total_views": 0,
                "video_count": 0,
                "recent_videos": [],
            })

    result["summary_text"] = "\n".join(summaries)
    return result


def fetch_fresh_trending_headlines(target_channel: str = "Channel 2 (Secondary)") -> str:
    """Fetches fresh today's trending topics tailored to the selected channel, filtering out stale evictions."""
    try:
        from agents.topic_suggester import fetch_ai_topic_suggestions
        cat = "Bigg Boss Telugu" if "2" in str(target_channel) else "Tech & AI News"
        ideas = fetch_ai_topic_suggestions(category=cat, count=6) or []
        stale_kws = ("ram prasad", "ramprasad", "రామ్ ప్రసాద్", "రాంప్రసాద్", "sudheer", "సుధీర్", "aman", "అమన్", "vamsi", "వంశీ", "varshini", "వర్షిణి")
        fresh = [
            it for it in ideas
            if not any(sk in str(it).lower() for sk in stale_kws)
        ]
        return "\n".join(f"- {x}" for x in (fresh or ideas)[:5])
    except Exception:
        return ""


def refresh_fresh_bb10_promos(max_videos: int = 2) -> List[str]:
    """Harvests brand-new Star Maa BB10 Finale Week promo keyframes right now."""
    try:
        from tools.promo_video_harvester import harvest_trailer_and_promo_keyframes
        frames = harvest_trailer_and_promo_keyframes(
            "Star Maa Bigg Boss Telugu 10 Finale Week promo today",
            is_bb=True,
            max_videos=max_videos,
            frames_per_video=6,
        )
        return [str(p) for p in (frames or []) if Path(p).exists()]
    except Exception:
        return []


def build_studio_system_instruction(
    topic: str = "",
    aspect_ratio: str = "16:9",
    target_duration: str = "60-90s",
    language_style: str = "Telugu - తెలుగు (News & Updates)",
    news_context: str = "",
    channel_context: str = "",
    target_channel: str = "Channel 2 (Secondary)",
    fresh_headlines: str = "",
) -> str:
    """Builds the viral script + visual director system prompt for Gemini Studio."""
    today_str = datetime.now().strftime("%B %d, %Y")
    ctx_block = f"\nVERIFIED NEWS CONTEXT:\n{news_context[:2500]}" if news_context else ""
    ch_block = f"\nLINKED YOUTUBE CHANNELS (LIVE STATS & RECENT PERFORMANCE):\n{channel_context[:2000]}" if channel_context else ""
    hl_block = f"\nTODAY'S FRESH TRENDING HEADLINES ({today_str}):\n{fresh_headlines[:1500]}" if fresh_headlines else ""
    return f"""You are AutoTube's ✨ Gemini Studio AI Co-Director (specialized in viral YouTube Shorts & Long-Form Telugu/English videos).

TODAY'S DATE: {today_str}
ACTIVE PROJECT SETTINGS:
- Selected Target Channel: {target_channel}
- Topic: {topic or f'(Not set yet — suggest 3 fresh viral topics specifically for {target_channel})'}
- Format: {aspect_ratio} | Target Duration: {target_duration} | Language: {language_style}
{ch_block}
{hl_block}
{ctx_block}

CRITICAL RULES:
1. Chat naturally in Telugu, Teluglish, or English (matching the user).
2. USER TOPIC ALWAYS WINS (HIGHEST PRIORITY):
   - Whatever topic, movie, news, or script the user gives in chat (e.g., Avengers: Doomsday, Hollywood/Tollywood cinema, reviews, sports, tech, Bigg Boss, or anything else), IMMEDIATELY accept it and write `[SCRIPT]` + `[VISUALS]` strictly for THAT exact topic!
   - NEVER reject, lecture, or switch the user's topic to Bigg Boss or any other subject. Ignore any stale sidebar topic/headlines if the user introduces a different topic in their message.
3. CHANNEL SUGGESTION GUIDE (ONLY when the user asks you to suggest topics without giving one):
   - If Channel 2 (Secondary - Viral Talks With Me): Suggest fresh Cinema/Hollywood/Tollywood buzz & reviews, Viral Talks, Facts/Mysteries, Trending Debates, or Bigg Boss Telugu 10 GRAND FINALE WEEK (Active Top 5 Finalists ONLY: Ramakrishna, Jabardasth Naresh, Debjani Modak, Mukesh Gowda, Thrigun — never evicted contestants like Ram Prasad/Aman/Sudheer/Vamsi/Varshini).
   - If Channel 1 (Primary): Focus on breaking Tech/AI, Smartphones, Science/Space mysteries, or AP/TS/India current news.
4. Whenever generating or refining a script/visuals, output BOTH blocks:

[SCRIPT]
(PURE SPOKEN NARRATION ONLY! Strictly FORBIDDEN to include labels like '(Hook: 0-5s)', '(Body: 5s - 5m)', '(Substance)', '(Closing/CTA)', '[Intro]', 'Beat 1:', 'CTA:', or markdown '**'. Every single word inside [SCRIPT] is read aloud verbatim by TTS! Start immediately with a punchy curiosity-gap hook, pack concrete verified facts/numbers/outcomes with ZERO empty filler hype, and end with a crisp closing CTA.)
[/SCRIPT]

[VISUALS]
1. Scene 1 specific, high-impact visual matching the user's exact topic (e.g., exact actor/character/event/movie/subject name, or 'Uploaded Image 1' if using an uploaded image)
2. Scene 2 specific visual matching Scene 2 narration...
...
[/VISUALS]

5. If the user uploads images, inspect EVERY uploaded image and map them explicitly to [VISUALS] beats (e.g. 'Uploaded Image 1: ...')."""


def stream_gemini_studio_chat(
    chat_history: List[Dict[str, Any]],
    user_message: str,
    uploaded_images: Optional[List[Dict[str, Any]]] = None,
    topic: str = "",
    aspect_ratio: str = "16:9",
    target_duration: str = "60-90s",
    language_style: str = "Telugu - తెలుగు (News & Updates)",
    news_context: str = "",
    channel_context: str = "",
    target_channel: str = "Channel 2 (Secondary)",
    fresh_headlines: str = "",
) -> Generator[str, None, None]:
    """
    Streams a real-time Gemini response using google.genai.
    `uploaded_images` is a list of {"name": str, "bytes": bytes, "mime_type": str}.
    """
    from google import genai
    from google.genai import types

    api_key = get_studio_api_key()
    if not api_key:
        raise RuntimeError("GEMINI_STUDIO_API_KEY is missing. Please add your Gemini API key.")

    client = genai.Client(api_key=api_key)
    sys_inst = build_studio_system_instruction(
        topic=topic,
        aspect_ratio=aspect_ratio,
        target_duration=target_duration,
        language_style=language_style,
        news_context=news_context,
        channel_context=channel_context,
        target_channel=target_channel,
        fresh_headlines=fresh_headlines,
    )

    contents: List[Any] = []
    for msg in (chat_history or [])[-10:]:
        role = "user" if msg.get("role") == "user" else "model"
        txt = str(msg.get("content") or "").strip()
        if txt:
            contents.append(types.Content(role=role, parts=[types.Part.from_text(text=txt)]))

    curr_parts: List[Any] = []
    if uploaded_images:
        for idx, img in enumerate(uploaded_images, 1):
            curr_parts.append(
                types.Part.from_text(text=f"[Uploaded Image {idx}: {img.get('name', f'image_{idx}.jpg')}]")
            )
            curr_parts.append(
                types.Part.from_bytes(
                    data=img["bytes"],
                    mime_type=img.get("mime_type") or "image/jpeg",
                )
            )
    curr_parts.append(types.Part.from_text(text=user_message))
    contents.append(types.Content(role="user", parts=curr_parts))

    api_keys_to_try = [api_key]
    fallback_gem_key = (os.getenv("GEMINI_API_KEY") or "").strip()
    if fallback_gem_key and fallback_gem_key not in api_keys_to_try:
        api_keys_to_try.append(fallback_gem_key)

    last_err: Optional[Exception] = None
    for key_idx, active_key in enumerate(api_keys_to_try):
        active_client = client if key_idx == 0 else genai.Client(api_key=active_key)
        for model_name in STUDIO_MODELS:
            for attempt in range(2):
                try:
                    stream = active_client.models.generate_content_stream(
                        model=model_name,
                        contents=contents,
                        config=types.GenerateContentConfig(
                            system_instruction=sys_inst,
                            temperature=0.8,
                        ),
                    )
                    emitted = False
                    for chunk in stream:
                        chunk_text = getattr(chunk, "text", None)
                        if chunk_text:
                            emitted = True
                            yield chunk_text
                    if emitted:
                        return
                except Exception as err:
                    last_err = err
                    err_str = str(err)
                    if attempt == 0 and ("503" in err_str or "UNAVAILABLE" in err_str or "429" in err_str):
                        time.sleep(1.0)
                        continue
                    break

    # Automatic Groq Backup Fallback when Gemini has high-demand 503/429 outages
    groq_key = (os.getenv("GROQ_API_KEY") or "").strip()
    if groq_key:
        try:
            from groq import Groq

            g_client = Groq(api_key=groq_key)
            groq_msgs: List[Dict[str, str]] = [{"role": "system", "content": sys_inst}]
            for msg in (chat_history or [])[-10:]:
                r = "user" if msg.get("role") == "user" else "assistant"
                t = str(msg.get("content") or "").strip()
                if t:
                    groq_msgs.append({"role": r, "content": t})
            img_note = ""
            if uploaded_images:
                img_names = ", ".join(img.get("name", f"image_{i}") for i, img in enumerate(uploaded_images, 1))
                img_note = f"\n[Uploaded Images: {img_names}]"
            groq_msgs.append({"role": "user", "content": f"{user_message}{img_note}"})

            for groq_model in ("llama-3.3-70b-versatile", "llama-3.1-8b-instant"):
                try:
                    g_stream = g_client.chat.completions.create(
                        model=groq_model,
                        messages=groq_msgs,
                        temperature=0.8,
                        stream=True,
                    )
                    emitted = False
                    for chunk in g_stream:
                        delta = chunk.choices[0].delta.content if chunk.choices else None
                        if delta:
                            emitted = True
                            yield delta
                    if emitted:
                        return
                except Exception as g_err:
                    last_err = g_err
                    continue
        except Exception as groq_init_err:
            last_err = groq_init_err

    raise RuntimeError(f"Gemini Studio API failed across models ({STUDIO_MODELS}): {last_err}")


def parse_script_and_visuals(response_text: str) -> Tuple[str, List[str]]:
    """Extracts clean spoken [SCRIPT] and [VISUALS] list from Gemini output."""
    text = str(response_text or "")
    script = ""
    visuals: List[str] = []

    m_sc = re.search(r"\[SCRIPT\]\s*(.*?)\s*\[/SCRIPT\]", text, flags=re.DOTALL | re.IGNORECASE)
    if m_sc:
        script = clean_spoken_script(m_sc.group(1))

    m_vis = re.search(r"\[VISUALS\]\s*(.*?)\s*\[/VISUALS\]", text, flags=re.DOTALL | re.IGNORECASE)
    if m_vis:
        raw_lines = [l.strip() for l in m_vis.group(1).splitlines() if l.strip()]
        for l in raw_lines:
            cleaned = re.sub(r"^\d+[\.\)]\s*", "", l).strip()
            if cleaned:
                visuals.append(cleaned)

    return script, visuals


def resolve_preview_images_for_visuals(
    visuals: List[str],
    uploaded_paths: Optional[List[str]] = None,
    topic: str = "",
    fresh_promo_paths: Optional[List[str]] = None,
) -> List[Dict[str, str]]:
    """
    Maps each [VISUALS] beat to an actual local preview image (uploaded image,
    freshly harvested BB10 promo frames, active Top 5 contestant photos, or cached keyframes)
    while filtering out eliminated contestant galleries.
    """
    root = Path(__file__).resolve().parent.parent
    up_list = [p for p in (uploaded_paths or []) if p and Path(p).exists()]
    fresh_list = [p for p in (fresh_promo_paths or []) if p and Path(p).exists()]
    resolved: List[Dict[str, str]] = []
    used_paths = set()
    evicted_slugs = ("ramprasad", "ram_prasad", "sudheer", "aman", "varshini", "vamsi", "jhansi", "rohit", "shalini", "charan", "chaithra", "krishnudu", "srishti", "neethu", "swetha")

    try:
        from agents.image_agent import find_local_contestant_image
    except Exception:
        find_local_contestant_image = None

    try:
        from utils.season_guard import is_bigg_boss_topic
        is_bb = is_bigg_boss_topic(f"{topic} {' '.join(visuals)}")
    except Exception:
        is_bb = False

    kf_cands = list(fresh_list)
    if is_bb:
        kf_dir = root / "data" / "cache" / "keyframes"
        if kf_dir.exists():
            for p in sorted(kf_dir.glob("yt_*.jpg"), key=lambda x: x.stat().st_mtime, reverse=True):
                sp = str(p)
                if p.stat().st_size > 5000 and sp not in kf_cands:
                    kf_cands.append(sp)

    for idx, desc in enumerate(visuals, 1):
        chosen = ""
        m_up = re.search(r"(?:uploaded\s*)?image\s*(\d+)", desc, flags=re.IGNORECASE)
        if m_up:
            u_idx = int(m_up.group(1)) - 1
            if 0 <= u_idx < len(up_list):
                chosen = up_list[u_idx]

        if not chosen and up_list and (idx - 1) < len(up_list):
            chosen = up_list[idx - 1]

        # Prefer freshly harvested promo frames first if user clicked Fetch Fresh BB10 Promos
        if not chosen and fresh_list:
            for fp in fresh_list:
                if fp not in used_paths:
                    chosen = fp
                    break

        if not chosen and find_local_contestant_image is not None:
            try:
                c_match = find_local_contestant_image(desc)
                if c_match and c_match[1].exists():
                    cp_low = str(c_match[1]).lower()
                    if not any(es in cp_low for es in evicted_slugs) and str(c_match[1]) not in used_paths:
                        chosen = str(c_match[1])
            except Exception:
                pass

        if not chosen and kf_cands:
            for kfp in kf_cands:
                if kfp not in used_paths:
                    chosen = kfp
                    break

        if chosen:
            used_paths.add(chosen)
        resolved.append({"beat": str(idx), "desc": desc, "image_path": chosen})

    return resolved
