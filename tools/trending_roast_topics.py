"""
tools/trending_roast_topics.py - Live Real-Time Trending Bigg Boss & Tollywood Roast Topics

Fetches live Google News RSS feeds for Bigg Boss Telugu and Tollywood entertainment controversies in authentic Telugu strictly from past 24 hours.
Converts live news headlines into viral Telugu roast topics with dynamic rotation on every refresh.
"""

import os
import random
import re
import time
import urllib.request
import xml.etree.ElementTree as ET
import requests
from typing import List, Dict, Any, Optional

_CACHE_LIVE_TOPICS: List[Dict[str, str]] = []
_CACHE_TIME: float = 0.0
_SESSION_SEEN_TOPICS: set = set()
CACHE_TTL_SEC = 90.0

# Curated, verified, high-voltage Season 10 (Week 13 / Day 86 Ticket to Finale) Live Roast Topics
CURATED_SEASON_10_ROAST_TOPICS = [
    # Week 13 Final Captain Debjani & Ticket to Finale Clashes
    {
        "badge": "🏆 ఫినాలే వీక్ టాప్ 5",
        "topic": "బిగ్ బాస్ 10 ఫినాలే రేస్: విన్నర్ కప్పు ఎవరిది? రామకృష్ణ, నరేష్, త్రిగుణ్, దేబ్జాని, ముకేష్ గౌడ మధ్య ఫైనల్ వార్!",
        "desc": "బిగ్ బాస్ 10 గ్రాండ్ ఫినాలే టాప్ 5 ఫైనలిస్టులు",
    },
    {
        "badge": "🥇 టికెట్ టు ఫినాలే విన్నర్",
        "topic": "బిగ్ బాస్ 10: టికెట్ టు ఫినాలే గెలిచిన రామకృష్ణ.. ఫస్ట్ ఫైనలిస్ట్ వర్సెస్ జబర్దస్త్ నరేష్ మధ్య టైటిల్ పోరు!",
        "desc": "రామకృష్ణ vs జబర్దస్త్ నరేష్ ఫినాలే ఓటింగ్ ట్రెండ్స్",
    },
    {
        "badge": "🔥 ఫినాలే ఓటింగ్ లీక్స్",
        "topic": "బిగ్ బాస్ 10 గ్రాండ్ ఫినాలే ఓటింగ్: త్రిగుణ్, ముకేష్ గౌడ, దేబ్జానిలలో ఓటింగ్ టాప్ లో ఎవరున్నారు?",
        "desc": "టాప్ 5 ఫైనలిస్టుల లేటెస్ట్ ఓటింగ్ ట్రెండ్స్",
    },
    {
        "badge": "💰 ప్రైజ్ మనీ ట్విస్ట్",
        "topic": "బిగ్ బాస్ 10 ఫినాలే వీక్: విన్నర్ ప్రైజ్ మనీపై ఊహించని ట్విస్ట్.. నాగార్జున గారి గ్రాండ్ ఫినాలే ప్లాన్ ఇదేనా?",
        "desc": "ఫినాలే వీక్ ప్రైజ్ మనీ & నాగార్జున స్పెషల్ అప్‌డేట్స్",
    },
    # Tollywood Viral Roast Controversies
    {
        "badge": "🎬 టాలీవుడ్ వైరల్ రోస్ట్",
        "topic": "టాలీవుడ్ వైరల్ రోస్ట్: 3 గంటల ఆడియో లాంచ్‌లు, జీరో కంటెంట్.. పీఆర్ డ్రామాలపై నెటిజన్ల కౌంటర్లు!",
        "desc": "సినిమా ప్రమోషన్లలో ఓవరాక్షన్, సెల్ఫ్ డబ్బా రోస్ట్",
    },
    {
        "badge": "🎬 టాలీవుడ్ వైరల్ రోస్ట్",
        "topic": "టాలీవుడ్ బాక్సాఫీస్ రోస్ట్: పోస్టర్లపై 100 కోట్లు, థియేటర్లలో ఈగలు.. ఫేక్ కలెక్షన్ల లెక్కలపై ట్రోల్స్!",
        "desc": "బాక్సాఫీస్ పోస్టర్ల పీఆర్ మ్యాజిక్ రోస్ట్",
    },
    {
        "badge": "🎬 టాలీవుడ్ వైరల్ రోస్ట్",
        "topic": "టాలీవుడ్ టీజర్ రోస్ట్: 50 స్లో-మోషన్ షాట్లు, 100 బిల్డప్‌లు.. కథ లేని బడా సినిమాలపై కౌంటర్లు!",
        "desc": "కథ లేకుండా కేవలం ఎలివేషన్లతో నెట్టుకొచ్చే టీజర్లు",
    },
    {
        "badge": "🎬 టాలీవుడ్ వైరల్ రోస్ట్",
        "topic": "టాలీవుడ్ ఇంటర్వ్యూ రోస్ట్: సెల్ఫ్ డబ్బా, ఫేక్ నవ్వులు.. సినిమా ఇంటర్వ్యూలపై నెటిజన్ల కామెడీ పంచులు!",
        "desc": "యూట్యూబ్ సెలబ్రిటీ ఇంటర్వ్యూలలో ఫేక్ డ్రామా రోస్ట్",
    },
]

WEEK_12_LIVE_TOPICS = CURATED_SEASON_10_ROAST_TOPICS

# Strict blacklist of previous seasons, evicted contestants, glamour photoshoots, and general noise
BLACKLIST_OUTDATED_AND_NOISE = [
    # Previous seasons / evicted / non-S10 contestants:
    "shobha shetty", "శోభాశెట్టి", "శోభ శెట్టి", "శోభా శెట్టి", "శోభా",
    "demon pavan", "డిమాన్ పవన్", "డెమాన్ పవన్",
    "rithu chowdary", "రీతూ చౌదరి", "రీతు చౌదరి",
    "apoorva", "అపూర్వ",
    "rohit", "రోహిత్",
    "shalini", "శాలిని",
    "jhansi", "ఝాన్సీ",
    "charan", "చరణ్",
    "temper vamsi", "vamsi", "టెంపర్ వంశీ", "వంశీ", "వాంశీ",
    "varshini", "వర్షిణి",
    "swetha", "శ్వేత", "స్వేత", "స్వేతా",
    "neethu", "నీతూ", "నీతు",
    "kirak seetha", "కిరాక్ సీత",
    "siri", "సిరి",
    "deepthi sunaina", "దీప్తి సునైనా",
    "shanmukh", "షణ్ముఖ్", "షణ్ముఖ",
    "shekhar basha", "శేఖర్ బాషా",
    "bebakka", "బేబక్క",
    "srishti", "సృష్టి",
    "chaithra", "చైత్ర",
    "gangavva", "గంగవ్వ",
    "tasty teja", "టేస్టీ తేజ",
    "nayani pavani", "నాయని పావని",
    "avinash", "అవినాష్",
    "rohini", "రోహిణి",
    # Hindi / other languages:
    "salman", "bb20", "bb18", "bb17", "malayalam", "kannada", "marathi", "tamil",
    "vivian", "chahat", "rajat dalal", "digvijay", "kashish",
    # Photo gallery / glamour / gossip non-controversies:
    "deepika pilli", "దీపిక పిల్లి",
    "బుల్లిగౌనులో", "ఫోటోషూట్", "హాట్ ఫోటోలు", "గ్లామర్ పోజులు", "హాట్ లుక్స్",
    "ఆస్తుల చిట్టా", "మనవరాలి పెళ్లి", "కూతురిని చూశారా",
    # Tirumala / Priyanka / Shiv / Ex-contestant PR Noise:
    "priyanka", "priyanka jain", "ప్రియాంక", "ప్రియాంక జైన్",
    "తిరుమల", "శ్రీవారి కొండ", "tirumala", "మోకాళ్లపై", "మోకాళ్ళపై", "ప్రియుడి కోసం",
    "బిగ్‌బాస్ బ్యూటీ", "బిగ్ బాస్ బ్యూటీ", "siri hanumanth", "సిరి హనుమంత్",
    "తేజస్వి", "షణ్ముఖ్ జశ్వంత్", "నరేష్ ని గెలిపించిన సన్నీ", "వీజే సన్నీ", "vj sunny",
    # Sports / Cricket / Ball tampering / Matches noise:
    "cricket", "క్రికెట్", "ball tampering", "సాండ్‌పేపర్", "sandpaper",
    "కమిన్స్", "cummins", "స్టోక్స్", "stokes", "కోహ్లీ", "kohli", "రోహిత్ శర్మ", "rohit sharma",
    "టెస్ట్ మ్యాచ్", "వన్డే", "t20", "ఐపీఎల్", "ipl", "వరల్డ్ కప్", "world cup",
    # Political & Court noise:
    "రాజకీయ", "వైసీపీ", "టిడిపి", "జనసేన", "కాంగ్రెస్", "బిజెపి", "పాక్", "పాకిస్థాన్",
    "హైకోర్టు నోటీసులు", "తెలంగాణ హైకోర్టు", "కోర్టు నోటీసులు",
    # Movie non-Bigg Boss / Oscar / General awards noise:
    "రామాయణ", "ramayana", "ఆస్కార్", "oscar", "the amazing race",
    "aadarsha kutumbam", "హౌస్ నం. 47", "ఆదర్శ కుటుంబం", "hanuman ansh",
    # Sci-fi / nonsense hallucination guards (never allow bizarre topics like 'Quantum Physics' / 'Kukrum' in BB10):
    "quantum", "క్వాంటం", "physics", "ఫిజిక్స్", "kukrum", "కుక్రూమ్",
    "guddel", "గుడ్డెల్", "గుడ్డెల", "బ్రెathing", "alien", "ఎలియన్", "టైమ్ ట్రావెల్",
    "కెప్టెన్సీ టోపి", "బంగారు బలవంతు", "బార్‌బెల్", "barbell",
]

# Regex strictly detecting prior seasons (BB1 through BB9) without substring-matching BB10
PRIOR_SEASON_REGEX = re.compile(
    r"(?:బిగ్\s*బాస్|బిగ్‌బాస్|bigg\s*boss|bb|సీజన్|season)\s*(?:telugu\s*)?[1-9](?!\d)",
    re.I,
)

# Genuine Season 10 Active Context Markers (Week 13 Top 9 ONLY)
BB10_KEYWORDS = [
    "బిగ్ బాస్", "బిగ్‌బాస్", "bigg boss", "bb10", "bb 10",
    "ముకేష్", "ముఖేష్", "mukesh", "త్రిగుణ్", "thrigun", "trigun",
    "సుధీర్", "sudheer", "దేబ్జాని", "debjani",
    "రాంప్రసాద్", "ram prasad", "ramprasad",
    "నరేష్", "naresh", "అమన్", "aman",
    "రామకృష్ణ", "rama krishna", "శివ్", "shiv",
    "నాగార్జున", "నాగ్"
]


def clean_telugu_headline(title: str) -> str:
    """Strips source suffixes and repetitive channel tags from headline."""
    t = re.sub(r"\s*[-|–—]\s*[^-|–—]+$", "", str(title)).strip()
    t = re.sub(r"^(Bigg\s*Boss\s*(Telugu)?\s*\d*\s*[:\|]\s*)+", "", t, flags=re.I).strip()
    return t


def is_genuine_bb10_headline(headline: str) -> bool:
    """Returns True if the headline is specifically about Bigg Boss Telugu Season 10."""
    if PRIOR_SEASON_REGEX.search(headline):
        return False
    low = headline.lower()
    if any(b in low for b in BLACKLIST_OUTDATED_AND_NOISE):
        return False
    return any(k in low for k in BB10_KEYWORDS)


def is_genuine_tollywood_controversy(headline: str) -> bool:
    """Returns True if the headline is a genuine Tollywood cinema controversy/review/roast."""
    if PRIOR_SEASON_REGEX.search(headline):
        return False
    low = headline.lower()
    if any(b in low for b in BLACKLIST_OUTDATED_AND_NOISE):
        return False
    cinema_words = [
        "టాలీవుడ్", "tollywood", "సినిమా", "cinema", "మూవీ", "movie",
        "బాక్సాఫీస్", "box office", "టీజర్", "teaser", "ట్రైలర్", "trailer",
        "డైరెక్టర్", "director", "హీరో", "hero", "హీరోయిన్", "heroine",
        "ఆడియో లాంచ్", "audio launch", "ఓటీటీ", "ott"
    ]
    if not any(w in low for w in cinema_words):
        return False
    controversy_words = ["వివాదం", "ట్రోల్", "కలెక్షన్", "రచ్చ", "షాక్", "పోస్టర్", "కౌంటర్", "డ్రామా", "రివ్యూ", "నవ్వులు"]
    return any(c in low for c in controversy_words)


def format_headline_to_telugu_roast(headline: str) -> Optional[Dict[str, str]]:
    """Classifies a live headline into Bigg Boss 10 or Tollywood Roast, or returns None if irrelevant."""
    c = clean_telugu_headline(headline)
    low_c = c.lower()

    if PRIOR_SEASON_REGEX.search(headline) or PRIOR_SEASON_REGEX.search(c) or any(b in low_c for b in BLACKLIST_OUTDATED_AND_NOISE):
        return None

    # Check 1: Genuine Bigg Boss 10
    if is_genuine_bb10_headline(c):
        if "కాఫీ" in c:
            badge = "💥 కాఫీ ఫైట్ రచ్చ"
            rt = f"బిగ్ బాస్ 10 కాఫీ వార్ రోస్ట్: {c}"
        elif "పూల్" in c or "బట్టలు" in c:
            badge = "🏊 పూల్ టాస్క్ రచ్చ"
            rt = f"బిగ్ బాస్ 10 పూల్ టాస్క్ రోస్ట్: {c}"
        elif any(w in c for w in ["నామినేషన్", "నామినేషన్ల", "నామినేట్", "ఓటింగ్"]):
            badge = "🔥 13వ వారం నామినేషన్స్"
            rt = f"బిగ్ బాస్ 10 నామినేషన్ల రచ్చ రోస్ట్: {c}"
        elif any(w in c for w in ["ఎలిమినే", "ఎలిమినేట్", "ఎలిమినేషన్", "డేంజర్"]):
            badge = "⚡ ఎలిమినేషన్ రచ్చ"
            rt = f"బిగ్ బాస్ 10 ఎలిమినేషన్ రోస్ట్: {c}"
        elif any(w in c for w in ["కెప్టెన్", "కెప్టెన్సీ"]):
            badge = "👑 కెప్టెన్సీ రచ్చ"
            rt = f"బిగ్ బాస్ 10 కెప్టెన్సీ రచ్చ రోస్ట్: {c}"
        elif "నటరాజ్ మాస్టర్" in c or "ప్రెస్ మీట్" in c:
            badge = "⚡ నటరాజ్ మాస్టర్ ఫైర్"
            rt = f"బిగ్ బాస్ 10 వివాదం రోస్ట్: {c}"
        else:
            badge = "🔴 హౌస్ రచ్చ"
            rt = f"బిగ్ బాస్ 10 లైవ్ రచ్చ రోస్ట్: {c}"
        return {"badge": badge, "topic": rt, "clean": c, "category": "bb10"}

    # Check 2: Genuine Tollywood Roast
    if is_genuine_tollywood_controversy(c):
        badge = "🎬 టాలీవుడ్ వైరల్ రోస్ట్"
        rt = f"టాలీవుడ్ వైరల్ గాసిప్ రోస్ట్: {c}"
        return {"badge": badge, "topic": rt, "clean": c, "category": "tollywood"}

    return None


ROAST_ANGLES_BB10 = [
    "Grand Finale Top 5 Winner Battle: Ramakrishna (Ticket to Finale) vs Jabardasth Naresh vs Thrigun vs Debjani vs Mukesh Gowda",
    "Latest Finale Week voting trends, prize money twists, and fan wars for Top 5 finalists",
    "Host Nagarjuna Grand Finale Week buildup, finalists' journey recaps, and winner predictions",
]

ROAST_ANGLES_TOLLYWOOD = [
    "Tollywood savage roasts: 3-hour audio launches with zero content, 100 crore fake box office posters, teaser overactions",
    "Tollywood PR agency stunts: hype creation, paid tweets, fake trends, and star fans Twitter wars",
    "Tollywood teaser roasts: 50 slow-motion shots, 100 elevations, zero story, and fans over-analyzing teaser cuts",
    "Celebrity interview dramas: fake laughs, self-dabba, anchor cringe questions, and rehearsed answers",
]

ROAST_ANGLES = ROAST_ANGLES_BB10 + ROAST_ANGLES_TOLLYWOOD


def normalize_topic_for_dedup(t: str) -> str:
    """Strips badges, common prefixes, and punctuation to extract pure topic stem for deduplication."""
    s = re.sub(r"^(బిగ్\s*బాస్\s*10?\s*(?:తాజా|లైవ్|కాఫీ|పూల్|నామినేషన్ల|ఎలిమినేషన్|కెప్టెన్సీ|వివాదం)?\s*రచ్చ\s*రోస్ట్[:\s\-]*)+", "", str(t), flags=re.I)
    s = re.sub(r"^(bigg\s*boss\s*(?:telugu)?\s*\d*[:\s\-]*)+", "", s, flags=re.I)
    s = re.sub(r"^(roasting|tollywood|గాసిప్|వైరల్|రోస్ట్|viral|roast)[:\s\-]*", "", s, flags=re.I)
    s = re.sub(r"[^a-zA-Z0-9\u0C00-\u0C7F]", "", s.lower())
    return s


def _synthesize_ai_roast_topics(count: int = 6, category: str = "all") -> List[Dict[str, str]]:
    """Synthesizes fresh, highly relevant Week 13 Bigg Boss 10 roast topics using the LLM cascade with dynamic angle rotation."""
    try:
        from providers.llm import generate_text_cascade
        cat_lower = str(category or "").lower()
        if "bigg boss" in cat_lower or "bb" in cat_lower or cat_lower == "bb10":
            pool = ROAST_ANGLES_BB10
            cat_rule = "Every title MUST be in Telugu (తెలుగు) and start with 'బిగ్ బాస్ 10: '."
            focus_header = "Bigg Boss Telugu 10 (Grand Finale Week / Top 5 Finalists: Ramakrishna, Jabardasth Naresh, Debjani Modak, Mukesh Gowda, Thrigun)"
        elif "troll" in cat_lower or "cinema" in cat_lower or "tollywood" in cat_lower:
            pool = ROAST_ANGLES_TOLLYWOOD
            cat_rule = "Every title MUST be in Telugu (తెలుగు) and start with 'టాలీవుడ్ వైరల్ రోస్ట్: '."
            focus_header = "Tollywood cinema controversies, PR dramas, fake collections, and viral troll moments"
        else:
            pool = ROAST_ANGLES
            cat_rule = "Every title MUST be in Telugu (తెలుగు) and start with 'బిగ్ బాస్ 10: ' or 'టాలీవుడ్ వైరల్ రోస్ట్: '."
            focus_header = "Tollywood cinema controversies, PR dramas, fake collections, and viral troll moments"

        selected_angles = random.sample(pool, min(4, len(pool)))
        angles_str = "\n".join(f"- {a}" for a in selected_angles)
        seed_nonce = int(time.time() * 100) % 100000

        prompt = f"""Generate {count} completely NEW, unique, hilarious, sarcastic, viral Telugu video titles for {focus_header}.
Dynamic Seed Nonce: {seed_nonce}
Focus Angles:
{angles_str}

Rules:
1. {cat_rule}
2. Tone: Savage, witty, sarcastic, high-voltage Telugu comedy roast or shocking deep dive analysis (కౌంటర్లు, పంచులు, సెటైర్లు, విశ్లేషణ).
3. Every title must be completely novel, fresh, and creative - never repeat generic lines. Focus ONLY on currently active Top 5 finalists (రామకృష్ణ, జబర్దస్త్ నరేష్, దేబ్జాని, ముకేష్ గౌడ, త్రిగుణ్).
4. Strictly active Top 5 finalists only. NEVER mention EVICTED contestants: Auto Ram Prasad, Aman Masud, Shiv, Sudheer Reddy, Temper Vamsi, Varshini, Swetha, Neethu, Rohit, Shalini, Jhansi, Charan, Chaithra.
5. REALITY ANCHOR RULE: Use 100% pure, grounded Telugu reality-show vocabulary ONLY (నామినేషన్స్, కెప్టెన్సీ, టాస్క్, ఓటింగ్, ఫినాలే, అలయన్స్). STRICTLY FORBID nonsensical/bizarre metaphors, sci-fi words ('Quantum Physics', 'క్వాంటం ఫిజిక్స్'), invented nouns ('గుడ్డెలలో', 'కుక్రూమ్'), or broken mixed-script words ('బ్రెathing').
6. Return ONLY a valid JSON array of strings: ["బిగ్ బాస్ 10: ...", ...]
7. No markdown code blocks, no explanation."""

        res = generate_text_cascade(prompt, step_name="dynamic_live_roast_synthesis", per_provider_timeout=15.0)
        if res:
            clean_res = re.sub(r"^```(?:json)?\s*", "", res.strip(), flags=re.IGNORECASE)
            clean_res = re.sub(r"\s*```$", "", clean_res.strip())
            import json
            parsed = json.loads(clean_res)
            if isinstance(parsed, list):
                out = []
                for idx, t in enumerate(parsed):
                    t_str = str(t).strip().strip('"\'')
                    has_mixed_glitch = bool(re.search(r"[\u0C00-\u0C7F][A-Za-z]|[A-Za-z][\u0C00-\u0C7F]", t_str))
                    if len(t_str) >= 20 and not has_mixed_glitch and not any(b in t_str.lower() for b in BLACKLIST_OUTDATED_AND_NOISE):
                        badge = "🔥 లైవ్ AI రచ్చ"
                        if "కాఫీ" in t_str:
                            badge = "💥 కాఫీ ఫైట్ రచ్చ"
                        elif "పూల్" in t_str or "బట్టలు" in t_str:
                            badge = "🏊 పూల్ టాస్క్ వార్"
                        elif "కెప్టెన్" in t_str:
                            badge = "👑 కెప్టెన్సీ రచ్చ"
                        elif "టాలీవుడ్" in t_str:
                            badge = "🎬 టాలీవుడ్ వైరల్ రోస్ట్"
                        out.append({
                            "badge": badge,
                            "topic": t_str,
                            "desc": t_str,
                            "category": "tollywood" if "టాలీవుడ్" in t_str else "bb10",
                        })
                return out
    except Exception as e:
        print(f"Notice: AI roast synthesis fallback: {e}")
    return []


def fetch_live_trending_roast_topics(force_refresh: bool = False, rotation_step: int = 0, category: str = "all") -> List[Dict[str, str]]:
    """
    Fetches real-time Bigg Boss Telugu 10 & Tollywood roast news strictly from past 24-48 hours.
    Guarantees that on every refresh click, completely fresh, unrepeated, topical topics are served.
    Strictly filters out past seasons and already-used topics from data/used_topics.json.
    """
    global _CACHE_LIVE_TOPICS, _CACHE_TIME, _SESSION_SEEN_TOPICS

    now = time.time()
    needs_fetch = force_refresh or not _CACHE_LIVE_TOPICS or ((now - _CACHE_TIME) > CACHE_TTL_SEC)

    # Load previously used topics
    used_lower = set()
    try:
        from agents.topic_suggester import load_used_topics
        used_lower = load_used_topics()
    except Exception:
        pass

    norm_used_set = {normalize_topic_for_dedup(u) for u in used_lower if normalize_topic_for_dedup(u)}
    norm_session_seen = {normalize_topic_for_dedup(s) for s in _SESSION_SEEN_TOPICS if normalize_topic_for_dedup(s)}

    def _is_already_used(t_text: str) -> bool:
        low = str(t_text).strip().lower()
        if low in used_lower or low in _SESSION_SEEN_TOPICS:
            return True
        if any(b in low for b in BLACKLIST_OUTDATED_AND_NOISE):
            return True
        try:
            from data.bb10_contestants import is_eliminated_contestant
            if is_eliminated_contestant(t_text):
                return True
        except Exception:
            pass
        norm_t = normalize_topic_for_dedup(t_text)
        if not norm_t:
            return False
        if norm_t in norm_used_set or norm_t in norm_session_seen:
            return True
        for nu in norm_used_set:
            if len(nu) >= 15 and (nu in norm_t or norm_t in nu):
                return True
        for ns in norm_session_seen:
            if len(ns) >= 15 and (ns in norm_t or norm_t in ns):
                return True
        return False

    fresh_topics: List[Dict[str, str]] = []

    if needs_fetch:
        # 1. Real-time LLM synthesis for instant break-through fresh Week 12 roast ideas
        ai_synthesized = _synthesize_ai_roast_topics(count=8, category=category)
        for ai_t in ai_synthesized:
            if not _is_already_used(ai_t["topic"]):
                fresh_topics.append(ai_t)

        # 2. Ingest Live RSS Feeds strictly for Bigg Boss Telugu
        feed_urls = [
            "https://news.google.com/rss/search?q=%E0%B0%AC%E0%B0%BF%E0%B0%97%E0%B1%8D+%E0%B0%AC%E0%B0%BE%E0%B0%B8%E0%B1%8D+when:2d&hl=te&gl=IN&ceid=IN:te",
            "https://news.google.com/rss/search?q=%E0%B0%AC%E0%B0%BF%E0%B0%97%E0%B1%8D+%E0%B0%AC%E0%B0%BE%E0%B0%B8%E0%B1%8D+%E0%B0%A8%E0%B0%BE%E0%B0%AE%E0%B0%BF%E0%B0%A8%E0%B1%87%E0%B0%B7%E0%B0%A8%E0%B1%8D%E0%B0%B8%E0%B1%8D+when:2d&hl=te&gl=IN&ceid=IN:te",
            "https://news.google.com/rss/search?q=Bigg+Boss+Telugu+10+when:2d&hl=en-IN&gl=IN&ceid=IN:en",
            "https://news.google.com/rss/search?q=%E0%B0%9F%E0%B0%BE%E0%B0%B2%E0%B1%80%E0%B0%B5%E0%B1%81%E0%B0%A1%E0%B1%8D+%E0%B0%B5%E0%B0%BF%E0%B0%B5%E0%B0%BE%E0%B0%A6%E0%B0%82+when:2d&hl=te&gl=IN&ceid=IN:te",
        ]

        headers = {"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36"}
        seen_titles = set()

        for url in feed_urls:
            try:
                resp = requests.get(url, headers=headers, timeout=4)
                if resp.status_code == 200:
                    root = ET.fromstring(resp.content)
                    for item in root.findall(".//item")[:15]:
                        raw_title = item.find("title").text if item.find("title") is not None else ""
                        source = item.find("source").text if item.find("source") is not None else "Live News"
                        clean_t = clean_telugu_headline(raw_title)
                        if not clean_t or len(clean_t) < 14:
                            continue
                        low_t = clean_t.lower()
                        if low_t in seen_titles:
                            continue
                        seen_titles.add(low_t)

                        fmt = format_headline_to_telugu_roast(clean_t)
                        if fmt and not _is_already_used(fmt["topic"]):
                            fresh_topics.append({
                                "badge": fmt["badge"],
                                "topic": fmt["topic"],
                                "desc": f"{fmt['clean']} ({source})",
                                "category": fmt.get("category", "bb10"),
                            })
            except Exception:
                continue

        if fresh_topics:
            _CACHE_LIVE_TOPICS = fresh_topics
            _CACHE_TIME = now

    # Fallback to cached pool
    live_pool = list(_CACHE_LIVE_TOPICS) if _CACHE_LIVE_TOPICS else []

    # Filter out any newly recorded used topics
    live_pool = [t for t in live_pool if not _is_already_used(t["topic"])]

    # Dynamic rotation of curated Season 10 baseline
    curated_pool = [c for c in CURATED_SEASON_10_ROAST_TOPICS if not _is_already_used(c["topic"])]
    if curated_pool and rotation_step > 0:
        c_shift = (rotation_step * 3) % len(curated_pool)
        curated_pool = curated_pool[c_shift:] + curated_pool[:c_shift]

    # Combine: Fresh live topics first, then rotated Curated Week 12 topics
    combined = []
    seen_tops = set()

    # Dynamic live pool offset based on rotation step
    if live_pool and rotation_step > 0:
        l_shift = (rotation_step * 3) % len(live_pool)
        live_pool = live_pool[l_shift:] + live_pool[:l_shift]

    for item in (live_pool + curated_pool):
        norm = normalize_topic_for_dedup(item["topic"])
        if norm and norm not in seen_tops:
            seen_tops.add(norm)
            combined.append(item)

    cat_lower = str(category or "").lower()
    from utils.season_guard import is_bb10_expired
    bb_expired = is_bb10_expired()
    is_explicit_bb = ("bigg boss" in cat_lower or "bb" in cat_lower or cat_lower == "bb10")

    if is_explicit_bb and not bb_expired:
        bb_only = [c for c in combined if c.get("category") == "bb10" or "బిగ్ బాస్" in c["topic"] or "bigg boss" in c["topic"].lower()]
        if bb_only:
            combined = bb_only
    else:
        # Never mix Bigg Boss into non-BB categories (or after BB10 expiry date)
        non_bb = [c for c in combined if c.get("category") != "bb10" and "బిగ్ బాస్" not in c["topic"] and "bigg boss" not in c["topic"].lower()]
        if non_bb:
            combined = non_bb
        if "troll" in cat_lower or "cinema" in cat_lower or "tollywood" in cat_lower:
            toll_only = [c for c in combined if c.get("category") == "tollywood" or "టాలీవుడ్" in c["topic"] or "సినిమా" in c["topic"]]
            if toll_only:
                combined = toll_only

    # Dynamic final rotation of combined topics based on rotation_step
    if rotation_step > 0 and len(combined) > 3:
        comb_shift = (rotation_step * 3) % len(combined)
        combined = combined[comb_shift:] + combined[:comb_shift]

    # Record first 6 into session seen so next clicks rotate further
    for it in combined[:6]:
        _SESSION_SEEN_TOPICS.add(it["topic"].strip().lower())

    return combined

