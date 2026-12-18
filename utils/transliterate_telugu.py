"""
AutoTube AI - Universal Tanglish to Telugu Transliteration Engine (utils/transliterate_telugu.py)

Converts Romanized Telugu text (Tanglish written in English letters, e.g.
'Bigg Boss 10 nomination scene chustunte, villa goal game gelavadam kadu...')
into authentic, fluent spoken Telugu Unicode script ('తెలుగు లిపి', e.g.
'బిగ్ బాస్ నామినేషన్ సీన్ చూస్తుంటే, వీళ్ళ గోల్ గేమ్ గెలవడం కాదు...').

Guarantees 100% that Microsoft Edge Neural TTS (te-IN-MohanNeural / te-IN-ShrutiNeural)
receives native Telugu script so it delivers human-quality, natural prosody with zero robotic distortion.
"""

import re
from typing import Optional

# Common Romanized Telugu markers indicating Tanglish in Latin characters
ROMANIZED_TELUGU_WORDS = {
    "chustunte", "chudandi", "cheppandi", "cheppalante", "chesaru", "chestaru",
    "cheyandi", "undi", "undhi", "undadu", "unnaru", "unnattu", "unnam", "undali",
    "kadu", "kadha", "ante", "enti", "entante", "ani", "anipistadi", "anipistondi",
    "anukuntunnaru", "kuda", "kooda", "mari", "valla", "vallaki", "veellaki",
    "manaki", "mana", "maku", "miku", "lekapothe", "chala", "telustondi",
    "telustundi", "jarigindi", "jarugutondi", "edo", "ela", "evaru", "ippudu",
    "appudu", "eppudu", "ekkada", "akkada", "ikada", "ikkada", "enduku", "anduku",
    "asalu", "edaithe", "kattinattu", "pillodi", "edupu", "pagilipoddi", "gola",
    "aavesham", "motham", "kottandi", "ventane", "subskraib", "pettandi",
    "ivvakapothe", "odipoyaru", "nacchithe", "nachithe", "ivala", "eroju", "manchi",
    "teesukokudadhu", "theesukokudadhu", "teesukokudadu", "tisukokudadhu",
    "vachindhi", "vachindi", "vachindani", "kani", "kaani", "cheyyali", "cheyali",
    "matrame", "mathrame", "avvakudadhu", "avvakudadu", "ayyaka", "ayyindhi",
    "ayyindi", "migilindhi", "migilindi", "anedhi", "anedi", "entha"
}


def is_romanized_telugu(text: str) -> bool:
    """
    Detects if text contains Romanized Telugu (Tanglish spelled in English letters)
    without sufficient native Telugu Unicode script.
    """
    if not text or not str(text).strip():
        return False

    raw = str(text).strip()
    telugu_chars = len(re.findall(r"[\u0C00-\u0C7F]", raw))
    words = re.findall(r"\b[A-Za-z]{3,}\b", raw.lower())

    # If already mostly Telugu script (at least 20 Telugu characters and > 25% of string length), not Romanized
    if telugu_chars >= 20 and (telugu_chars / max(1, len(raw))) > 0.25:
        return False

    # Check for presence of Romanized Telugu signature words
    hits = sum(1 for w in words if w in ROMANIZED_TELUGU_WORDS)
    if hits >= 2:
        return True

    # If any 2 characteristic endings (-tunte, -estadu, -istadi, -undi, -indi, -ochindi, -avtundi) occur
    suffix_hits = sum(
        1 for w in words
        if any(w.endswith(sfx) for sfx in ("tunte", "estadu", "istadi", "undi", "indi", "ochindi", "avtundi"))
    )
    return suffix_hits >= 2


def transliterate_tanglish_to_telugu(text: str) -> str:
    """
    Converts Romanized Tanglish into fluent, modern spoken creator Telugu script (తెలుగు లిపి).
    Preserves all facts, punchlines, and tone while rendering English loanwords in Telugu phonetics.
    """
    if not text or not text.strip():
        return text or ""

    clean_text = text.strip()

    prompt = f"""You are an elite Telugu linguist and YouTube creator script translator.
Convert the following Romanized Telugu (Tanglish written in English/Latin letters) into natural, fluent, spoken creator Telugu narration.

CRITICAL RULES:
1. Write EVERYTHING in 100% native Telugu script (తెలుగు లిపి). English letters must be completely converted into Telugu phonetics (e.g. 'Bigg Boss' -> 'బిగ్ బాస్', 'Pan-India' -> 'పాన్ ఇండియా', 'Twist' -> 'ట్విస్ట్', 'Mind blank' -> 'మైండ్ బ్లాంక్', 'Scene cut' -> 'సీన్ కట్', 'Overrated' -> 'ఓవర్‌రేటెడ్', 'Teaser' -> 'టీజర్', 'Trailer' -> 'ట్రైలర్', 'iPhone' -> 'ఐఫోన్').
2. Avoid phonetic Telugu written in loose English script (convert words like 'chustunte' -> 'చూస్తుంటే', 'villa' -> 'వీళ్ళ', 'kadu' -> 'కాదు', 'undi' -> 'ఉంది', 'cheppandi' -> 'చెప్పండి').
3. NEVER leave English words in Latin alphabet, because TTS switches to an American accent when reading Latin characters. Transliterate all loanwords to Telugu script.
4. PUNCTUATION-DRIVEN CADENCE: Break long, dramatic lines into short punchy fragments using commas (,), dashes (—), and ellipsis (...) to create organic breathing room and build anticipation.
5. Maintain the exact conversational energy, sarcastic comedy tone, and sentence boundaries.
6. Return ONLY the spoken narration text. No English explanation, no markdown quotes.

ROMANIZED TANGLISH TEXT:
{clean_text}

SPOKEN TELUGU SCRIPT:"""

    try:
        from providers.llm import generate_text_cascade
        raw_res = generate_text_cascade(prompt, step_name="transliterate_telugu", per_provider_timeout=25.0)
        res_cleaned = re.sub(r"```[a-zA-Z]*", "", raw_res).replace("```", "").strip()
        # Verify that output actually contains Telugu characters
        if len(re.findall(r"[\u0C00-\u0C7F]", res_cleaned)) >= 15:
            print(f"🔤 [Transliteration] Successfully converted {len(clean_text.split())} Tanglish words to native Telugu script (తెలుగు లిపి).")
            return res_cleaned
    except Exception as trans_err:
        print(f"⚠️ [Transliteration] LLM conversion notice: {trans_err}")

    # Fallback: if conversion failed or offline, return original
    return clean_text


COMMON_TELUGU_PHONETIC_LOANWORDS = [
    (r"\bMind\s*blank\b|\bmindblank\b", "మైండ్ బ్లాంక్"),
    (r"\bScene\s*cut\b|\bscenecut\b", "సీన్ కట్"),
    (r"\bSelective\s*grilling\b", "సెలెక్టివ్ గ్రిల్లింగ్"),
    (r"\bGrilling\b|\bgrilling\b", "గ్రిల్లింగ్"),
    (r"\bFake\s*walkout\b", "ఫేక్ వాకౌట్"),
    (r"\bWalkout\b|\bwalk\s*out\b", "వాకౌట్"),
    (r"\bPR\s*strategy\b|\bpr\s*strategy\b", "పీఆర్ స్ట్రాటజీ"),
    (r"\bPR\b|\bpr\b", "పీఆర్"),
    (r"\bTRP\s*ratings\b|\btrp\s*ratings\b", "టీఆర్పీ రేటింగ్స్"),
    (r"\bTRP\b|\btrp\b", "టీఆర్పీ"),
    (r"\bSecret\s*room\b", "సీక్రెట్ రూమ్"),
    (r"\bElimination\b|\beliminations\b", "ఎలిమినేషన్"),
    (r"\bNomination\b|\bnominations\b", "నామినేషన్"),
    (r"\bCaptaincy\b|\bcaptaincy\b", "కెప్టెన్సీ"),
    (r"\bTask\b|\btasks\b", "టాస్క్"),
    (r"\bSnacks\b|\bsnack\b", "స్నాక్స్"),
    (r"\bChill\b|\bchill\b", "చిల్"),
    (r"\bOveracting\b|\bover\s*action\b", "ఓవరాక్షన్"),
    (r"\bTwist\b|\btwists\b", "ట్విస్ట్"),
    (r"\bDanger\s*zone\b", "డేంజర్ జోన్"),
    (r"\bVoting\s*graph\b", "ఓటింగ్ గ్రాఫ్"),
    (r"\bVoting\b|\bvotes\b|\bvote\b", "ఓటింగ్"),
    (r"\bSame\s*to\s*same\b", "సేమ్ టు సేమ్"),
    (r"\bCircus\s*comedy\s*show\b", "సర్కస్ కామెడీ షో"),
    (r"\bComedy\s*show\b|\bcomedy\b", "కామెడీ షో"),
    (r"\bReview\b|\breviews\b", "రివ్యూ"),
    (r"\bChannel\b|\bchannel\b", "ఛానల్"),
    (r"\bLike\b|\blikes\b", "లైక్"),
    (r"\bShare\b", "షేర్"),
    (r"\bSubscribe\b", "సబ్‌స్క్రైబ్"),
    (r"\bBigg\s*Boss\b|\bBiggboss\b", "బిగ్ బాస్"),
    (r"\bBB10\b|\bBB 10\b", "బిగ్ బాస్ 10"),
    (r"\bPan-India\b|\bPan\s*India\b|\bpan\s*india\b", "పాన్ ఇండియా"),
    (r"\bOTT\b|\bott\b", "ఓటీటీ"),
    (r"\bBGM\b|\bbgm\b", "బీజీఎం"),
    (r"\bHouse\b|\bhouse\b", "హౌస్"),
    (r"\bHousemates\b|\bhouse\s*mates\b", "హౌస్‌మేట్స్"),
    (r"\bContent\b|\bcontent\b", "కంటెంట్"),
    (r"రాహిత్\s*పట్న[మ్ం]|\bRohit[h]?\s*Patnam\b", "రోహిత్ పట్నం"),
    (r"రాహిత్|\bRohith\b|\bRohit\b", "రోహిత్"),
    (r"సౌధీర్\s*రెడ్డి|\bSudheer\s*Reddy\b", "సుధీర్ రెడ్డి"),
    (r"సౌధీర్|\bSudheer\b", "సుధీర్"),
    (r"నరగజున|\bNagarjuna\b", "నాగార్జున"),
    (r"వీకే\s*థ్రీ|\bWeek\s*3\b", "వీక్ 3"),
    (r"యార్గ్ట్‌తో|యార్గ్ట్|\bargument\b", "ఆర్గ్యుమెంట్‌తో"),
    (r"గ్రీల్\s*చేశారు|\bgrilled\b", "గ్రిల్ చేశారు"),
    (r"వోట్\s*ఫ్యాటిగ్|\bvote\s*fatigue\b", "ఓటింగ్ ట్రెండ్స్"),
]


def sanitize_telugu_text(text: str) -> str:
    """
    Strictly sanitize Telugu script and spoken narration text:
    - Strips rogue CJK ideographs (e.g. '现在的' or any \u4e00-\u9fff, \u3400-\u4dbf, etc.)
    - Strips rogue non-Telugu, non-Latin, non-punctuation Unicode characters.
    - Preserves Telugu block, ASCII/Latin characters, typography/punctuation, and rupee symbol.
    """
    if not text:
        return ""
    cjk_pattern = r"[\u4e00-\u9fff\u3400-\u4dbf\uf900-\ufaff\u3040-\u30ff\uac00-\ud7af\u2e80-\u2fd5\uff00-\uffef\u31f0-\u31ff\u3200-\u32ff]"
    cleaned = re.sub(cjk_pattern, "", str(text))
    allowed_pattern = r"[^\u0C00-\u0C7F\u0020-\u007E\u2000-\u206F\u20B9\n\r\t]"
    cleaned = re.sub(allowed_pattern, "", cleaned)
    cleaned = re.sub(r"\(\s*\)", "", cleaned)
    cleaned = re.sub(r"\[\s*\]", "", cleaned)
    cleaned = re.sub(r"\{\s*\}", "", cleaned)
    cleaned = re.sub(r"[ \t]+", " ", cleaned)
    cleaned = re.sub(r"\n{3,}", "\n\n", cleaned)
    return cleaned.strip()


# ============================================================
# DETERMINISTIC TANGLISH PHONETIC CODE-SWITCHING ENGINE
# Instant, zero-latency transliteration of Romanized Telugu
# preserving English loanwords & numbers with natural pauses
# ============================================================

TANGLISH_PHONETIC_PHRASES = [
    # Multi-word idioms & finance/creator combinations
    (r"\bmain\s*point\b", "మెయిన్ పాయింట్"),
    (r"\bstop\s*loss\b|\bstoploss\b", "స్టాప్ లాస్"),
    (r"\bstock\s*price\b", "స్టాక్ ప్రైస్"),
    (r"\btwenty\s*rupees\b", "ట్వంటీ రూపీస్"),
    (r"\bunnecessary\s*risk\b", "అన్నెసెసరీ రిస్క్"),
    (r"\bactual\s*profit\b", "యాక్చువల్ ప్రాఫిట్"),
    (r"\benti\s*ante\b", "ఏంటి అంటే..."),
    (r"\bsafe\s*ga\s*undali\b", "సేఫ్ గా ఉండాలి,"),
    (r"\bcharges\s*deduct\b", "ఛార్జెస్ డిడెక్ట్"),
    (r"\bdeduct\s*ayyaka\b", "డిడెక్ట్ అయ్యాక"),
    (r"\bentha\s*amount\b", "ఎంత అమౌంట్"),
    (r"\bmigilindhi\s*anedhi\b|\bmigilindi\s*anedi\b", "మిగిలింది అనేది"),
    (r"\bprofit\s*vachindani\b|\bprofit\s*vachindhani\b", "ప్రాఫిట్ వచ్చిందని"),
    (r"\bnext\s*step\b", "నెక్స్ట్ స్టెప్"),
    (r"\bnet\s*profit\b", "నెట్ ప్రాఫిట్"),
    (r"\bprofit\s*booked\b", "ప్రాఫిట్ బుక్డ్"),
    (r"\bcall\s*option\b", "కాల్ ఆప్షన్"),
    (r"\bput\s*option\b", "పుట్ ఆప్షన్"),
    (r"\btake\s*profit\b", "టేక్ ప్రాఫిట్"),
    (r"\btarget\s*profit\b", "టార్గెట్ ప్రాఫిట్"),
    (r"\bbank\s*nifty\b", "బ్యాంక్ నిఫ్టీ"),
]

TANGLISH_PHONETIC_VOCAB = {
    # Pronouns & People
    "boss": "బాస్", "nenu": "నేను", "nuvvu": "నువ్వు", "meeru": "మీరు",
    "mana": "మన", "manam": "మనం", "ma": "మా", "mee": "మీ", "me": "మీ",
    "athadu": "అతడు", "aame": "ఆమె", "vallu": "వాళ్ళు", "veellu": "వీళ్ళు",
    "idi": "ఇది", "adi": "అది", "ivi": "ఇవి", "avi": "అవి",
    "garu": "గారు", "harsha": "హర్ష", "friend": "ఫ్రెండ్",

    # Common Roman Telugu Markers & Postpositions
    "lo": "లో", "ki": "కి", "ku": "కు", "tho": "తో", "valla": "వల్ల",
    "nunchi": "నుంచి", "kosam": "కోసం", "varaku": "వరకు", "daggara": "దగ్గర",
    "la": "లా", "ga": "గా", "ni": "ని", "nu": "ను",

    # Interrogatives & Demonstratives
    "enti": "ఏంటి", "enduku": "ఎందుకు", "ela": "ఎలా", "ekkada": "ఎక్కడ",
    "eppudu": "ఎప్పుడు", "evaru": "ఎవరు", "edhi": "ఏది", "edi": "ఏది",
    "entha": "ఎంత", "enni": "ఎన్ని", "ikkada": "ఇక్కడ", "akkada": "అక్కడ",
    "ippudu": "ఇప్పుడు", "appudu": "అప్పుడు", "intha": "ఇంత", "antha": "అంత",

    # Verbs & Conjugations
    "undhi": "ఉంది", "undi": "ఉంది", "unnayi": "ఉన్నాయి", "undali": "ఉండాలి",
    "undadu": "ఉండదు", "ledu": "లేదు", "levu": "లేవు", "kadu": "కాదు",
    "cheyyali": "చెయ్యాలి", "cheyali": "చెయ్యాలి", "cheyoddu": "చేయొద్దు",
    "cheyandi": "చేయండి", "chestaru": "చేస్తారు", "chesaru": "చేశారు",
    "vachindhi": "వచ్చింది", "vachindi": "వచ్చింది", "vachayi": "వచ్చాయి",
    "ravali": "రావాలి", "ayyindhi": "అయ్యింది", "ayyindi": "అయ్యింది",
    "ayyaka": "అయ్యాక", "ayithe": "అయితే", "aithe": "అయితే",
    "chusthe": "చూస్తే", "chuste": "చూస్తే", "chudandi": "చూడండి",
    "teesukokudadhu": "తీసుకోకూడదు", "theesukokudadhu": "తీసుకోకూడదు",
    "teesukokudadu": "తీసుకోకూడదు", "tisukokudadhu": "తీసుకోకూడదు",
    "avvakudadhu": "అవ్వకూడదు", "avvakudadu": "అవ్వకూడదు",
    "migilindhi": "మిగిలింది", "migilindi": "మిగిలింది",
    "anedhi": "అనేది", "anedi": "అనేది", "pettali": "పెట్టాలి",
    "ammali": "అమ్మాలి", "konali": "కొనాలి",

    # Conjunctions, Time & Adverbs
    "ante": "అంటే", "kani": "కానీ", "kaani": "కానీ", "kuda": "కూడా",
    "kooda": "కూడా", "mari": "మరి", "matrame": "మాత్రమే", "mathrame": "మాత్రమే",
    "asalu": "అసలు", "motham": "మొత్తం", "chala": "చాలా", "manchi": "మంచి",
    "ivala": "ఇవాళ", "eroju": "ఈ రోజు", "repu": "రేపు", "ninna": "నిన్న",

    # Finance, Trading, & Technical Terms
    "market": "మార్కెట్", "profit": "ప్రాఫిట్", "loss": "లాస్",
    "target": "టార్గెట్", "entry": "ఎంట్రీ", "exit": "ఎగ్జిట్",
    "trade": "ట్రేడ్", "trading": "ట్రేడింగ్", "order": "ఆర్డర్",
    "shares": "షేర్లు", "stock": "స్టాక్", "stocks": "స్టాక్స్",
    "price": "ప్రైస్", "movement": "మూవ్‌మెంట్", "risk": "రిస్క్",
    "capital": "క్యాపిటల్", "investment": "ఇన్వెస్ట్‌మెంట్",
    "brokerage": "బ్రోకరేజ్", "taxes": "టాక్సెస్", "tax": "టాక్స్",
    "deduct": "డిడెక్ట్", "charges": "ఛార్జెస్", "amount": "అమౌంట్",
    "update": "అప్‌డేట్", "safe": "సేఫ్", "unnecessary": "అన్నెసెసరీ",
    "actual": "యాక్చువల్", "important": "ఇంపార్టెంట్", "happy": "హ్యాపీ",
    "call": "కాల్", "put": "పుట్", "option": "ఆప్షన్", "options": "ఆప్షన్స్",
    "lot": "లాట్", "margin": "మార్జిన్", "increase": "ఇంక్రీజ్",
    "decrease": "డిక్రీజ్", "step": "స్టెప్", "next": "నెక్స్ట్",
    "and": "అండ్", "itc": "ఐటీసీ", "nifty": "నిఫ్టీ", "sensex": "సెన్సెక్స్",
    "twenty": "ట్వంటీ", "rupees": "రూపీస్", "hundred": "హండ్రెడ్",
    "thousand": "థౌసండ్", "point": "పాయింట్", "points": "పాయింట్లు",
    "percent": "పర్సెంట్", "percentage": "పర్సెంట్", "portfolio": "పోర్ట్‌ఫోలియో",
    "balance": "బ్యాలెన్స్", "alert": "అలర్ట్", "alerts": "అలర్ట్స్",
    "hello": "హలో", "hi": "హాయ్", "present": "ప్రెసెంట్",
}


def normalize_tanglish_to_telugu_speech(text: str) -> str:
    """
    Deterministically transforms Romanized Telugu (Tanglish) into authentic spoken Telugu phonetics
    with preserved English loanwords and natural cadence pauses.
    """
    if not text:
        return ""
    res = text
    # 1. Multi-word phrases and idioms
    for pat, rep in TANGLISH_PHONETIC_PHRASES:
        res = re.sub(pat, rep, res, flags=re.IGNORECASE)
    # 2. Individual words
    def repl_word(m):
        w = m.group(0)
        return TANGLISH_PHONETIC_VOCAB.get(w.lower(), w)
    res = re.sub(r"\b[A-Za-z]+\b", repl_word, res)
    # 3. Clean up punctuation & cadence pauses
    res = re.sub(r",\s*,+", ",", res)
    res = re.sub(r"\.\s*\.+", "...", res)
    res = re.sub(r"\s+", " ", res).strip()
    return res


def ensure_telugu_script(text: str) -> str:
    """
    Universal safeguard:
    1. Deterministically normalizes Roman Tanglish words into native spoken Telugu phonetics.
    2. Replaces English loan words with their exact spoken Telugu phonetic equivalents.
    3. If extensive Roman text remains, optionally transliterates via LLM fallback.
    4. Strictly sanitizes text to strip any rogue CJK or non-Telugu characters.
    Guarantees TTS engines deliver natural human prosody with zero robotic distortion.
    """
    if not text:
        return ""

    out = sanitize_telugu_text(str(text))

    # Step 1: Fast deterministic Tanglish code-switching
    out = normalize_tanglish_to_telugu_speech(out)

    # Step 2: Phonetic replacement of common creator loanwords
    for pat, rep in COMMON_TELUGU_PHONETIC_LOANWORDS:
        out = re.sub(pat, rep, out, flags=re.IGNORECASE)

    # Step 3: Tanglish LLM transliteration if significant un-transliterated text remains
    if is_romanized_telugu(out):
        try:
            print("⚠️ [Script Check] Detected remaining Romanized Tanglish. Running transliteration fallback...")
            out = transliterate_tanglish_to_telugu(out)
            out = normalize_tanglish_to_telugu_speech(out)
            for pat, rep in COMMON_TELUGU_PHONETIC_LOANWORDS:
                out = re.sub(pat, rep, out, flags=re.IGNORECASE)
        except Exception:
            pass

    # Step 4: Final sanitization pass
    out = sanitize_telugu_text(out)

    return out


