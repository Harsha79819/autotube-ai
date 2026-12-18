#!/usr/bin/env python3
"""
tools/ocr_guard.py - Native macOS Vision OCR Guard
Validates visual image assets using macOS Vision Framework (.accurate OCR).
Detects and rejects images containing:
- Prior season watermarks/logos (Bigg Boss 1-9, BB1-9, Season 1-9)
- Old pre-launch teaser promos ('coming soon')
- Prior season known winner/contestant names (Kalyan Padala, Ashwini Sri, Rohit Sahni, etc.)
- Political leakages (YS Jagan, Chandrababu, Revanth, Pawan Kalyan)
"""

import os
import sys
import re
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Tuple, List, Dict, Optional, Any

SWIFT_OCR_SCRIPT = """
import Foundation
import Vision
import AppKit

let args = CommandLine.arguments
guard args.count > 1 else {
    exit(0)
}

for i in 1..<args.count {
    let path = args[i]
    let url = URL(fileURLWithPath: path)
    guard let img = NSImage(contentsOf: url),
          let cgImg = img.cgImage(forProposedRect: nil, context: nil, hints: nil) else {
        print("RESULT|||\\(path)|||ERROR:MISSING_OR_CORRUPT")
        continue
    }
    let request = VNRecognizeTextRequest()
    request.recognitionLevel = .accurate
    let handler = VNImageRequestHandler(cgImage: cgImg, options: [:])
    try? handler.perform([request])
    let results = request.results ?? []
    let detected = results.compactMap { $0.topCandidates(1).first?.string }.joined(separator: " | ")
    print("RESULT|||\\(path)|||OK|||\\(detected)")
}
"""

_swift_script_path: Optional[str] = None

def _get_swift_script() -> str:
    global _swift_script_path
    if _swift_script_path and os.path.exists(_swift_script_path):
        return _swift_script_path
    tmp = tempfile.NamedTemporaryFile(suffix=".swift", delete=False, mode="w", encoding="utf-8")
    tmp.write(SWIFT_OCR_SCRIPT)
    tmp.close()
    _swift_script_path = tmp.name
    return _swift_script_path


_OCR_CACHE: Dict[tuple, str] = {}


def scan_images_ocr(image_paths: List[Any]) -> Dict[str, str]:
    """
    Scans a batch of images with macOS Vision OCR or Linux Tesseract.
    Caches results by (path, mtime_ns, size) to avoid repeated CPU/Swift spikes.
    Returns a dict of {str(path): detected_text}.
    """
    path_objs = [Path(p) for p in image_paths]
    results = {}
    uncached_paths = []
    cache_keys = {}
    for p in path_objs:
        if not (p.exists() and p.is_file()):
            continue
        try:
            st = p.stat()
            if st.st_size <= 1000:
                continue
            sp = str(p)
            ck = (sp, st.st_mtime_ns, st.st_size)
            if ck in _OCR_CACHE:
                results[sp] = _OCR_CACHE[ck]
            else:
                uncached_paths.append(sp)
                cache_keys[sp] = ck
        except Exception:
            continue

    valid_paths = uncached_paths
    if not valid_paths:
        return results

    # macOS Native Vision Framework
    if sys.platform == "darwin" and shutil.which("swift"):
        script_path = _get_swift_script()
        batch_size = 30
        for i in range(0, len(valid_paths), batch_size):
            batch = valid_paths[i:i + batch_size]
            try:
                proc = subprocess.run(
                    ["swift", script_path] + batch,
                    capture_output=True,
                    text=True,
                    timeout=30,
                )
                for line in proc.stdout.splitlines():
                    if line.startswith("RESULT|||"):
                        parts = line.split("|||")
                        if len(parts) >= 4 and parts[2] == "OK":
                            results[parts[1]] = parts[3]
                            if parts[1] in cache_keys:
                                _OCR_CACHE[cache_keys[parts[1]]] = parts[3]
                        elif len(parts) >= 3:
                            results[parts[1]] = ""
                            if parts[1] in cache_keys:
                                _OCR_CACHE[cache_keys[parts[1]]] = ""
            except Exception as e:
                print(f"⚠️ OCR scan notice: {e}")
        return results

    # Linux / Cross-platform Tesseract CLI
    if shutil.which("tesseract"):
        for p in valid_paths:
            try:
                proc = subprocess.run(
                    ["tesseract", p, "stdout", "-l", "eng", "--oem", "1", "--psm", "3"],
                    capture_output=True,
                    text=True,
                    timeout=10,
                )
                if proc.returncode == 0:
                    results[p] = " ".join(proc.stdout.split())
                else:
                    results[p] = ""
            except Exception:
                results[p] = ""
        return results

    # Fallback: Python pytesseract if installed
    try:
        import pytesseract
        from PIL import Image
        for p in valid_paths:
            try:
                with Image.open(p) as img:
                    txt = pytesseract.image_to_string(img)
                    results[p] = " ".join(txt.split())
            except Exception:
                results[p] = ""
        return results
    except Exception:
        pass

    return {p: "" for p in valid_paths}


def check_asset_prior_seasons(image_path: Path, is_bb: bool = True, allow_current_promo_bug: bool = False) -> Tuple[bool, str, str]:
    """
    Checks a single asset image for prior season tokens or political blacklist.
    Returns: (is_clean: bool, detected_text: str, reason: str)
    """
    if not image_path.exists():
        return False, "", "File does not exist"

    results = scan_images_ocr([image_path])
    text = results.get(str(image_path), "")
    t_low = text.lower()

    # 1. Universal Commercial Ads & Slogans Check (Universal: applies to all runs)
    # Note: Official Star Maa BB10 promo frames carry broadcast sponsor bugs (Maruti Suzuki / PhonePe / Powered by)
    # at the bottom bug; allow those only when allow_current_promo_bug=True.
    promo_bug_sponsors = {
        "phonepe", "maruti suzuki", "aruti suzu", "powered by",
        "co-powered by", "special partner", "associate sponsor",
    }
    universal_ad_tokens = [
        "save in", "gold daily", "starting at", "download now", "install app", "install now",
        "win cash", "cashback", "play now", "flat off", "coupon", "50% off", "40% off",
        "30% off", "20% off", "buy now", "order now", "dream11", "rummy", "betting",
        "casino", "zerodha", "groww", "angelone", "upstox", "paytm", "phonepe", "gpay",
        "girlfriend", "dating", "ai character", "create your own", "free account",
        "maruti suzuki", "aruti suzu", "powered by", "co-powered by", "special partner", "associate sponsor",
    ]
    for ad_tok in universal_ad_tokens:
        if allow_current_promo_bug and ad_tok in promo_bug_sponsors:
            continue
        if ad_tok in t_low:
            return False, text, f"Detected commercial advertisement or sponsor overlay: '{ad_tok}'"

    # 2. Watermark / Social Handle / URL / Gossip Portal Check
    portal_watermarks = ("gethucinema", "gethu cinema", "gulte", "123telugu", "tupaki", "greatandhra", "idlebrain", "filmibeat", "ap7am", "teluguone")
    if re.search(r"@[\w\.\_]{3,}", text) or re.search(r"\b(?:www\.|\.com|\.in|\.org|\.net)\b", t_low) or any(pw in t_low for pw in portal_watermarks):
        return False, text, "Detected watermark, portal logo, handle, or website URL overlay"

    if not is_bb:
        return True, text, "OK"

    # 3. Direct prior season keyword checks (English & Telugu)
    prior_season_patterns = [
        r"\bbigg\s*boss\s*[1-9]\b",
        r"\bbb\s*[1-9]\b",
        r"\bseason\s*[1-9]\b",
        r"\bseason-[1-9]\b",
        r"\bbb[1-9]\b",
        r"బిగ్[\s_-]*బాస్[\s_-]*[1-9]\b",
        r"బిగ్‌బాస్[\s_-]*[1-9]\b",
        r"సీజన్[\s_-]*[1-9]\b",
        r"బిగ్[\s_-]*బాస్[\s_-]*([1-9])",
        r"బిగ్‌బాస్[\s_-]*([1-9])",
        r"సీజన్[\s_-]*([1-9])",
    ]
    for pat in prior_season_patterns:
        if re.search(pat, t_low):
            return False, text, f"Detected prior season pattern: {pat}"

    # 4. Number + Bigg Boss co-occurrence (e.g. '9 | BIGG BOSS', '9) | BIGG BOSS', etc.)
    if "bigg boss" in t_low or "biggboss" in t_low:
        # Check old teaser promos ('coming soon' / 'grand launch')
        if "coming soon" in t_low or "grand launch" in t_low:
            return False, text, "Detected pre-launch teaser promo banner ('coming soon' / 'grand launch')"
        for s_num in range(1, 10):
            # If solitary digit 1-9 is near bigg boss
            if re.search(r"(?:^|[\s\|\:\-\(\[])" + str(s_num) + r"(?:[\s\|\:\-\)\]]|$)", t_low):
                # Ensure it's not Season 10
                if "10" not in t_low:
                    return False, text, f"Detected prior season digit {s_num} with Bigg Boss logo"

    # 4b. Pre-JioHotstar Disney+ Hotstar watermark (used only on past Seasons 4-8)
    if ("disney" in t_low and "hotstar" in t_low) or ("hotstar" in t_low and "jio" not in t_low):
        return False, text, "Detected prior-season Disney+ Hotstar watermark (Season 10 uses JioHotstar)"

    # 5. Broadcast Time Bugs / TV Channel Promos (allowed when explicitly sourcing official current Star Maa BB10 promo frames)
    if not allow_current_promo_bug:
        tv_broadcast_bugs = [
            "9.30pm", "9:30pm", "9.30 pm", "9:30 pm", "9.00pm", "9:00pm", "9.00 pm", "9:00 pm",
            "9 pm", "9pm", "10 pm", "10pm", "10.00pm", "10:00pm",
            "ఈరోజు 9", "రాత్రి 9", "సోమ - శుక్ర", "mon - fri", "mon-fri",
            "star maa", "starmaa",
        ]
        for bug in tv_broadcast_bugs:
            if bug in t_low:
                return False, text, f"Detected broadcast promo bug / time overlay: '{bug}'"

    # 5b. Pure TV promo bumper / title cards (e.g. "Family Time" or standalone "ఈరోజు" graphic cards)
    if "family time" in t_low:
        return False, text, "Detected generic TV promo title card ('Family Time')"
    if t_low.strip() in ("ఈరోజు", "eroju", "today", "tonight", "9.30pm", "9:30pm"):
        return False, text, f"Detected standalone TV promo bumper card ('{text.strip()}')"

    # 6. Clickbait / Gossip / Salary Infographic / YouTube Thumbnail Overlay Cards
    clickbait_salary_tokens = [
        "salaries per week", "salary per week", "contestants salaries", "contestant salary",
        "salaries", "salary", "remuneration", "per week", "per day", "per episode",
        "net worth", "crores", "lakhs", "wiki", "biography", "elimination leaks",
        "voting results", "voting percentage", "leaked voting", "voting poll", "live voting",
        "episode review", "promo analysis", "promo + live", "live analysis", "unseen", "house tour",
        "worst contestant", "eliminated", "shocking elimination", "breaking news",
        "troll", "day 75 troll", "ఎర్రి", "పప్పని", "బూతు",
    ]
    for cb_tok in clickbait_salary_tokens:
        if cb_tok in t_low:
            return False, text, f"Detected clickbait / salary infographic card: '{cb_tok}'"

    # 7. Known past contestants / personalities from previous seasons
    past_season_names = [
        "kalyan padala", "ashwini sri", "rohit sahni", "sivaji",
        "shanmukh", "shanmukh jaswanth", "siri hanmanth", "vj sunny", "maanas",
        "pallavi prashanth", "shobha shetty", "priyanka jain",
        "amardeep", "amar deep", "amardeep chowdary", "prashanth", "teja", "rathika", "subhashree",
        "aadi reddy", "geetu royal", "revanth", "fima", "inasulthan",
        "shiva jyothi", "himaja", "punarnavi", "sreemukhi",
        "kaushal", "kaushal manda", "geetha madhuri", "deepthi sunaina",
        "shiva rajkumar", "balakrishna", "బాలకృష్ణ", "unstoppable", "అన్‌స్టాపబుల్",
    ]
    for name in past_season_names:
        if name in t_low:
            return False, text, f"Detected past season personality: {name}"

    # 8. Politics blacklist
    political_names = [
        "ys jagan", "jagan", "ysr", "chandrababu", "pawan kalyan", "revanth reddy", "kcr", "modi",
        "bandla ganesh", "bandla", "బండ్ల గణేష్", "బండ్ల", "పవన్ కళ్యాణ్", "పవన్", "జగన్",
        "వైఎస్సార్", "చంద్రబాబు", "రేవంత్", "కేసీఆర్", "మోదీ", "రాజకీయ", "ప్రెస్ మీట్", "press meet"
    ]
    for pol in political_names:
        if pol in t_low:
            return False, text, f"Detected political leakage: {pol}"

    # 9. Foreign non-Telugu scripts (Bengali, Devanagari, Urdu/Arabic)
    if re.search(r"[\u0980-\u09FF]", text):
        return False, text, "Detected foreign Bengali script"
    if re.search(r"[\u0600-\u06FF]", text):
        return False, text, "Detected foreign Arabic/Urdu script"

    # 10. Anime, foreign political news conferences, and collage templates
    foreign_bad_tokens = [
        "anime", "manga", "trigun themes", "analysis of", "podcast",
        "bnp", "bangladesh", "narayanganj", "press conference",
        "meme template", "meme templates", "stickers pack", "wallpaper download",
        "daily news & analysis", "daily news", "zee news", "sudhir chaudhary", "w/o anivesh",
    ]
    for bad_tok in foreign_bad_tokens:
        if bad_tok in t_low:
            return False, text, f"Detected foreign/non-show token: {bad_tok}"
    if re.search(r"\bdna\b", t_low):
        return False, text, "Detected news channel overlay: DNA"

    # 11. Dense text infographic filter: Clean photos should not have walls of text
    words = [w for w in re.findall(r"\b\w+\b", t_low) if w not in {"bigg", "boss", "telugu", "10", "bb", "bb10", "star", "maa"}]
    max_words_allowed = 12 if allow_current_promo_bug else 6
    if len(words) >= max_words_allowed:
        return False, text, f"Detected excessive on-image text / infographic ({len(words)} words)"

    return True, text, "OK"
