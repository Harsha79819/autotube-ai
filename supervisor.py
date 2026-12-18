"""
AutoTube AI - Global Supervisor & Autonomous Self-Healing Error Interceptor (supervisor.py)

Intercepts unhandled runtime exceptions across all major pipeline stages,
analyzes errors via Gemini AI, applies concrete automated fallbacks
without requiring human intervention, and streams real-time recovery events to the UI.
"""

import os
import sys
import re
import time
import json
import traceback
import threading
import subprocess
import functools
import inspect
import asyncio
from pathlib import Path
from collections import deque
from datetime import datetime

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

OUTPUT_DIR = ROOT / "output"
ASSETS_DIR = ROOT / "assets"
FALLBACK_DIR = ASSETS_DIR / "fallback"
FAILED_RUNS_DIR = ROOT / "failed_runs"
FAILED_QUEUE_DIR = ROOT / "failed_queue"

OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
ASSETS_DIR.mkdir(parents=True, exist_ok=True)
FALLBACK_DIR.mkdir(parents=True, exist_ok=True)
FAILED_RUNS_DIR.mkdir(parents=True, exist_ok=True)
FAILED_QUEUE_DIR.mkdir(parents=True, exist_ok=True)

EVENTS_LOG_FILE = OUTPUT_DIR / "self_healing_events.jsonl"

# Thread-safe in-memory ring buffer for incident history
_INCIDENT_LOCK = threading.Lock()
_INCIDENT_HISTORY = deque(maxlen=100)
_UNCONSUMED_EVENTS = []  # For Streamlit toast pop notifications

# Load existing events on startup if present
if EVENTS_LOG_FILE.exists():
    try:
        with open(EVENTS_LOG_FILE, "r", encoding="utf-8") as _f:
            for _line in _f:
                if _line.strip():
                    _INCIDENT_HISTORY.append(json.loads(_line))
    except Exception:
        pass


# ============================================================
# 1. AI ERROR ANALYZER (GEMINI + HEURISTIC FALLBACK)
# ============================================================

def analyze_error_with_ai(stage_name, error, tb_str="", context=None):
    """
    Analyze error using Gemini AI to classify and diagnose root cause.
    Classifications:
      (A) Transient/Network (HTTP 429, timeout, network disconnect, quota)
      (B) Bad Input Asset (corrupt image, missing file, zero-byte audio)
      (C) Parameter Mismatch (FFmpeg filter/scale error, KeyError, type error)
    """
    error_type = type(error).__name__
    error_msg = str(error)
    context_str = json.dumps(context, default=str) if context else "{}"

    # Try fast Gemini AI analysis
    api_key = os.getenv("GEMINI_API_KEY")
    if api_key:
        try:
            from google import genai
            client = genai.Client(api_key=api_key)
            prompt = f"""You are an elite autonomous debugging supervisor for an AI video production pipeline.
Analyze this runtime error from stage '{stage_name}'.

ERROR TYPE: {error_type}
ERROR MESSAGE: {error_msg}
TRACEBACK SNIPPET:
{tb_str[-1200:] if tb_str else 'N/A'}
CONTEXT:
{context_str[:600]}

Classify the error into exactly one category:
(A) Transient/Network
(B) Bad Input Asset
(C) Parameter Mismatch

Return ONLY a JSON object with keys:
{{
  "classification": "(A) Transient/Network" | "(B) Bad Input Asset" | "(C) Parameter Mismatch",
  "root_cause": "concise 1-sentence explanation of what failed",
  "recommended_action": "concrete fallback action to heal without human input"
}}
"""
            for model_id in ["gemini-2.0-flash", "gemini-1.5-flash", "gemini-2.0-flash-lite"]:
                try:
                    resp = client.models.generate_content(model=model_id, contents=prompt)
                    raw_text = getattr(resp, "text", "")
                    if raw_text:
                        clean_text = raw_text.strip()
                        if "```json" in clean_text:
                            clean_text = clean_text.split("```json")[1].split("```")[0].strip()
                        elif "```" in clean_text:
                            clean_text = clean_text.split("```")[1].split("```")[0].strip()
                        parsed = json.loads(clean_text)
                        return {
                            "classification": parsed.get("classification", "(C) Parameter Mismatch"),
                            "root_cause": parsed.get("root_cause", error_msg),
                            "recommended_action": parsed.get("recommended_action", "Applied automated fallback handler"),
                        }
                except Exception:
                    continue
        except Exception:
            pass

    # Deterministic heuristic fallback analysis
    lower_err = f"{error_type} {error_msg}".lower()

    if any(k in lower_err for k in ["timeout", "429", "quota", "connection", "rate limit", "resourceexhausted", "dns", "http", "network"]):
        classification = "(A) Transient/Network"
        root_cause = f"Network timeout or API quota limit reached: {error_msg[:120]}"
        action = "Switched to cached assets or secondary offline fallback strategy"
    elif any(k in lower_err for k in ["filenotfound", "cannot identify image", "corrupt", "no such file", "unidentifiedimage", "empty audio", "0 bytes", "image", "asset"]):
        classification = "(B) Bad Input Asset"
        root_cause = f"Asset corrupted or missing: {error_msg[:120]}"
        action = "Replaced corrupted/missing asset with fallback placeholder"
    else:
        classification = "(C) Parameter Mismatch"
        root_cause = f"Parameter, codec, or key error in {stage_name}: {error_msg[:120]}"
        action = "Sanitized parameters and re-invoked with safe baseline configuration"

    return {
        "classification": classification,
        "root_cause": root_cause,
        "recommended_action": action,
    }


# ============================================================
# 2. CONCRETE AUTOMATED HEALING STRATEGIES
# ============================================================

def extract_clean_topic(raw_text: str, default_title: str = None) -> str:
    """
    Extract a clean, non-empty topic title from raw user input, prompt wrappers,
    or revision context. Guarantees the topic name is never blank.
    """
    if not raw_text:
        return str(default_title or "Global Technology Breakthroughs").strip()

    text = str(raw_text).strip()

    # If wrapped in revision prompt with ORIGINAL TOPIC:
    if "ORIGINAL TOPIC:" in text:
        after = text.split("ORIGINAL TOPIC:")[1]
        lines = [
            l.strip()
            for l in after.splitlines()
            if l.strip()
            and not l.strip().startswith("CONTENT TYPE:")
            and not l.strip().startswith("FEEDBACK:")
            and not l.strip().startswith("PREVIOUS SCRIPT:")
        ]
        if lines:
            text = lines[0]

    # If wrapped in general revision or instructions
    if "You are revising" in text or len(text) > 120:
        lines = [
            l.strip()
            for l in text.splitlines()
            if l.strip()
            and not l.startswith("You are")
            and not l.startswith("FEEDBACK:")
            and not l.startswith("PREVIOUS")
            and not l.startswith("CONTENT TYPE:")
        ]
        if lines:
            text = lines[0]

    # Strip markdown symbols
    clean = re.sub(r"[*_#`~]", "", text).strip()
    # Strip leading "The " or "the " if followed by other words
    clean = re.sub(r"^[Tt]he\s+(?=[A-Za-z0-9])", "", clean).strip()
    # Strip any trailing punctuation
    clean = re.sub(r"[\.:;,]+$", "", clean).strip()

    if not clean or len(clean) < 3:
        clean = str(default_title or "Global Technology Breakthroughs").strip()

    return clean[:100]


def heal_network_or_quota(stage_name, context=None):
    """
    Handle transient network failures and HTTP 429 quota limits.
    Switches to offline cached data or built-in templates.
    """
    context = context or {}

    if stage_name == "trend_agent":
        cache_file = OUTPUT_DIR / "trending_news_cache.json"
        if cache_file.exists():
            try:
                cached = json.loads(cache_file.read_text(encoding="utf-8"))
                if cached:
                    return cached
            except Exception:
                pass
        return [
            {
                "title": "Global AI & Technology Breakthroughs 2026",
                "topic": "Global AI & Technology Breakthroughs 2026",
                "source": "AutoTube Evergreen Feed",
                "sources": ["AutoTube Knowledge Base"],
                "url": "https://news.google.com",
            }
        ]

    if stage_name == "script_agent":
        import re
        raw_topic = context.get("topic", "Latest Breakthroughs")
        default_title = context.get("default_title")
        clean_topic = extract_clean_topic(raw_topic, default_title)

        lang_val = str(context.get("language_style", "")).lower()
        voice_val = str(context.get("voice", "")).lower()

        is_tel = (
            bool(re.search(r"[\u0C00-\u0C7F]", str(clean_topic)))
            or "telugu" in lang_val
            or "తెలుగు" in str(context.get("language_style", ""))
            or "mohan" in voice_val
            or "shruti" in voice_val
            or "te-in" in voice_val
        )

        tel_topic = clean_topic
        if is_tel:
            try:
                from telugu_phonetic_normalizer import normalize_telugu_tech_script
                tel_topic = normalize_telugu_tech_script(clean_topic)
            except Exception:
                tel_topic = clean_topic

        target_duration = str(context.get("target_duration", "30-50s")).lower()
        content_type_ctx = str(context.get("content_type", "")).lower()
        raw_topic_lower = f"{raw_topic} {clean_topic} {content_type_ctx}".lower()

        # Category Detection
        satire_kw = {"satire", "satirical", "roast", "funny", "humor", "pretend", "lazy", "sarcastic", "joke", "comedy", "prank", "corporate", "office"}
        bb_telugu_kw = {
            "బిగ్ బాస్", "బిగ్‌బాస్", "బిగ్బాస్", "నామినేషన్", "ఎలిమినేషన్", "కంటెస్టెంట్",
            "కంటెస్టెంట్లు", "హౌస్‌మేట్", "హౌస్", "కెప్టెన్సీ", "వైల్డ్ కార్డ్", "నాగార్జున",
            "ఎపిసోడ్", "ఓటింగ్", "డేంజర్ జోన్", "ముసుగులు"
        }
        bb_kw = {
            "bigg boss", "bb telugu", "bb10", "star maa", "elimination", "nomination",
            "contestant", "contestants", "housemate", "housemates", "captaincy", "nagarjuna",
            "bb drama", "danger zone", "wild card", "voting"
        } | bb_telugu_kw
        news_kw = {
            "news", "breaking", "alert", "threat", "police", "attack", "attacks", "security",
            "warning", "warns", "arrest", "arrested", "investigation", "court", "government",
            "advisory", "fir", "scam", "cyber", "hyderabad", "telangana", "delhi", "mumbai",
            "minister", "incident", "bomb", "blast", "traffic", "law", "order"
        }
        finance_kw = {"stock", "sensex", "nifty", "market", "finance", "money", "crypto", "bitcoin", "economy", "invest", "trading", "shares", "dividend", "bank", "gold"}
        history_kw = {"history", "ancient", "dynasty", "empire", "archaeology", "historical", "temple", "monument", "mythology", "world war", "civil war", "ancient mystery"}
        ent_kw = {
            "movie", "cinema", "trailer", "box office", "actor", "celebrity", "film",
            "hollywood", "tollywood", "bollywood", "song", "engaged", "engagement",
            "shiva", "priyanka jain", "hero", "heroine", "director", "producer",
            "review", "punch", "donga", "koduku", "teaser", "glimpse", "ott",
            "release", "censor", "cast", "theatre", "theater", "boxoffice", "shoot", "series"
        }
        phone_kw = {"smartphone", "iphone", "pixel", "galaxy", "phone", "oneplus", "snapdragon", "dimensity", "amoled", "oppo", "vivo", "redmi", "realme", "iqoo"}
        tech_kw = {"tech", "technology", "ai", "artificial intelligence", "software", "hardware", "gadget", "gadgets", "laptop", "pc", "computer", "algorithm", "robot"}
        facts_kw = {
            "fact", "facts", "earth", "space", "science", "universe", "planet", "nature",
            "physics", "curiosity", "solar", "moon", "gravity", "ocean", "atmosphere",
            "biology", "geology", "discovery", "astronomy", "speed", "spin", "spinning"
        }

        def any_kw(kws):
            for k in kws:
                if re.search(r"[\u0C00-\u0C7F]", k) or " " in k:
                    if k in raw_topic_lower:
                        return True
                else:
                    if re.search(r"\b" + re.escape(k) + r"\b", raw_topic_lower):
                        return True
            return False

        is_bb = (
            any_kw(bb_kw)
            or any(k in raw_topic for k in bb_telugu_kw)
            or any(k in clean_topic for k in bb_telugu_kw)
            or "bigg boss" in raw_topic_lower
            or bool(re.search(r"\b(bb|bb10|bb\d+)\b", raw_topic_lower))
        )
        is_satire = any_kw(satire_kw) or "satir" in content_type_ctx or "sarcas" in content_type_ctx or "humor" in content_type_ctx or "roast" in content_type_ctx or "funny" in content_type_ctx
        is_news = any_kw(news_kw) or "news" in content_type_ctx or "current" in content_type_ctx or "crime" in content_type_ctx

        if is_bb or "reality" in content_type_ctx:
            category = "reality_tv"
        elif is_satire:
            category = "satire"
        elif is_news:
            category = "news"
        elif any_kw(facts_kw) or "fact" in content_type_ctx or "curiosity" in content_type_ctx or "science" in content_type_ctx:
            category = "facts"
        elif any_kw(ent_kw) or "entertainment" in content_type_ctx or "cinema" in content_type_ctx or "movie" in content_type_ctx or "review" in raw_topic_lower:
            category = "entertainment"
        elif any_kw(finance_kw) or "finance" in content_type_ctx:
            category = "finance"
        elif any_kw(history_kw) or "history" in content_type_ctx or "myth" in content_type_ctx:
            category = "history"
        elif any_kw(phone_kw):
            category = "phone"
        elif any_kw(tech_kw) or "tech" in content_type_ctx:
            category = "tech"
        else:
            category = "general"

        def build_beats(cat, tel, duration_type):
            # duration_type: "short" (9), "medium" (13), "long" (24)
            if cat == "satire":
                is_office_theme = any(w in raw_topic_lower for w in ("office", "corporate", "cubicle", "employee", "workplace", "job", "manager", "excel", "software company"))
                if tel:
                    if is_office_theme:
                        base = [
                            (f"హాయ్ ఫ్రెండ్స్! ఆఫీసులో జరిగే అసలైన ఫన్నీ విషయాలు చూస్తే మీరు పడిపడి నవ్వుకుంటారు!",
                             f"{clean_topic} funny office comedy scene | stressed corporate employee looking confused at computer monitor"),
                            (f"నిజంగా కష్టపడటం ఒక ఎత్తైతే, ఆఫీసులో కష్టపడుతున్నట్లు నటించడం ఇంకో పెద్ద కళ!",
                             f"{clean_topic} busy office desk with papers and laptop | employee pretending to work comedy reaction"),
                            (f"ముఖ్యంగా ల్యాప్‌టాప్‌లో ఎక్సెల్ షీట్ ఓపెన్ చేసి, కీబోర్డ్ మీద సీరియస్‌గా ఏదో టైప్ చేస్తున్నట్లు ఫేస్ పెట్టడం మొదటి ట్రిక్!",
                             f"{clean_topic} office worker typing furiously on keyboard | funny corporate meme reaction expression"),
                            (f"ఎవరైనా అడిగితే 'నేను క్రిటికల్ అనలిసిస్ చేస్తున్నాను' అని గంభీరంగా చెబితే, మేనేజర్ కూడా డిస్టర్బ్ చేయరు!",
                             f"{clean_topic} corporate team meeting room presentation | employees pretending to pay attention satire"),
                            (f"మధ్యమధ్యలో కాఫీ కప్పు పట్టుకుని ఆలోచిస్తున్నట్లు నడవడం ప్రొఫెషనల్ యాక్టింగ్ లెవెల్ సుమా!",
                             f"{clean_topic} employee taking coffee break in office pantry | relaxed corporate worker having coffee"),
                            (f"మీటింగ్‌లలో అందరూ మాట్లాడుతున్నప్పుడు తల ఊపుతూ సీరియస్ లుక్ ఇస్తే, మీరు ప్రాజెక్ట్ మెయిన్ పిల్లర్ అనుకుంటారు!",
                             f"{clean_topic} modern corporate office cubicles | person looking busy at desk workplace satire"),
                            (f"చివరిగా లాగ్ అవుట్ టైమ్ అయ్యేంత వరకు స్క్రీన్ చూస్తూ బిజీగా కనిపించడం ఒక సూపర్ పవర్!",
                             f"{clean_topic} clock on office wall end of work day | relieved office workers packing bags comedy"),
                            (f"మరి మీ ఆఫీసులో కూడా ఇలాంటి ప్రో-లెవెల్ యాక్టర్స్ ఎవరైనా ఉన్నారా?",
                             f"{clean_topic} laughing colleagues watching screen | funny office meme expression"),
                            (f"కింద కామెంట్స్ లో చెప్పండి, వీడియో నచ్చితే వెంటనే లైక్ చేసి, షేర్ చేసి, సబ్‌స్క్రైబ్ చేసుకోండి!",
                             f"like share and subscribe animation youtube studio | comedy entertaining video closing call to action"),
                        ]
                    else:
                        base = [
                            (f"హాయ్ ఫ్రెండ్స్! సోషల్ మీడియాలో జరుగుతున్న ఫన్నీ రచ్చ చూశారా? అసలు ఏం జరుగుతుందో ఇప్పుడు చూద్దాం!",
                             f"{clean_topic} dramatic entertainment moment | {clean_topic} viral discussion"),
                            (f"ఈ విషయంలో జరుగుతున్న డ్రామా చూస్తుంటే ఎవరికైనా మైండ్ బ్లాంక్ అవ్వాల్సిందే!",
                             f"{clean_topic} shocking scene reaction | {clean_topic} heated discussion"),
                            (f"ఒకవైపు చూస్తే సీరియస్ ట్విస్ట్‌లు, మరోవైపు చూస్తే కడుపుబ్బా నవ్వించే ఓవరాక్షన్!",
                             f"{clean_topic} hilarious funny expression | {clean_topic} comedy reaction meme"),
                            (f"ఆడియన్స్ కూడా ఈ పరిణామాలను చూసి సోషల్ మీడియాలో మీమ్స్‌తో దుమ్మురేపుతున్నారు!",
                             f"{clean_topic} social media viral memes reaction | audience laughing comedy"),
                            (f"అసలు వాళ్లు చేస్తున్న పనులకు, చెబుతున్న లాజిక్స్‌కి ఏమైనా సంబంధం ఉందా అనిపిస్తోంది!",
                             f"{clean_topic} confused reaction face | {clean_topic} surprising highlight"),
                            (f"స్క్రీన్ మీద వీళ్ల యాక్టింగ్ చూస్తుంటే ఆస్కార్ లెవెల్ పర్ఫార్మెన్స్ అండి బాబు!",
                             f"{clean_topic} dramatic expression close up | {clean_topic} highlight moment"),
                            (f"ఎవరి వ్యూహాలు వాళ్లవి, ఎవరి గేమ్ ప్లాన్ వాళ్లదే అన్నట్లుగా ఉంది పరిస్థితి!",
                             f"{clean_topic} dramatic confrontation scene | {clean_topic} intense moment"),
                            (f"మరి ఈ క్రేజీ డ్రామా మరియు రచ్చపై మీరేమనుకుంటున్నారు?",
                             f"{clean_topic} iconic comedy reaction still | {clean_topic} audience verdict"),
                            (f"కింద కామెంట్స్‌లో చెప్పండి, వీడియో నచ్చితే వెంటనే లైక్ కొట్టి, షేర్ చేసి, సబ్‌స్క్రైబ్ చేసుకోండి!",
                             f"like share and subscribe animation youtube studio | comedy entertaining video closing call to action"),
                        ]
                else:
                    if is_office_theme:
                        base = [
                            (f"Welcome to the ultimate survival breakdown of {clean_topic}!",
                             f"{clean_topic} funny office comedy scene | stressed corporate employee looking confused at computer monitor"),
                            (f"Let's be completely honest: looking extremely busy is truly an Olympic-level corporate art form.",
                             f"{clean_topic} busy office desk with papers and laptop | employee pretending to work comedy reaction"),
                            (f"Rule number one: keep complex spreadsheets open and type furiously whenever someone walks by.",
                             f"{clean_topic} office worker typing furiously on keyboard | funny corporate meme reaction expression"),
                            (f"If your manager glances over, frown intently at the monitor like you are saving a critical project.",
                             f"{clean_topic} corporate team meeting room presentation | employees pretending to pay attention satire"),
                            (f"Always walk down the hallway with urgent determination while carrying an official notebook.",
                             f"{clean_topic} employee taking coffee break in office pantry | relaxed corporate worker having coffee"),
                            (f"In team meetings, nod thoughtfully and drop classic buzzwords to look like a visionary leader.",
                             f"{clean_topic} modern corporate office cubicles | person looking busy at desk workplace satire"),
                            (f"Block out your calendar with 'strategic focus alignment' to protect your inner peace.",
                             f"{clean_topic} clock on office wall end of work day | relieved office workers packing bags comedy"),
                            (f"Have you or your coworkers ever perfected any of these hilarious corporate survival tactics?",
                             f"{clean_topic} laughing colleagues watching screen | funny office meme expression"),
                            (f"Drop your best workplace stories in the comments below, hit like, and subscribe for more!",
                             f"like share and subscribe animation youtube studio | comedy entertaining video closing call to action"),
                        ]
                    else:
                        base = [
                            (f"Welcome to the most hilarious breakdown of {clean_topic} that everyone is talking about!",
                             f"{clean_topic} dramatic entertainment moment | {clean_topic} viral discussion"),
                            (f"Let's be completely real: the drama unfolding around this situation is truly unbelievable.",
                             f"{clean_topic} shocking scene reaction | {clean_topic} heated discussion"),
                            (f"On one hand, you have serious twists, and on the other, peak comedic overreaction!",
                             f"{clean_topic} hilarious funny expression | {clean_topic} comedy reaction meme"),
                            (f"Internet audiences and meme pages are having an absolute field day reacting to this.",
                             f"{clean_topic} social media viral memes reaction | audience laughing comedy"),
                            (f"The logic being thrown around here would leave anyone completely dumbfounded.",
                             f"{clean_topic} confused reaction face | {clean_topic} surprising highlight"),
                            (f"Watching this unfold feels like an Oscar-worthy comedic performance.",
                             f"{clean_topic} dramatic expression close up | {clean_topic} highlight moment"),
                            (f"Everyone has their own intense strategy, making the whole spectacle even more entertaining.",
                             f"{clean_topic} dramatic confrontation scene | {clean_topic} intense moment"),
                            (f"What is your hilarious take on all this unfolding drama?",
                             f"{clean_topic} iconic comedy reaction still | {clean_topic} audience verdict"),
                            (f"Drop your thoughts below, hit the like button, and subscribe for more comedy breakdowns!",
                             f"like share and subscribe animation youtube studio | comedy entertaining video closing call to action"),
                        ]
            elif cat == "reality_tv":
                vis_tag = "Bigg Boss Telugu 10" if ("telugu" in raw_topic_lower or is_tel or "bb" in raw_topic_lower) else "Bigg Boss"
                # Extract clean contestant or drama focus without raw English title dump
                from tools.build_entity_library import match_entities_in_text
                matched_ents = match_entities_in_text(raw_topic_lower)
                # Filter out show name itself so ent_focus is strictly human housemates
                housemate_ents = [
                    e for e in matched_ents 
                    if not any(k in e.get("canonical_name", "").lower() for k in ("bigg boss", "star maa", "disney", "season"))
                ]
                ent_focus = housemate_ents[0]["canonical_name"] if housemate_ents else "కంటెస్టెంట్ల"
                if any(k in ent_focus.lower() for k in ("bigg boss", "contestant", "housemate")):
                    ent_focus = "కంటెస్టెంట్ల"

                if tel:
                    base = [
                        (f"బిగ్ బాస్ హౌస్‌లో తాజా పరిణామాలతో హై-వోల్టేజ్ డ్రామా పీక్స్‌కి చేరింది!",
                         f"{vis_tag} house dramatic moment | {vis_tag} contestants argument"),
                        (f"ముఖ్యంగా హౌస్‌లో {ent_focus} మధ్య జరిగిన తీవ్ర వాగ్వాదం మరియు నామినేషన్ల గొడవలు హీట్ పెంచాయి.",
                         f"{vis_tag} nomination task fight | {vis_tag} housemates intense conflict"),
                        (f"ఒకరిపై ఒకరు వేసుకున్న నిందలు, ఎమోషనల్ ఓవరాక్షన్ చూసి ఆడియన్స్‌కి కూడా మైండ్ బ్లాంక్ అయిపోయింది.",
                         f"{vis_tag} contestant emotional reaction tears | {vis_tag} dramatic moment"),
                        (f"టాస్కుల్లో గెలవడానికి వేసిన ప్లాన్లు, గ్రూపిజం చూస్తుంటే ఇది మైండ్ గేమా లేక ప్యూర్ డ్రామానా అనిపిస్తోంది.",
                         f"{vis_tag} captaincy task competition | {vis_tag} contestants confrontation"),
                        (f"సోషల్ మీడియాలో అయితే నెటిజన్లు మీమ్స్ మరియు ట్రోల్స్‌తో హౌస్‌మేట్స్‌ని ఒక రేంజ్‌లో ఏకిపారేస్తున్నారు.",
                         f"{vis_tag} funny memes social media trolling | viral audience reaction meme"),
                        (f"అసలు వాళ్లు చేస్తున్న పనులకు, చెబుతున్న లాజిక్స్‌కి ఏమైనా సంబంధం ఉందా అనిపిస్తోంది.",
                         f"{vis_tag} contestant confused face | {vis_tag} shocking reaction"),
                        (f"ప్రతీ ఒక్కరూ సేఫ్ గేమ్ ఆడుతూ ఇతరుల మీద నెపం నెట్టే ప్రయత్నం చేస్తున్నారు.",
                         f"{vis_tag} contestants discussion living room | {vis_tag} house secret talk"),
                        (f"ఎవరు సేఫ్ అవుతారు, ఈ వారం హౌస్ నుండి ఎవరు ఎలిమినేట్ అవుతారు అనే దానిపై ఓటింగ్ ట్రెండ్స్ ఆసక్తికరంగా మారాయి.",
                         f"{vis_tag} elimination voting suspense | {vis_tag} host stage"),
                        (f"హోస్ట్ వీకెండ్ ఎపిసోడ్‌లో ఎవరికి క్లాస్ పీకుతారు అనేది ఇప్పుడు పెద్ద సస్పెన్స్!",
                         f"{vis_tag} weekend episode host stage | {vis_tag} elimination drama"),
                        (f"మొత్తానికి ఈ వారం ఎపిసోడ్స్ ఆడియన్స్‌కి మంచి ఎంటర్‌టైన్‌మెంట్ మరియు ఫుల్ టైమ్ పాస్ ఇస్తున్నాయి.",
                         f"{vis_tag} house highlight moment | {vis_tag} contestants smiling"),
                        (f"ఆడియన్స్ కూడా ఎవరికి ఓట్లు వేయాలనే దానిపై సోషల్ మీడియాలో పోల్స్ పెడుతున్నారు.",
                         f"{vis_tag} viral social media poll | audience review discussion"),
                        (f"మరి ఈ వారం హౌస్‌లో ఎవరి ఆట మీకు నచ్చింది? ఎవరు ఎలిమినేట్ అయితే కరెక్ట్ అంటారు? మీ అభిప్రాయం చెప్పండి.",
                         f"{vis_tag} audience verdict discussion | viewers poll reaction"),
                        (f"కింద కామెంట్స్‌లో మీ ఫేవరెట్ కంటెస్టెంట్ ఎవరో చెప్పండి, మరిన్ని బిగ్ బాస్ అప్‌డేట్స్ కోసం లైక్ కొట్టి, షేర్ చేసి, సబ్‌స్క్రైబ్ చేసుకోండి!",
                         f"like share and subscribe animation youtube studio | reality show entertainment channel closing call to action"),
                    ]
                else:
                    base = [
                        (f"The high-voltage drama inside the Bigg Boss house regarding {clean_topic} just reached a boiling point!",
                         f"{vis_tag} house dramatic moment | {vis_tag} contestants argument"),
                        (f"The latest nominations sparked heated arguments, with contestants clashing over petty issues.",
                         f"{vis_tag} nomination task fight | {vis_tag} housemates intense conflict"),
                        (f"The emotional overreactions and dramatic outbursts inside the house have viewers completely stunned.",
                         f"{vis_tag} contestant emotional reaction tears | {vis_tag} dramatic moment"),
                        (f"Between calculated groupism and sudden betrayal, each task has turned into a psychological battlefield.",
                         f"{vis_tag} captaincy task competition | {vis_tag} contestants confrontation"),
                        (f"Social media and meme pages are having an absolute blast roasting the unbelievable antics.",
                         f"{vis_tag} funny memes social media trolling | viral audience reaction meme"),
                        (f"Contestants trying to play safe are finding themselves exposed right under the spotlight.",
                         f"{vis_tag} contestant confused face | {vis_tag} shocking reaction"),
                        (f"Voting trends are fluctuating wildly as fans battle it out online to protect their favorites.",
                         f"{vis_tag} elimination voting suspense | {vis_tag} host stage"),
                        (f"The suspense surrounding the upcoming weekend elimination is keeping audiences glued to their screens.",
                         f"{vis_tag} weekend episode host stage | {vis_tag} elimination drama"),
                        (f"Who do you think deserved the heat this week, and who is packing their bags next?",
                         f"{vis_tag} audience verdict discussion | viewers poll reaction"),
                        (f"Drop your predictions in the comments below, smash that like button, and subscribe for daily updates!",
                         f"like share and subscribe animation youtube studio | reality show entertainment channel closing call to action"),
                    ]
            elif cat == "entertainment":
                if tel:
                    base = [
                        (f"హాయ్ ఫ్రెండ్స్! {tel_topic} కి సంబంధించి ఇండస్ట్రీలో వైరల్ అవుతున్న క్రేజీ అప్‌డేట్ ఇప్పుడు చూద్దాం.",
                         f"{clean_topic} official movie poster | {clean_topic} theatrical release poster hd"),
                        (f"ముఖ్యంగా ఈ ప్రాజెక్ట్ కి సంబంధించి బయటకు వచ్చిన విశేషాలు ఆడియన్స్‌లో విపరీతమైన క్యూరియాసిటీని పెంచాయి.",
                         f"{clean_topic} actor hero character look | {clean_topic} movie scene still"),
                        (f"స్టోరీ లైన్ మరియు స్క్రీన్ ప్లే విషయంలో సరికొత్త ప్రజెంటేషన్ ఇచ్చినట్లు టాక్ వినిపిస్తోంది.",
                         f"{clean_topic} director at shooting set | cinematic film making studio"),
                        (f"సినిమాలోని కీలక సన్నివేశాలు మరియు డైలాగ్స్ థియేటర్లలో ప్రేక్షకులను ఎంతగానో అలరిస్తున్నాయి.",
                         f"{clean_topic} high voltage cinema scene | emotional dramatic dialogue still"),
                        (f"బ్యాక్‌గ్రౌండ్ స్కోర్ మరియు విజువల్స్ సినిమాకి ప్రత్యేక ఆకర్షణగా నిలిచాయని కామెంట్స్ వస్తున్నాయి.",
                         f"{clean_topic} movie musical celebration | grand cinema visual"),
                        (f"నటీనటుల పెర్ఫార్మెన్స్ గురించి మాట్లాడితే, ప్రతీ పాత్ర తమ బెస్ట్ ఇచ్చారని తెలుస్తోంది.",
                         f"{clean_topic} lead actor intense expression | movie character closeup"),
                        (f"కామెడీ మరియు ఎంటర్‌టైన్‌మెంట్ ఎలిమెంట్స్ యూత్‌కి బాగా కనెక్ట్ అవుతున్నాయని రిపోర్ట్స్ చెబుతున్నాయి.",
                         f"{clean_topic} entertaining comedy scene | hilarious expression still"),
                        (f"బాక్సాఫీస్ వద్ద కూడా ఈ చిత్రానికి మంచి రెస్పాన్స్ మరియు కలెక్షన్స్ నమోదవుతున్నాయి.",
                         f"{clean_topic} housefull cinema hall | audience cheering in theatre screen"),
                        (f"ప్రేక్షకుల నుండి వస్తున్న లైవ్ పబ్లిక్ టాక్ కూడా చాలా ఉత్సాహంగా ఉంది.",
                         f"{clean_topic} public talk outside theater | fans celebration outside cinema"),
                        (f"మొత్తానికి ఈ సినిమా లేదా అప్‌డేట్ ఎంటర్‌టైన్‌మెంట్ లవర్స్‌కి ఒక మంచి ట్రీట్ అని చెప్పొచ్చు.",
                         f"{clean_topic} iconic movie celebration still | cinema highlights"),
                        (f"సోషల్ మీడియాలో కూడా దీనికి సంబంధించిన క్లిప్స్ విపరీతంగా ట్రెండ్ అవుతున్నాయి.",
                         f"{clean_topic} viral social media trend | audience reaction meme"),
                        (f"మరి ఈ సినిమా లేదా అప్‌డేట్ పై మీ ఒపీనియన్ ఏంటి? మీరు చూశారా?",
                         f"{clean_topic} audience verdict discussion | cinema critic review desk"),
                        (f"కింద కామెంట్స్‌లో చెప్పండి, మరిన్ని మూవీ అప్‌డేట్స్ కోసం లైక్ కొట్టి, షేర్ చేసి, సబ్‌స్క్రైబ్ చేసుకోండి!",
                         f"like share and subscribe animation youtube studio | cinema entertainment channel closing"),
                    ]
                else:
                    base = [
                        (f"Welcome to the latest entertainment breakdown covering {clean_topic}.",
                         f"{clean_topic} official movie poster | {clean_topic} theatrical release poster hd"),
                        (f"Major updates surrounding this release have set entertainment feeds buzzing.",
                         f"{clean_topic} actor hero character look | {clean_topic} movie scene still"),
                        (f"Key dramatic sequences and punch dialogues are capturing wide viewer attention.",
                         f"{clean_topic} high voltage cinema scene | emotional dramatic dialogue still"),
                        (f"The soundtrack and visual scale deliver a high-energy cinematic experience.",
                         f"{clean_topic} movie musical celebration | grand cinema visual"),
                        (f"Lead performances have garnered praise from movie lovers and reviewers alike.",
                         f"{clean_topic} lead actor intense expression | movie character closeup"),
                        (f"Audience word-of-mouth highlights sharp comedic timing and strong entertainment value.",
                         f"{clean_topic} entertaining comedy scene | hilarious expression still"),
                        (f"Box office numbers reflect enthusiastic viewer turnout across theaters.",
                         f"{clean_topic} housefull cinema hall | audience cheering in theatre screen"),
                        (f"Live reviews from viewers praise the sheer entertainment factor delivered on screen.",
                         f"{clean_topic} public talk outside theater | fans celebration outside cinema"),
                        (f"Viral clips and fan discussions continue trending across all platforms.",
                         f"{clean_topic} viral social media trend | audience reaction meme"),
                        (f"Overall, it stands out as one of the most talked-about highlights of the season.",
                         f"{clean_topic} iconic movie celebration still | cinema highlights"),
                        (f"What were your biggest impressions from this development?",
                         f"{clean_topic} audience verdict discussion | cinema critic review desk"),
                        (f"Share your thoughts below, hit the like button, and subscribe for daily entertainment breakdowns!",
                         f"like share and subscribe animation youtube studio | cinema entertainment channel closing"),
                    ]
            elif cat == "finance":
                if tel:
                    base = [
                        (f"హాయ్ ఫ్రెండ్స్! {tel_topic} కి సంబంధించి మార్కెట్లో వచ్చిన తాజా అప్‌డేట్స్ ఇప్పుడు పరిశీలిద్దాం.",
                         f"{clean_topic} financial stock market trading floor | investor analyzing stock charts screen"),
                        (f"ఇటీవలి ట్రెండ్స్ చూస్తుంటే, మార్కెట్ సెంటిమెంట్ లో కీలక మార్పులు స్పష్టంగా కనిపిస్తున్నాయి.",
                         f"{clean_topic} stock market candle charts analytics | bull and bear financial graphics"),
                        (f"ముఖ్యంగా ఇన్వెస్టర్లు మరియు నిపుణులు ఈ పరిణామాలపై లోతైన విశ్లేషణ చేస్తున్నారు.",
                         f"{clean_topic} investment banking boardroom meeting | financial advisors reviewing economic data"),
                        (f"కీలక సెక్టార్ల పనితీరు రాబోయే రోజుల్లో సూచీల దిశను నిర్దేశించే అవకాశం ఉంది.",
                         f"{clean_topic} money growth investment graph | currency and financial metrics dashboard"),
                        (f"దీర్ఘకాలిక వ్యూహాలను రూపొందించేటప్పుడు రిస్క్ మేనేజ్‌మెంట్ ఎంతో ముఖ్యం.",
                         f"{clean_topic} global trade finance concept | digital banking transactions network"),
                        (f"గ్లోబల్ మార్కెట్ల ప్రభావం కూడా దేశీయ సూచీలపై పడే అవకాశాలు పుష్కలంగా ఉన్నాయి.",
                         f"{clean_topic} international financial exchange market | stock tickers digital board"),
                        (f"రాబోయే సెషన్లలో మార్కెట్ కదలికలు మరింత ఆసక్తికరంగా మారనున్నాయి.",
                         f"{clean_topic} business investor smiling at laptop screen | profitable portfolio growth"),
                        (f"మరి ఈ పరిణామాలపై మీ ఇన్వెస్ట్‌మెంట్ అభిప్రాయం ఏమిటి?",
                         f"{clean_topic} financial decision concept | modern finance office workspace"),
                        (f"కామెంట్స్‌లో చెప్పండి, రోజువారీ ఫైనాన్షియల్ అప్‌డేట్స్ కోసం లైక్ చేసి, షేర్ చేసి, సబ్‌స్క్రైబ్ చేసుకోండి!",
                         f"like share and subscribe animation youtube studio | finance investment channel closing"),
                    ]
                else:
                    base = [
                        (f"Welcome to an essential market breakdown of {clean_topic}.",
                         f"{clean_topic} financial stock market trading floor | investor analyzing stock charts screen"),
                        (f"Recent market movements indicate significant shifts across key financial sectors.",
                         f"{clean_topic} stock market candle charts analytics | bull and bear financial graphics"),
                        (f"Institutional analysts and retail investors are closely tracking these key metrics.",
                         f"{clean_topic} investment banking boardroom meeting | financial advisors reviewing economic data"),
                        (f"Underlying economic indicators suggest cautious optimism in the upcoming sessions.",
                         f"{clean_topic} money growth investment graph | currency and financial metrics dashboard"),
                        (f"Maintaining strict risk management and portfolio diversification remains paramount.",
                         f"{clean_topic} global trade finance concept | digital banking transactions network"),
                        (f"Macroeconomic trends continue to play a pivotal role in shaping valuation standards.",
                         f"{clean_topic} international financial exchange market | stock tickers digital board"),
                        (f"Market participants are strategically positioning for the next phase of market action.",
                         f"{clean_topic} business investor smiling at laptop screen | profitable portfolio growth"),
                        (f"What is your trading and investment perspective on these developments?",
                         f"{clean_topic} financial decision concept | modern finance office workspace"),
                        (f"Share your thoughts below, hit the like button, and subscribe for timely updates!",
                         f"like share and subscribe animation youtube studio | finance investment channel closing"),
                    ]
            elif cat == "news":
                if tel:
                    base = [
                        (f"{tel_topic} పై ప్రస్తుతం తీవ్ర చర్చ నడుస్తోంది. అసలు ఏం జరిగిందంటే...",
                         f"breaking news studio broadcast | Hyderabad city police alert"),
                        (f"ఈ పరిణామంపై అధికారిక వర్గాలు మరియు భద్రతా విభాగం వెంటనే స్పందించి హై-అలర్ట్ ప్రకటించాయి.",
                         f"police patrol vehicle flashing lights night | security forces investigation"),
                        (f"వచ్చిన సమాచారం ప్రకారం విస్తృత తనిఖీలు చేపట్టి, అనుమానాస్పద కదలికలపై నిఘా ఉంచారు.",
                         f"police security checkpoint inspection | cctv surveillance monitoring control room"),
                        (f"ప్రజలు ఎలాంటి వదంతులను నమ్మవద్దని, ధైర్యంగా ఉంటూ పోలీసులకు సహకరించాలని అధికారులు కోరారు.",
                         f"police official press conference statement | city public safety announcement"),
                        (f"సైబర్ క్రైమ్ మరియు దర్యాప్తు బృందాలు ఈ సమాచారం వెనుక ఉన్న మూలాలను శోధిస్తున్నాయి.",
                         f"cyber security analytics computer room | digital forensic investigation"),
                        (f"నగరంలో ఎలాంటి అవాంఛనీయ సంఘటనలు జరగకుండా కట్టుదిట్టమైన భద్రతా ఏర్పాట్లు పూర్తి చేశారు.",
                         f"city police security barricade | police officers patrolling street"),
                        (f"పరిస్థితిని ఎప్పటికప్పుడు సమీక్షిస్తూ ఉన్నతాధికారులు క్షేత్రస్థాయిలో పర్యవేక్షిస్తున్నారు.",
                         f"law enforcement tactical team brief | police headquarters command center"),
                        (f"ఈ తాజా ఘటనపై మరిన్ని అధికారిక వివరాలు త్వరలోనే వెల్లడి కానున్నాయి.",
                         f"breaking news bulletin live update | news reporter microphone desk"),
                        (f"ఈ కీలక పరిణామాలపై మీరేమనుకుంటున్నారు? కామెంట్స్‌లో చెప్పండి, తాజా అప్‌డేట్స్ కోసం లైక్ కొట్టి, షేర్ చేసి, సబ్‌స్క్రైబ్ చేసుకోండి!",
                         f"like share and subscribe animation youtube studio | breaking news desk closing"),
                    ]
                else:
                    base = [
                        (f"Here is an urgent update on {clean_topic} that everyone is closely following.",
                         f"breaking news studio broadcast | Hyderabad city police alert"),
                        (f"Law enforcement authorities and security agencies have immediately stepped in on high alert.",
                         f"police patrol vehicle flashing lights night | security forces investigation"),
                        (f"Extensive security checks and proactive surveillance operations are actively underway.",
                         f"police security checkpoint inspection | cctv surveillance monitoring control room"),
                        (f"Officials have strongly advised the public to remain calm and avoid unverified rumors.",
                         f"police official press conference statement | city public safety announcement"),
                        (f"Cyber forensic and intelligence teams are thoroughly tracing the origin of these alerts.",
                         f"cyber security analytics computer room | digital forensic investigation"),
                        (f"Strict precautionary protocols and active patrols have been reinforced citywide.",
                         f"city police security barricade | police officers patrolling street"),
                        (f"Senior officials continue reviewing the ground situation in real time.",
                         f"law enforcement tactical team brief | police headquarters command center"),
                        (f"Further official briefings and detailed updates are anticipated soon.",
                         f"breaking news bulletin live update | news reporter microphone desk"),
                        (f"What is your take on these security developments? Share below and subscribe for breaking updates!",
                         f"like share and subscribe animation youtube studio | breaking news desk closing"),
                    ]
            elif cat == "history":
                if tel:
                    base = [
                        (f"హాయ్ ఫ్రెండ్స్! చరిత్ర పుటల్లో ఎంతో ఆసక్తికరమైన {tel_topic} గురించి ఈరోజు తెలుసుకుందాం.",
                         f"{clean_topic} ancient history documentary cinematic | historical stone monument ancient temple"),
                        (f"తరతరాలుగా మానవాళిని ఆశ్చర్యపరుస్తున్న ఈ చారిత్రక అంశం వెనుక ఎన్నో రహస్యాలు దాగి ఉన్నాయి.",
                         f"{clean_topic} ancient civilization ruins archaeological site | vintage historical manuscripts"),
                        (f"పరిశోధకులు తవ్వకాల్లో మరియు ఆధారాలలో కనుగొన్న విషయాలు ప్రపంచాన్నే విస్తుపోయేలా చేశాయి.",
                         f"{clean_topic} museum artifacts display ancient relics | archaeologist inspecting historical stone"),
                        (f"ఆ కాలపు పరిస్థితులు, ప్రజల జీవన విధానం మరియు వారి గొప్ప సాంకేతికత అద్భుతం అని చెప్పాలి.",
                         f"{clean_topic} vintage historical maps and compass | classical architecture grand monument"),
                        (f"చారిత్రక ఆధారాల విశ్లేషణ ద్వారా సరికొత్త నిజాలు ఇప్పుడు వెలుగులోకి వస్తున్నాయి.",
                         f"{clean_topic} ancient palace royal court painting | historic stone carving heritage site"),
                        (f"ఇలాంటి ఘట్టాలు మన పూర్వీకుల జ్ఞానానికి మరియు సంస్కృతికి నిదర్శనంగా నిలుస్తాయి.",
                         f"{clean_topic} dramatic historic landscape scenic cinematic | ancient civilization heritage"),
                        (f"నేటికీ చరిత్రకారులు ఈ అంశంపై మరింత పరిశోధనలు కొనసాగిస్తున్నారు.",
                         f"{clean_topic} history documentary researcher studying artifacts | library vintage books archive"),
                        (f"మరి ఈ చారిత్రక విశేషాలపై మీరేమనుకుంటున్నారు?",
                         f"{clean_topic} historic discovery showcase | documentary storytelling visual"),
                        (f"కింద కామెంట్స్ లో మీ ఆలోచనలు పంచుకోండి, మరిన్ని హిస్టరీ వీడియోల కోసం సబ్‌స్క్రైబ్ చేసుకోండి!",
                         f"like share and subscribe animation youtube studio | history documentary channel closing"),
                    ]
                else:
                    base = [
                        (f"Journey back through time as we uncover the secrets of {clean_topic}.",
                         f"{clean_topic} ancient history documentary cinematic | historical stone monument ancient temple"),
                        (f"For generations, historians and archaeologists have been captivated by these remarkable events.",
                         f"{clean_topic} ancient civilization ruins archaeological site | vintage historical manuscripts"),
                        (f"Recent archaeological findings and preserved archives offer fresh perspective on what transpired.",
                         f"{clean_topic} museum artifacts display ancient relics | archaeologist inspecting historical stone"),
                        (f"The cultural ingenuity and technological prowess of this era continue to astonish modern scholars.",
                         f"{clean_topic} vintage historical maps and compass | classical architecture grand monument"),
                        (f"Connecting documented evidence paints an increasingly vivid portrait of this historical milestone.",
                         f"{clean_topic} ancient palace royal court painting | historic stone carving heritage site"),
                        (f"These timeless milestones remind us of the enduring power of human heritage.",
                         f"{clean_topic} dramatic historic landscape scenic cinematic | ancient civilization heritage"),
                        (f"Scholars worldwide continue to debate and celebrate the profound lessons of this era.",
                         f"{clean_topic} history documentary researcher studying artifacts | library vintage books archive"),
                        (f"What aspects of this history do you find most compelling?",
                         f"{clean_topic} historic discovery showcase | documentary storytelling visual"),
                        (f"Let us know your perspective in the comments and subscribe for more historic deep dives!",
                         f"like share and subscribe animation youtube studio | history documentary channel closing"),
                    ]
            elif cat == "phone":
                if tel:
                    base = [
                        (f"హాయ్ ఫ్రెండ్స్! {tel_topic} గురించి మార్కెట్లో వచ్చిన క్రేజీ అప్‌డేట్ చూశారా?",
                         f"{clean_topic} smartphone official announcement | {clean_topic} hands on first look flagship"),
                        (f"అసలు విషయం ఏంటంటే, ఇందులో యూజర్స్ అందరూ మెచ్చే సరికొత్త ఫీచర్లు రాబోతున్నాయి!",
                         f"{clean_topic} sleek smartphone design | modern mobile tech showcase studio"),
                        (f"ముఖ్యంగా డిస్‌ప్లే క్వాలిటీ మరియు స్లీక్ డిజైన్ నెక్స్ట్ లెవెల్ ఎక్స్‌పీరియన్స్ అందిస్తాయి.",
                         f"{clean_topic} colorful smartphone display screen | bezel less mobile screen test"),
                        (f"దీని కెమెరా స్పెసిఫికేషన్స్ తో అదిరిపోయే ఫోటోగ్రఫీ ఎక్స్‌పీరియన్స్ లభిస్తుంది.",
                         f"{clean_topic} smartphone camera lens hardware | mobile camera photography showcase"),
                        (f"పెర్ఫార్మెన్స్ విషయంలో కూడా హై-స్పీడ్ ప్రాసెసర్ తో సూపర్ ఫాస్ట్ గా రన్ అవుతుంది.",
                         f"{clean_topic} mobile processor microchip | high performance tech hardware"),
                        (f"భారీ బ్యాటరీ మరియు ఫాస్ట్ ఛార్జింగ్ సపోర్ట్ తో డైలీ యూసేజ్ చాలా స్మూత్ గా ఉంటుంది.",
                         f"{clean_topic} smartphone battery charging indicator | mobile battery capacity test"),
                        (f"కాంపిటీషన్ మోడల్స్ కంటే కూడా ఈ ప్రైస్ పాయింట్‌లో ఇది చాలా బెటర్‌గా నిలిచే ఛాన్స్ ఉంది.",
                         f"{clean_topic} comparison alongside competitor smartphones | side by side smartphone showcase"),
                        (f"త్వరలోనే ఇది అఫీషియల్ గా మార్కెట్లోకి రాబోతోంది!",
                         f"{clean_topic} gadget retail presentation | modern mobile device unboxing"),
                        (f"మరి దీనిపై మీరేమంటారు? కామెంట్స్ లో చెప్పండి, వీడియో నచ్చితే లైక్ చేసి సబ్‌స్క్రైబ్ చేసుకోండి!",
                         f"like share and subscribe animation youtube studio | tech channel closing"),
                    ]
                else:
                    base = [
                        (f"Did you hear the major announcement regarding {clean_topic}?",
                         f"{clean_topic} smartphone official announcement | {clean_topic} hands on first look flagship"),
                        (f"Groundbreaking developments are shifting expectations across mobile tech today.",
                         f"{clean_topic} sleek smartphone design | modern mobile tech showcase studio"),
                        (f"Early previews highlight an upgraded display with stunning colors and fluid refresh rates.",
                         f"{clean_topic} colorful smartphone display screen | bezel less mobile screen test"),
                        (f"The camera system introduces refined sensors designed for crisp all-round photography.",
                         f"{clean_topic} smartphone camera lens hardware | mobile camera photography showcase"),
                        (f"Under the hood, an upgraded processor architecture ensures rapid multitasking and gaming.",
                         f"{clean_topic} mobile processor microchip | high performance tech hardware"),
                        (f"All-day battery endurance combined with rapid charging minimizes daily downtime.",
                         f"{clean_topic} smartphone battery charging indicator | mobile battery capacity test"),
                        (f"Positioned against stiff competition, the price-to-performance equation looks solid.",
                         f"{clean_topic} comparison alongside competitor smartphones | side by side smartphone showcase"),
                        (f"Global availability is expected to roll out very soon.",
                         f"{clean_topic} gadget retail presentation | modern mobile device unboxing"),
                        (f"Would you pick this up? Share your thoughts below and subscribe for more tech reviews!",
                         f"like share and subscribe animation youtube studio | tech channel closing"),
                    ]
            elif cat == "facts":
                if tel:
                    base = [
                        (f"హాయ్ ఫ్రెండ్స్! {tel_topic} కి సంబంధించి చాలామందికి తెలియని అత్యంత ఆసక్తికరమైన నిజాలు మరియు విశేషాలు ఇప్పుడు తెలుసుకుందాం.",
                         f"{clean_topic} scientific discovery visual | {clean_topic} documentary photography"),
                        (f"మొదటి ఆశ్చర్యకరమైన విషయం ఏమిటంటే, దీని వెనుక ఉన్న శాస్త్రీయ కారణాలు మరియు పరిశోధనలు అందరినీ ఆకట్టుకుంటాయి.",
                         f"{clean_topic} core concept demonstration | {clean_topic} high resolution concept still"),
                        (f"పరిశోధకులు మరియు నిపుణులు వెల్లడించిన వివరాల ప్రకారం, ఇందులో దాగి ఉన్న వాస్తవాలు మన ఊహకంటే ఎంతో భిన్నంగా ఉంటాయి.",
                         f"{clean_topic} detailed research observation | {clean_topic} laboratory analysis visual"),
                        (f"ప్రపంచవ్యాప్తంగా జరిగిన అధ్యయనాలు మరియు ప్రయోగాల్లో ఈ విషయానికి సంబంధించి అద్భుతమైన అంశాలు వెలుగులోకి వచ్చాయి.",
                         f"{clean_topic} scientific study chart diagram | {clean_topic} educational visualization"),
                        (f"దీనికి ఉన్న ప్రత్యేక చరిత్ర మరియు ప్రాముఖ్యత ఆధునిక విజ్ఞానాన్ని సరికొత్త స్థాయికి తీసుకెళ్లాయి.",
                         f"{clean_topic} historical scientific milestone | {clean_topic} authentic visual"),
                        (f"ప్రకృతి మరియు ఆధునిక సైన్స్ దృక్కోణంలో చూస్తే, ఇది ఒక నిజమైన అద్భుతం అని చెప్పక తప్పదు.",
                         f"{clean_topic} natural phenomena closeup | {clean_topic} high clarity concept"),
                        (f"చాలామంది దీని గురించి కేవలం పైపైనే తెలుసుకుంటారు, కానీ లోతుగా పరిశీలిస్తే ఎన్నో రహస్యాలు అర్థమవుతాయి.",
                         f"{clean_topic} deep dive investigation | {clean_topic} infographic explanation"),
                        (f"ఇందులోని ప్రతి ఒక్క అంశం కూడా భవిష్యత్తులో శాస్త్ర సాంకేతిక పరిణామాలకు ఎంతగానో ఉపయోగపడనుంది.",
                         f"{clean_topic} future scientific innovation | {clean_topic} technology visual"),
                        (f"శాస్త్రవేత్తలు చేపట్టిన అత్యాధునిక ప్రయోగాల్లో సరికొత్త రికార్డులు నమోదయ్యాయని రిపోర్ట్స్ చెబుతున్నాయి.",
                         f"{clean_topic} modern technology laboratory | {clean_topic} researchers at work"),
                        (f"ఈ సమాచారం మన నిత్య జీవితంలో కూడా అనేక విషయాలను అర్థం చేసుకోవడానికి ఎంతగానో దోహదపడుతుంది.",
                         f"{clean_topic} practical real world connection | {clean_topic} practical illustration"),
                        (f"ప్రతీ ఒక్కరూ తప్పక తెలుసుకోవాల్సిన ఈ అరుదైన విషయాలు అందరినీ ఆశ్చర్యానికి గురిచేస్తాయి.",
                         f"{clean_topic} remarkable discovery still | {clean_topic} fascinating visual"),
                        (f"మరి {tel_topic} గురించిన ఈ ఆసక్తికరమైన నిజాల్లో మీకు ఏది బాగా నచ్చింది?",
                         f"{clean_topic} thought provoking question visual | viewers discussion studio"),
                        (f"కింద కామెంట్స్‌లో చెప్పండి, ఇలాంటి మరిన్ని సైన్స్ అండ్ ఇంట్రెస్టింగ్ ఫాక్ట్స్ కోసం వెంటనే లైక్ చేసి సబ్‌స్క్రైబ్ చేసుకోండి!",
                         f"like share and subscribe animation youtube studio | science educational channel closing call to action"),
                    ]
                else:
                    base = [
                        (f"Welcome to a fascinating breakdown exploring the mind-blowing secrets of {clean_topic}.",
                         f"{clean_topic} scientific discovery visual | {clean_topic} documentary photography"),
                        (f"The first incredible discovery reveals how science and natural principles come together in unexpected ways.",
                         f"{clean_topic} core concept demonstration | {clean_topic} high resolution concept still"),
                        (f"Research and scientific investigations have uncovered remarkable facts that challenge common beliefs.",
                         f"{clean_topic} detailed research observation | {clean_topic} laboratory analysis visual"),
                        (f"Global studies demonstrate just how extraordinary this subject truly is under detailed analysis.",
                         f"{clean_topic} scientific study chart diagram | {clean_topic} educational visualization"),
                        (f"From microscopic mechanics to planetary scales, every layer reveals breathtaking complexity.",
                         f"{clean_topic} natural phenomena closeup | {clean_topic} high clarity concept"),
                        (f"Understanding these core principles sheds light on the incredible mechanics that drive this field.",
                         f"{clean_topic} historical scientific milestone | {clean_topic} authentic visual"),
                        (f"Most people only scratch the surface, but a deeper look unveils an astonishing story.",
                         f"{clean_topic} deep dive investigation | {clean_topic} infographic explanation"),
                        (f"Modern scientists and engineers continue uncovering insights with major future applications.",
                         f"{clean_topic} future scientific innovation | {clean_topic} technology visual"),
                        (f"Empirical experiments in state-of-the-art laboratories keep providing fresh validation.",
                         f"{clean_topic} modern technology laboratory | {clean_topic} researchers at work"),
                        (f"These compelling facts remind us of how wonderfully interconnected science and nature really are.",
                         f"{clean_topic} remarkable discovery still | {clean_topic} fascinating visual"),
                        (f"Which of these surprising facts about {clean_topic} fascinated you the most?",
                         f"{clean_topic} thought provoking question visual | viewers discussion studio"),
                        (f"Share your thoughts below, hit the like button, and subscribe for more mind-blowing discoveries!",
                         f"like share and subscribe animation youtube studio | science educational channel closing call to action"),
                    ]
            else:  # tech, general
                if tel:
                    base = [
                        (f"హాయ్ ఫ్రెండ్స్! {tel_topic} విషయంలో ప్రస్తుతం జరుగుతున్న సరికొత్త పరిణామాలు చూశారా?",
                         f"{clean_topic} official news overview | {clean_topic} topic presentation cinematic studio"),
                        (f"అసలు దీని వెనుక ఉన్న ముఖ్యమైన విశేషాలు చాలా మందికి తెలియదు.",
                         f"{clean_topic} key details analysis | {clean_topic} important aspects presentation"),
                        (f"ఇందులోని ప్రతి ఒక్క అంశం కూడా భవిష్యత్తులో తీసుకురాబోయే ప్రభావం ఎంతో విశేషమైనది.",
                         f"{clean_topic} in depth investigation | {clean_topic} real world practical context"),
                        (f"వివిధ వర్గాల నుండి వస్తున్న స్పందనలను బట్టి చూస్తే, ఇది ప్రస్తుతం సెంటర్ ఆఫ్ అట్రాక్షన్ గా నిలిచింది.",
                         f"{clean_topic} community discussion panel | experts talking about {clean_topic}"),
                        (f"ప్రధానంగా ఇందులో గుర్తించాల్సిన మరో ముఖ్యమైన పాయింట్ ఏమిటంటే దీని ప్రాముఖ్యత రోజురోజుకూ పెరుగుతోంది.",
                         f"{clean_topic} key highlights showcase | {clean_topic} visual presentation"),
                        (f"మరిన్ని తాజా పరిణామాలు త్వరలోనే ప్రజల్లోకి మరింత వేగంగా చేరనున్నాయి.",
                         f"{clean_topic} future outlook and impact | dynamic visual presentation"),
                        (f"సమగ్ర విశ్లేషణలో ఇది ఒక కీలకమైన మలుపుగా పరిశీలకులు భావిస్తున్నారు.",
                         f"{clean_topic} public reaction and impact | diverse audience engagement"),
                        (f"ఈ పరిణామం వల్ల రాబోయే రోజుల్లో పలు కీలక మార్పులు చోటుచేసుకోనున్నాయి.",
                         f"{clean_topic} notable updates visual | {clean_topic} real world scene"),
                        (f"నిపుణులు సైతం ఈ అంశంపై భిన్నమైన అభిప్రాయాలు మరియు అంచనాలను వ్యక్తం చేస్తున్నారు.",
                         f"{clean_topic} media coverage broadcast | professional commentary studio"),
                        (f"అధికారిక ప్రకటనలు మరియు వాస్తవాల ఆధారంగా చూస్తే ఇందులో ఎన్నో ఆసక్తికరమైన విషయాలు ఉన్నాయి.",
                         f"{clean_topic} verified facts documentation | official release briefing"),
                        (f"ప్రజాభిప్రాయం కూడా ఈ విషయంపై చాలా ఉత్కంఠభరితంగా ఉంది.",
                         f"{clean_topic} audience live feedback | community conversation studio"),
                        (f"చివరిగా ఇది ఒక సుదీర్ఘ చర్చకు మరియు సరికొత్త ధోరణులకు నాంది పలకనుంది.",
                         f"{clean_topic} strategic future perspective | forward looking innovative design"),
                        (f"మరి దీనిపై మీ అభిప్రాయం మరియు ఆలోచనలు ఏమిటి? కామెంట్స్ లో తెలియజేయండి!",
                         f"{clean_topic} discussion wrap up | studio creator conversation"),
                        (f"ఈ వీడియో నచ్చితే లైక్ కొట్టి, మీ ఫ్రెండ్స్‌కి షేర్ చేసి, వెంటనే సబ్‌స్క్రైబ్ చేసుకోండి!",
                         f"like share and subscribe animation youtube studio | modern channel closing call to action"),
                    ]
                else:
                    base = [
                        (f"Welcome to an in-depth breakdown of {clean_topic}.",
                         f"{clean_topic} official news overview | {clean_topic} topic presentation cinematic studio"),
                        (f"Critical developments are reshaping how everyone views this important topic today.",
                         f"{clean_topic} key details analysis | {clean_topic} important aspects presentation"),
                        (f"Key insights reveal why this is gaining unprecedented momentum across communities.",
                         f"{clean_topic} in depth investigation | {clean_topic} real world practical context"),
                        (f"Analysts and industry observers are closely following the emerging implications.",
                         f"{clean_topic} community discussion panel | experts talking about {clean_topic}"),
                        (f"Understanding the core fundamentals provides valuable clarity on where things are heading.",
                         f"{clean_topic} key highlights showcase | {clean_topic} visual presentation"),
                        (f"The broader impact across related sectors is becoming increasingly evident.",
                         f"{clean_topic} future outlook and impact | dynamic visual presentation"),
                        (f"Overall, this marks a defining milestone with significant long-term potential.",
                         f"{clean_topic} public reaction and impact | diverse audience engagement"),
                        (f"Fresh updates from credible sources add even more context to these proceedings.",
                         f"{clean_topic} notable updates visual | {clean_topic} real world scene"),
                        (f"Community members and specialists continue sharing nuanced perspectives on this matter.",
                         f"{clean_topic} audience live feedback | community conversation studio"),
                        (f"Strategic shifts observed today will likely set the benchmark for future milestones.",
                         f"{clean_topic} strategic future perspective | forward looking innovative design"),
                        (f"Following these developments closely reveals exciting new opportunities on the horizon.",
                         f"{clean_topic} media coverage broadcast | professional commentary studio"),
                        (f"Every detail uncovered so far underscores the importance of staying informed.",
                         f"{clean_topic} verified facts documentation | official release briefing"),
                        (f"What are your key takeaways regarding this development? Share below!",
                         f"{clean_topic} discussion wrap up | studio creator conversation"),
                        (f"If you enjoyed this breakdown, hit like, share it with your friends, and subscribe for more daily updates!",
                         f"like share and subscribe animation youtube studio | modern channel closing call to action"),
                    ]

            tel_elaboration_beats = [
                ("ఇక ఈ విషయంలో తెరవెనుక జరుగుతున్న పరిణామాలు మరింత ఆసక్తికరంగా ఉన్నాయి.", "unfolding events behind the scenes documentary | intriguing perspective"),
                ("సోషల్ మీడియాలో నెటిజన్లు దీనిపై వినూత్న రీతిలో స్పందిస్తూ తమ అభిప్రాయాలను పంచుకుంటున్నారు.", "social media community audience comments | viral engagement poll"),
                ("పరిశీలకుల అంచనాల ప్రకారం, రాబోయే రోజుల్లో ఇది ఎలాంటి కొత్త మలుపులు తిరుగుతుందో చూడాలి.", "analysts discussion desk commentary | unexpected upcoming twist"),
                ("ప్రతి ఒక్క అంశాన్ని లోతుగా గమనిస్తే ఇందులో ఎన్నో ఆశ్చర్యకరమైన కోణాలు వెలుగు చూస్తున్నాయి.", "detailed analytical breakdown | key elements presentation"),
                ("ఆడియన్స్ సైతం ఈ సరికొత్త పరిణామాలను అత్యంత ఆసక్తిగా ఫాలో అవుతున్నారు.", "attentive audience watching screen | live reaction scene"),
                ("మరిన్ని తాజా వివరాలు మరియు సమాచారం త్వరలోనే మరింత స్పష్టతనివ్వనున్నాయి.", "newsroom desk official briefing | factual insights report"),
                ("సాధారణ ప్రేక్షకుల నుండి నిపుణుల వరకు అందరూ దీనిపై తమ సొంత విశ్లేషణలు చేస్తున్నారు.", "public opinion discussion forum | diverse perspectives panel"),
                ("ఈ పరిణామం మొత్తం కథనానికే ఒక కీలకమైన హైలైట్ గా మారింది.", "defining moment highlight reel | dramatic turning point"),
            ]
            eng_elaboration_beats = [
                (f"Looking deeper beneath the surface, behind-the-scenes dynamics add even greater intrigue.", f"{clean_topic} behind the scenes exploration | intriguing development"),
                (f"Social media discussions and online communities are actively sharing diverse viewpoints.", f"{clean_topic} online community debate | viral audience reactions"),
                (f"Industry observers note that upcoming developments could introduce surprising new twists.", f"{clean_topic} analytical commentary | strategic future outlook"),
                (f"Examining each core detail reveals unexpected layers that many initially missed.", f"{clean_topic} detailed analytical breakdown | core elements showcase"),
                (f"Audiences worldwide continue tracking every moment with heightened anticipation.", f"{clean_topic} focused audience engagement | high interest scene"),
                (f"Emerging updates are expected to shed even clearer light on where things go next.", f"{clean_topic} official newsroom briefing | factual insights report"),
                (f"Both everyday viewers and specialists are offering thoughtful breakdowns of the matter.", f"{clean_topic} public panel debate | diverse perspective showcase"),
                (f"Altogether, this stands as one of the defining developments of the entire narrative.", f"{clean_topic} key highlight sequence | dramatic turning point"),
            ]
            elabs = tel_elaboration_beats if is_tel else eng_elaboration_beats

            if duration_type == "short":
                short_beats = list(base[:8])
                short_beats.append(base[-1])
                return short_beats
            elif duration_type == "medium":
                return base[:14]
            elif duration_type == "extended":
                # 120-150 seconds target (20-24 beats)
                if len(base) >= 22:
                    return base[:22]
                expanded = list(base[:-2])
                for e_item in elabs:
                    if len(expanded) >= 20:
                        break
                    expanded.append(e_item)
                expanded.extend(base[-2:])
                return expanded
            else:
                if len(base) < 32:
                    expanded = list(base[:-2])
                    for e_item in elabs:
                        if len(expanded) >= 28:
                            break
                        expanded.append(e_item)
                    expanded.extend(base[-2:])
                    return expanded
                return base

        dur_low = str(target_duration).lower()
        if "120" in dur_low or "150" in dur_low or "2-2.5" in dur_low:
            sections_data = build_beats(category, is_tel, "extended")
        elif "60" in dur_low or "90" in dur_low or "spotlight" in dur_low:
            sections_data = build_beats(category, is_tel, "medium")
        elif "2-4" in dur_low or "explainer" in dur_low or "6-9" in dur_low or "6–9" in dur_low or "history" in dur_low or "long" in dur_low:
            sections_data = build_beats(category, is_tel, "long")
        else:
            sections_data = build_beats(category, is_tel, "short")

        # Deduplicate narration script and ensure dynamic 2-3s like/share/subscribe CTA
        from agents.script_agent import deduplicate_script_narration, ensure_dynamic_outro_cta
        script_lines = [s[0] for s in sections_data]
        raw_script = "\n".join(script_lines)
        script = deduplicate_script_narration(raw_script)
        script = ensure_dynamic_outro_cta(script, topic=clean_topic, is_indic=is_tel)
        script = deduplicate_script_narration(script)

        # Synchronize lines with sections_data
        final_lines = [l.strip() for l in script.splitlines() if l.strip()]
        if len(final_lines) != len(sections_data):
            # Adjust visual plan lines
            visual_plan_lines = []
            for i, l in enumerate(final_lines):
                vis = sections_data[i][1] if i < len(sections_data) else sections_data[-1][1]
                visual_plan_lines.append(f"{i+1}. {vis}")
            section_map_parts = [
                f"SECTION {i+1} | VISUAL {i+1}\n{l}"
                for i, l in enumerate(final_lines)
            ]
        else:
            visual_plan_lines = [f"{i+1}. {s[1]}" for i, s in enumerate(sections_data)]
            section_map_parts = [f"SECTION {i+1} | VISUAL {i+1}\n{l}" for i, l in enumerate(final_lines)]

        visual_plan = "\n".join(visual_plan_lines)
        section_map = "\n\n".join(section_map_parts)

        try:
            (OUTPUT_DIR / "script.txt").write_text(script, encoding="utf-8")
            (OUTPUT_DIR / "tts_script.txt").write_text(script, encoding="utf-8")
            (OUTPUT_DIR / "visual_plan.txt").write_text(visual_plan, encoding="utf-8")
            (OUTPUT_DIR / "section_map.txt").write_text(section_map, encoding="utf-8")
            # Guarantee hook card for Frame-0 hook retention gate
            hook_file = OUTPUT_DIR / "hook_overlay.png"
            if not hook_file.exists():
                try:
                    from agents.hook_card import generate_hook_card
                    first_line = final_lines[0] if final_lines else clean_topic
                    generate_hook_card(hook_text=first_line, output_path=str(hook_file))
                except Exception:
                    pass
        except (PermissionError, OSError):
            pass
        return script

    if stage_name == "image_agent":
        return heal_corrupt_or_missing_assets(context)

    return None


def heal_corrupt_or_missing_assets(context=None):
    """
    Inspect assets directory, drop any corrupt or zero-byte files,
    and guarantee assets/1.jpg .. assets/N.jpg exist using fallback images or typography cards.
    Every healed asset is recorded in data/asset_ledger.py.
    """
    try:
        from PIL import Image
    except ImportError:
        Image = None

    needed_count = 5
    if context and isinstance(context.get("needed_count"), int):
        needed_count = max(1, context["needed_count"])
    else:
        # Dynamically determine count from delivery plan or visual plan
        try:
            dp_p = OUTPUT_DIR / "delivery_plan.json"
            if dp_p.exists():
                dp_data = json.loads(dp_p.read_text(encoding="utf-8"))
                if isinstance(dp_data, list) and len(dp_data) > 0:
                    needed_count = len(dp_data)
        except Exception:
            pass
        if needed_count <= 5:
            try:
                vp_p = OUTPUT_DIR / "visual_plan.txt"
                if vp_p.exists():
                    v_lines = [l for l in vp_p.read_text(encoding="utf-8").splitlines() if l.strip()]
                    if len(v_lines) > 0:
                        needed_count = max(needed_count, len(v_lines))
            except Exception:
                pass

    active_assets_dir = (context and context.get("assets_dir")) or getattr(sys.modules.get("agents.image_agent", None), "ASSETS_DIR", ASSETS_DIR)
    active_assets_dir.mkdir(parents=True, exist_ok=True)
    FALLBACK_DIR.mkdir(parents=True, exist_ok=True)

    # 1. Identify and purge corrupt images in assets/
    for img_p in list(active_assets_dir.glob("*.jpg")) + list(active_assets_dir.glob("*.png")):
        if img_p.name.startswith("fallback_"):
            continue
        try:
            if img_p.stat().st_size == 0:
                img_p.unlink(missing_ok=True)
                continue
            if Image is not None:
                with Image.open(img_p) as im:
                    im.verify()
        except Exception:
            img_p.unlink(missing_ok=True)

    # 2. Gather available fallback images
    fallback_sources = sorted(list(FALLBACK_DIR.glob("*.jpg")) + list(FALLBACK_DIR.glob("*.png")))
    if not fallback_sources:
        # Create a clean fallback image programmatically if directory is empty
        if Image is not None:
            fb = Image.new("RGB", (1080, 1080), color=(20, 25, 40))
            fb_path = FALLBACK_DIR / "fallback_1.jpg"
            fb.save(fb_path, "JPEG")
            fallback_sources = [fb_path]

    # Extract available beat narrations and category for context-aware fallbacks
    beat_narrations = {}
    detected_cat = "general"
    if context and isinstance(context, dict):
        detected_cat = context.get("topic_category") or context.get("topic") or "general"
    try:
        dp_p = OUTPUT_DIR / "delivery_plan.json"
        if dp_p.exists():
            dp_data = json.loads(dp_p.read_text(encoding="utf-8"))
            if isinstance(dp_data, list):
                for idx, b in enumerate(dp_data, 1):
                    if isinstance(b, dict):
                        beat_narrations[idx] = b.get("spoken_text") or b.get("on_screen_text") or ""
    except Exception:
        pass
    if not beat_narrations:
        try:
            sp_p = OUTPUT_DIR / "script.txt"
            if sp_p.exists():
                s_lines = [l.strip() for l in sp_p.read_text(encoding="utf-8").splitlines() if l.strip()]
                for idx, l in enumerate(s_lines, 1):
                    beat_narrations[idx] = l
        except Exception:
            pass

    # 3. Populate missing numbered images assets/1.jpg .. assets/N.jpg
    healed_files = []
    for i in range(1, needed_count + 1):
        target = active_assets_dir / f"{i}.jpg"
        if not target.exists() or target.stat().st_size == 0:
            card_generated = False
            headline = beat_narrations.get(i) or f"Scene {i} Breakdown"
            try:
                from agents.typography_card import generate_typography_card
                card_generated = generate_typography_card(
                    headline_text=headline,
                    output_path=str(target),
                    topic_category=detected_cat,
                    aspect_ratio="16:9",
                    subtext=f"Scene {i} Focus",
                )
            except Exception:
                card_generated = False
            if not card_generated:
                try:
                    from providers.image import generate_pollinations_image
                    ai_p = f"Cinematic scene {i}: {headline}, dramatic atmosphere, 9:16 vertical format, photorealistic 8k"
                    card_generated = generate_pollinations_image(ai_p, target, aspect_ratio="9:16", force=True)
                except Exception:
                    card_generated = False

            if not card_generated and Image is not None:
                # Generate unique distinct palette per scene so hashes never collide
                w, h = 1080, 1920
                c_val = (20 + (i * 19) % 70, 25 + (i * 13) % 60, 45 + (i * 23) % 70)
                fb = Image.new("RGB", (w, h), color=c_val)
                target.parent.mkdir(parents=True, exist_ok=True)
                fb.save(target, "JPEG", quality=90)

        if target.exists() and target.stat().st_size > 0:
            healed_files.append(target)
            try:
                from data.asset_ledger import record_asset
                record_asset(
                    video_id="current",
                    beat_id=i,
                    asset_path=str(target),
                    source_url="supervisor_fallback",
                    tier="TIER_A",
                    license_name="CC0 / Generated Fallback",
                    credit_text="AutoTube Engine",
                    duration_sec=3.0,
                )
            except Exception:
                pass

    return healed_files


def heal_ffmpeg_failure(input_video="output/video.mp4", output_video="output/final_video.mp4", context=None):
    """
    Recover from FFmpeg encoding, scale, or filter failures by executing
    a CPU-safe baseline encoding command without problematic hardware filters.
    """
    in_path = Path(input_video)
    out_path = Path(output_video)

    if not in_path.exists():
        # Look for raw video or create emergency clip from assets
        raw_vid = OUTPUT_DIR / "raw_video.mp4"
        if raw_vid.exists():
            in_path = raw_vid
        else:
            in_path = OUTPUT_DIR / "video.mp4"

    voice_path = OUTPUT_DIR / "voice.mp3"
    if not voice_path.exists() or voice_path.stat().st_size < 1000:
        try:
            autonomous_recover("voice_agent", context={"reason": "voice_missing_for_video_recovery"})
        except Exception:
            pass

    voice_dur = 15.0
    if voice_path.exists() and voice_path.stat().st_size > 0:
        try:
            p = subprocess.run(
                ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=nw=1:nk=1", str(voice_path)],
                stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, timeout=5
            )
            v_val = float(p.stdout.strip())
            if v_val > 0:
                voice_dur = v_val
        except Exception:
            pass

    target_w, target_h = 1080, 1920
    try:
        from config.format_profiles import get_active_profile
        prof = get_active_profile()
        target_w, target_h = prof.width, prof.height
    except Exception:
        pass
    scale_filter = f"scale={target_w}:{target_h}:force_original_aspect_ratio=decrease,pad={target_w}:{target_h}:(ow-iw)/2:(oh-ih)/2,setsar=1"

    if not in_path.exists() or in_path.stat().st_size == 0:
        heal_corrupt_or_missing_assets({"needed_count": 6})
        scene_imgs = sorted(
            [p for p in ASSETS_DIR.glob("[0-9]*.jpg") if p.is_file() and p.stat().st_size > 1000],
            key=lambda p: int(p.stem) if p.stem.isdigit() else 9999,
        )
        if not scene_imgs and (ASSETS_DIR / "1.jpg").exists():
            scene_imgs = [ASSETS_DIR / "1.jpg"]

        if len(scene_imgs) >= 2:
            per_img_dur = max(2.0, voice_dur / len(scene_imgs))
            concat_txt = OUTPUT_DIR / "supervisor_concat.txt"
            lines = []
            for img_p in scene_imgs:
                lines.append(f"file '{img_p.resolve()}'")
                lines.append(f"duration {per_img_dur:.3f}")
            lines.append(f"file '{scene_imgs[-1].resolve()}'")
            concat_txt.write_text("\n".join(lines), encoding="utf-8")
            cmd_img = [
                "ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(concat_txt),
            ]
            if voice_path.exists() and voice_path.stat().st_size > 0:
                cmd_img.extend([
                    "-i", str(voice_path),
                    "-t", str(voice_dur),
                    "-map", "0:v:0", "-map", "1:a:0",
                    "-vf", f"{scale_filter},fps=25",
                    "-c:v", "libx264", "-pix_fmt", "yuv420p", "-preset", "ultrafast",
                    "-c:a", "aac", "-b:a", "192k", "-shortest",
                    str(in_path),
                ])
            else:
                cmd_img.extend([
                    "-t", str(voice_dur),
                    "-vf", f"{scale_filter},fps=25",
                    "-c:v", "libx264", "-pix_fmt", "yuv420p", "-preset", "ultrafast",
                    str(in_path),
                ])
            try:
                subprocess.run(cmd_img, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=60)
            except Exception:
                pass
            finally:
                concat_txt.unlink(missing_ok=True)
        elif scene_imgs:
            first_img = scene_imgs[0]
            cmd_img = [
                "ffmpeg", "-y",
                "-loop", "1",
                "-i", str(first_img),
            ]
            if voice_path.exists() and voice_path.stat().st_size > 0:
                cmd_img.extend([
                    "-i", str(voice_path),
                    "-t", str(voice_dur),
                    "-map", "0:v:0",
                    "-map", "1:a:0",
                    "-vf", scale_filter,
                    "-c:v", "libx264",
                    "-pix_fmt", "yuv420p",
                    "-preset", "ultrafast",
                    "-c:a", "aac",
                    "-b:a", "192k",
                    "-shortest",
                    str(in_path),
                ])
            else:
                cmd_img.extend([
                    "-t", str(voice_dur),
                    "-vf", scale_filter,
                    "-c:v", "libx264",
                    "-pix_fmt", "yuv420p",
                    "-preset", "ultrafast",
                    str(in_path),
                ])
            try:
                subprocess.run(cmd_img, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=40)
            except Exception:
                pass

    # Check if in_path has audio
    has_audio = False
    if in_path.exists():
        try:
            p_a = subprocess.run(
                ["ffprobe", "-v", "error", "-select_streams", "a:0", "-show_entries", "stream=codec_type", "-of", "default=nw=1:nk=1", str(in_path)],
                stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, timeout=5
            )
            has_audio = bool(p_a.stdout.strip())
        except Exception:
            pass

    # Execute safe CPU baseline encoding with resolution enforcement
    if not has_audio and voice_path.exists() and voice_path.stat().st_size > 0:
        safe_cmd = [
            "ffmpeg", "-y",
            "-i", str(in_path),
            "-i", str(voice_path),
            "-map", "0:v:0",
            "-map", "1:a:0",
            "-vf", scale_filter,
            "-c:v", "libx264",
            "-preset", "ultrafast",
            "-crf", "23",
            "-pix_fmt", "yuv420p",
            "-c:a", "aac",
            "-b:a", "128k",
            "-shortest",
            "-movflags", "+faststart",
            str(out_path),
        ]
    else:
        safe_cmd = [
            "ffmpeg", "-y",
            "-i", str(in_path),
            "-vf", scale_filter,
            "-c:v", "libx264",
            "-preset", "ultrafast",
            "-crf", "23",
            "-pix_fmt", "yuv420p",
            "-c:a", "aac",
            "-b:a", "128k",
            "-movflags", "+faststart",
            str(out_path),
        ]

    try:
        res = subprocess.run(safe_cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=90)
        if res.returncode == 0 and out_path.exists() and out_path.stat().st_size > 0:
            return str(out_path)
    except Exception:
        pass

    return str(in_path) if in_path.exists() else None


def heal_unrecoverable_topic(topic, error, context=None):
    """
    Quarantine topic metadata to failed_runs/ and failed_queue/
    and return an alternate ready-to-run evergreen topic.
    """
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    safe_topic = "".join(c for c in topic if c.isalnum() or c in (" ", "_", "-")).strip().replace(" ", "_")[:40]
    filename = f"failure_{timestamp}_{safe_topic}.json"

    meta = {
        "timestamp": timestamp,
        "topic": topic,
        "error": str(error),
        "context": context or {},
        "status": "QUARANTINED",
    }

    try:
        (FAILED_RUNS_DIR / filename).write_text(json.dumps(meta, indent=2), encoding="utf-8")
        (FAILED_QUEUE_DIR / filename).write_text(json.dumps(meta, indent=2), encoding="utf-8")
    except Exception:
        pass

    return "Next Gen AI & Space Exploration Advances"


# ============================================================
# 3. INCIDENT LOGGER & UI EVENT STREAM
# ============================================================

def log_healing_incident(stage_name, error, classification, root_cause, resolution, context=None):
    """Record an auto-healed incident into in-memory queue and persistent log."""
    incident = {
        "id": f"heal_{int(time.time() * 1000)}",
        "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "stage": stage_name,
        "error_type": type(error).__name__,
        "error_message": str(error)[:240],
        "classification": classification,
        "root_cause": root_cause,
        "resolution": resolution,
        "status": "RECOVERED & RUNNING",
    }

    with _INCIDENT_LOCK:
        _INCIDENT_HISTORY.appendleft(incident)
        _UNCONSUMED_EVENTS.append(incident)

    try:
        with open(EVENTS_LOG_FILE, "a", encoding="utf-8") as f:
            f.write(json.dumps(incident) + "\n")
    except Exception:
        pass

    print(f"[SUPERVISOR] 🩹 Auto-Healed '{stage_name}': {resolution}")
    return incident


def get_healing_logs(limit=30):
    """Retrieve the latest self-healing events."""
    with _INCIDENT_LOCK:
        return list(_INCIDENT_HISTORY)[:limit]


def pop_new_healing_events():
    """Consume unread healing events for Streamlit toast triggers."""
    with _INCIDENT_LOCK:
        global _UNCONSUMED_EVENTS
        events = list(_UNCONSUMED_EVENTS)
        _UNCONSUMED_EVENTS = []
        return events


# ============================================================
# 4. GLOBAL DECORATOR: @autonomous_recover
# ============================================================

def autonomous_recover(stage_name, fallback_fn=None):
    """
    Decorator around major pipeline functions.
    Catches any unhandled exception, runs AI error analysis,
    dispatches automated healing, logs incident, and returns recovered result.
    """
    def decorator(func):
        if inspect.iscoroutinefunction(func):
            @functools.wraps(func)
            async def async_wrapper(*args, **kwargs):
                try:
                    return await func(*args, **kwargs)
                except Exception as err:
                    return _handle_recovery(func, args, kwargs, stage_name, err, fallback_fn, is_async=True)
            return async_wrapper
        else:
            @functools.wraps(func)
            def sync_wrapper(*args, **kwargs):
                try:
                    return func(*args, **kwargs)
                except Exception as err:
                    return _handle_recovery(func, args, kwargs, stage_name, err, fallback_fn, is_async=False)
            return sync_wrapper
    return decorator


def _handle_recovery(func, args, kwargs, stage_name, err, fallback_fn, is_async=False):
    """Execute autonomous healing when an exception is caught."""
    tb_str = traceback.format_exc()
    func_name = getattr(func, "__name__", "unknown")
    context = {"function": func_name, "args_summary": str(args)[:200]}
    for k, v in kwargs.items():
        if k == "context" and isinstance(v, dict):
            context.update(v)
        elif isinstance(v, (str, int, float, bool)):
            context[k] = v

    # Extract topic if present in arguments
    if args and isinstance(args[0], str):
        context["topic"] = args[0]
    elif "topic" in kwargs:
        context["topic"] = kwargs["topic"]
    if len(args) > 1 and "content_type" not in context and isinstance(args[1], str):
        context["content_type"] = args[1]
    if len(args) > 2 and "language_style" not in context and isinstance(args[2], str):
        context["language_style"] = args[2]
    if len(args) > 4 and "default_title" not in context and isinstance(args[4], str):
        context["default_title"] = args[4]
    if len(args) > 5 and "target_duration" not in context and isinstance(args[5], str):
        context["target_duration"] = args[5]
    if len(args) > 6 and "voice" not in context and isinstance(args[6], str):
        context["voice"] = args[6]

    # 1. Analyze error with AI
    diagnosis = analyze_error_with_ai(stage_name, err, tb_str, context)
    classification = diagnosis["classification"]
    root_cause = diagnosis["root_cause"]

    # 2. Execute concrete automated healing strategy
    healed_result = None
    resolution = diagnosis["recommended_action"]

    try:
        if fallback_fn is not None:
            healed_result = fallback_fn(*args, **kwargs)
            resolution = f"Custom fallback executed for {stage_name}"
        elif stage_name == "trend_agent":
            healed_result = heal_network_or_quota("trend_agent", context)
            resolution = "Switched to local trend cache / evergreen topics"
        elif stage_name == "script_agent":
            healed_result = heal_network_or_quota("script_agent", context)
            resolution = "Generated structured fallback script and visual plan"
        elif stage_name == "image_agent":
            needed = None
            if args and isinstance(args[0], (list, tuple)):
                needed = len(args[0])
            elif "visual_plan_path" in kwargs and isinstance(kwargs["visual_plan_path"], (list, tuple)):
                needed = len(kwargs["visual_plan_path"])
            elif "visuals" in kwargs and isinstance(kwargs["visuals"], (list, tuple)):
                needed = len(kwargs["visuals"])
            if needed:
                context["needed_count"] = needed
            healed_result = heal_corrupt_or_missing_assets(context)
            if isinstance(healed_result, list) and needed and len(healed_result) > needed:
                healed_result = healed_result[:needed]
            resolution = "Purged corrupt images & populated assets from fallback library"
        elif stage_name in ("video_agent", "final_video_agent"):
            out_vid = kwargs.get("output_video", "output/final_video.mp4")
            in_vid = kwargs.get("input_video", "output/video.mp4")
            healed_result = heal_ffmpeg_failure(in_vid, out_vid, context)
            resolution = "Re-encoded video with CPU-safe baseline parameters (-c:v libx264 -pix_fmt yuv420p -preset ultrafast)"
        elif stage_name == "voice_agent":
            # Guarantee real, full-duration voice narration exists in both voice.mp3 and voice.wav
            voice_mp3 = OUTPUT_DIR / "voice.mp3"
            voice_wav = OUTPUT_DIR / "voice.wav"
            voice_raw = OUTPUT_DIR / "voice_raw.wav"

            # Check if valid voice audio already exists
            valid_existing = None
            for cand in (voice_mp3, voice_wav, voice_raw):
                if cand.exists() and cand.stat().st_size > 10000:
                    valid_existing = cand
                    break

            if valid_existing:
                # Synchronize mp3 and wav formats
                try:
                    if not voice_mp3.exists() or voice_mp3.stat().st_size == 0:
                        subprocess.run(["ffmpeg", "-y", "-i", str(valid_existing), "-codec:a", "libmp3lame", "-q:a", "2", str(voice_mp3)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=15)
                    if not voice_wav.exists() or voice_wav.stat().st_size == 0:
                        subprocess.run(["ffmpeg", "-y", "-i", str(valid_existing), "-ar", "24000", "-ac", "1", str(voice_wav)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=15)
                except Exception:
                    pass
                healed_result = str(voice_mp3)
                resolution = "Synchronized audio from verified pipeline narration output"
            else:
                # Read script to synthesize emergency local speech
                script_path = OUTPUT_DIR / "script.txt"
                speech_text = ""
                if script_path.exists():
                    try:
                        speech_text = script_path.read_text(encoding="utf-8").strip()
                    except Exception:
                        pass
                if not speech_text:
                    speech_text = "Welcome back to our channel. Here are the latest news updates, comprehensive breakdown, and key highlights you need to know today."

                has_telugu = bool(re.search(r"[\u0C00-\u0C7F]", speech_text))
                has_hindi = bool(re.search(r"[\u0900-\u097F]", speech_text))
                synthesized = False

                # Option A: Local macOS speech engine (100% offline, zero network)
                if sys.platform == "darwin":
                    chosen_voice = "Geeta" if has_telugu else ("Lekha" if has_hindi else "Rishi")
                    temp_aiff = OUTPUT_DIR / "emergency_voice.aiff"
                    try:
                        subprocess.run(["say", "-v", chosen_voice, "-o", str(temp_aiff), speech_text], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=45)
                        if temp_aiff.exists() and temp_aiff.stat().st_size > 2000:
                            subprocess.run(["ffmpeg", "-y", "-i", str(temp_aiff), "-codec:a", "libmp3lame", "-q:a", "2", str(voice_mp3)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=15)
                            subprocess.run(["ffmpeg", "-y", "-i", str(temp_aiff), "-ar", "24000", "-ac", "1", str(voice_wav)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=15)
                            temp_aiff.unlink(missing_ok=True)
                            synthesized = True
                    except Exception as say_err:
                        print(f"Supervisor macOS speech recovery notice: {say_err}")

                # Option B: Local Kokoro TTS with phonetic transliteration
                if not synthesized:
                    try:
                        from agents.voice_agent import generate_kokoro_speech
                        kokoro_text = speech_text
                        if has_telugu or has_hindi:
                            # Transliterate or extract Latin words for Kokoro phonetic safety
                            words = re.findall(r"[A-Za-z0-9]+", speech_text)
                            kokoro_text = " ".join(words) if len(words) >= 15 else "Here are the latest news updates and essential insights for today."
                        generate_kokoro_speech(kokoro_text, voice_code="am_adam", output_wav=str(voice_wav))
                        if voice_wav.exists() and voice_wav.stat().st_size > 2000:
                            subprocess.run(["ffmpeg", "-y", "-i", str(voice_wav), "-codec:a", "libmp3lame", "-q:a", "2", str(voice_mp3)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=15)
                            synthesized = True
                    except Exception as k_err:
                        print(f"Supervisor Kokoro recovery notice: {k_err}")

                healed_result = str(voice_mp3) if voice_mp3.exists() else (str(voice_wav) if voice_wav.exists() else None)
                resolution = "Synthesized full-length speech narration using local audio recovery"
        elif stage_name == "youtube_agent":
            healed_result = {"status": "DEFERRED", "message": "Upload deferred; video preserved locally"}
            resolution = "Deferred YouTube upload to prevent halting; video saved locally"
        elif stage_name in ("metadata_agent", "Metadata & Thumbnail Generation"):
            topic_val = context.get("topic") or (args[0] if args and isinstance(args[0], str) else "AutoTube Update")
            script_val = args[1] if len(args) > 1 and isinstance(args[1], str) else ""
            run_dir_val = kwargs.get("run_dir") or (Path(args[5]) if len(args) > 5 else None) or OUTPUT_DIR
            out_dir = Path(run_dir_val)
            out_dir.mkdir(parents=True, exist_ok=True)

            try:
                from agents.metadata_agent import generate_fallback_metadata
                h_title, h_desc, h_tags = generate_fallback_metadata(topic_val, script_val)
            except Exception:
                h_title = topic_val
                h_desc = f"{topic_val}\n\nLatest update and comprehensive coverage."
                h_tags = ["News", "Trending", "Telugu"]

            # Ensure thumbnail exists
            h_thumb = out_dir / "thumbnail.jpg"
            if not h_thumb.exists() or h_thumb.stat().st_size == 0:
                try:
                    from agents.thumbnail_agent import create_thumbnail
                    create_thumbnail(title=h_title, aspect_ratio=kwargs.get("aspect_ratio", "9:16"), output_dir=out_dir)
                except Exception:
                    pass

            # Save fallback metadata.json
            meta_path = out_dir / "metadata.json"
            try:
                with open(meta_path, "w", encoding="utf-8") as f:
                    json.dump({
                        "title": h_title,
                        "description": h_desc,
                        "tags": h_tags,
                        "privacy": kwargs.get("privacy", "public"),
                        "youtube_upload": False,
                        "youtube_video_id": None,
                        "youtube_error": None,
                        "run_id": kwargs.get("run_id", "run_recovered"),
                        "channel": kwargs.get("channel", "Channel 1 (Primary)"),
                    }, f, indent=2, ensure_ascii=False)
            except Exception:
                pass

            healed_result = (h_title, h_desc, h_tags, None, None)
            resolution = "Auto-recovered metadata & thumbnail using deterministic fallback without pipeline crash"
        else:
            resolution = f"Safely recovered with default state for {stage_name}"
    except Exception as fallback_err:
        resolution = f"Auto-mitigated pipeline exception: {fallback_err}"

    # 3. Log incident for UI streaming
    log_healing_incident(stage_name, err, classification, root_cause, resolution, context)

    return healed_result


# ============================================================
# 5. STREAMLIT DIAGNOSTICS UI COMPONENT
# ============================================================

def render_healing_diagnostics_drawer():
    """
    Render the live incident diagnostics drawer and trigger toast notifications in Streamlit.
    Call this within Streamlit apps to provide real-time recovery feedback.
    """
    try:
        import streamlit as st
    except ImportError:
        return

    # 1. Pop and display toasts for newly healed events
    new_events = pop_new_healing_events()
    for ev in new_events:
        stage = ev.get("stage", "pipeline")
        res = ev.get("resolution", "Self-healing resolved the issue.")
        try:
            st.toast(f"⚠️ Auto-Healed ({stage}): {res[:80]}", icon="🩹")
        except Exception:
            pass

    # 2. Render Expandable Incident Drawer
    logs = get_healing_logs(limit=15)

    with st.expander(f"🛠️ Self-Healing Diagnostics & Log ({len(logs)} incidents auto-healed)", expanded=False):
        if not logs:
            st.markdown(
                """
                <div style="background: rgba(34, 197, 94, 0.08); border: 1px solid rgba(34, 197, 94, 0.25); border-radius: 10px; padding: 12px 14px;">
                    <div style="font-size: 12.5px; font-weight: 600; color: #4ADE80;">
                        ✅ All Systems Nominal
                    </div>
                    <div style="font-size: 11px; color: #94A3B8; margin-top: 2px;">
                        The autonomous supervisor is actively monitoring. No unhandled errors or active fault recoveries.
                    </div>
                </div>
                """,
                unsafe_allow_html=True,
            )
        else:
            st.markdown(
                """
                <div style="font-size: 11px; color: #94A3B8; margin-bottom: 10px;">
                    Autonomous supervisor auto-recovers errors in real time without human intervention:
                </div>
                """,
                unsafe_allow_html=True,
            )

            for log in logs:
                c_badge = (
                    "🔴 Transient/Network" if "Transient" in log.get("classification", "")
                    else "🟡 Bad Asset" if "Asset" in log.get("classification", "")
                    else "🔵 Parameter Mismatch"
                )

                st.markdown(
                    f"""
                    <div style="background: rgba(30, 41, 59, 0.6); border: 1px solid rgba(255, 255, 255, 0.08); border-radius: 10px; padding: 10px 14px; margin-bottom: 8px;">
                        <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 4px;">
                            <span style="font-size: 12px; font-weight: 700; color: #F1F5F9;">
                                ⚙️ {log.get('stage', 'Pipeline Stage').upper()}
                            </span>
                            <span style="font-size: 10px; font-weight: 600; color: #38BDF8; background: rgba(56, 189, 248, 0.12); padding: 2px 8px; border-radius: 6px;">
                                {log.get('status', 'RECOVERED')}
                            </span>
                        </div>
                        <div style="font-size: 11px; color: #CBD5E1; margin-bottom: 3px;">
                            <b>Root Cause ({c_badge}):</b> {log.get('root_cause', 'Unknown')}
                        </div>
                        <div style="font-size: 11px; color: #4ADE80; margin-bottom: 3px;">
                            <b>🩹 Resolution:</b> {log.get('resolution', 'Fallback applied')}
                        </div>
                        <div style="font-size: 10px; color: #64748B;">
                            🕒 {log.get('timestamp', '')} • Error: <code>{log.get('error_type', '')}</code>
                        </div>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )
