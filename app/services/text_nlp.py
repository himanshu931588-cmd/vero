"""Deterministic NLP helpers for misinformation, sentiment, bias, tactics, and claim analysis."""

from __future__ import annotations

import re
from typing import Dict, Iterable, List, Pattern, Set, Tuple

URL_RE = re.compile(r"https?://[^\s<>'\"()]+", re.IGNORECASE)
SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?।])\s+|\n+")
WORD_RE = re.compile(r"[A-Za-z0-9'\u0900-\u097F]+")
REPEATED_CHAR_RE = re.compile(r"([A-Za-z!?.])\1{3,}")
QUOTE_RE = re.compile(r'["“”][^"“”]{12,}["“”]')
NUMBER_RE = re.compile(r"\b\d+([.,]\d+)?\s*(%|percent|crore|lakh|million|billion|rs|inr|₹|\$)?\b", re.IGNORECASE)
YEAR_RE = re.compile(r"\b(19|20)\d{2}\b")

NEGATION_WORDS = {
    "not", "no", "never", "neither", "nor", "hardly", "without", "dont", "don't",
    "isn't", "isnt", "wasn't", "wasnt", "cannot", "can't", "cant", "won't", "wont",
}

POSITIVE_WORDS = {
    "good", "great", "excellent", "amazing", "love", "like", "awesome", "fantastic",
    "wonderful", "perfect", "best", "thank", "thanks", "helpful", "informative",
    "appreciate", "verified", "accurate", "clear", "brilliant", "well", "honest",
    "true", "confirmed", "authentic", "superb", "nice", "support", "trust", "factual",
}

NEGATIVE_WORDS = {
    "bad", "terrible", "hate", "awful", "worst", "disgusting", "stupid", "dumb",
    "wrong", "false", "lies", "lie", "fake", "boring", "useless", "scam", "fraud",
    "propaganda", "misleading", "biased", "nonsense", "rubbish", "hoax", "danger",
    "dangerous", "corrupt", "cheat", "clickbait", "manipulated", "misinfo", "deceptive",
}

SENSATIONAL_PHRASES = [
    "shocking truth", "you won't believe", "they don't want you to know",
    "they dont want you to know", "100% confirmed", "100% real", "100% true",
    "exposed", "bombshell", "miracle cure", "secret trick", "share before deleted",
    "before it gets deleted", "banned video", "media won't show", "media wont show",
    "big revelation", "must watch", "must share", "breaking exclusive",
    "alert!!", "urgent!!", "sachai", "bada khulasa", "sabse bada", "turant share",
    "jaldi forward", "viral sach", "asli sach", "saboot dekho", "chaukane wala",
    "mainstream media is hiding", "secret leak", "watch till the end",
]

ATTRIBUTION_PHRASES = [
    "according to", "reported by", "told reporters", "spokesperson said",
    "official statement", "press release", "published in", "study found",
    "research shows", "ministry of", "court ruled", "data from", "survey by",
    "reuters", "associated press", "pti", "afp", "pib", "who", "rbi", "isro",
    "icmr", "mohfw", "sebi", "election commission", "supreme court", "high court",
    "peer-reviewed", "gazette notification", "official notice", "official circular",
]

BALANCED_PHRASES = [
    "however", "meanwhile", "on the other hand", "critics argue", "supporters say",
    "in response", "denied the", "clarified that", "could not independently verify",
    "yet to respond", "disputed by", "differing views", "fact check", "refuted by",
    "rejected the claim", "no evidence",
]

CLAIM_TRIGGER_WORDS = {
    "announced", "claimed", "claims", "confirmed", "banned", "launched", "passed",
    "approved", "cancelled", "dead", "arrested", "revealed", "discovered", "cure",
    "cures", "causes", "guaranteed", "free", "subsidy", "scheme", "election",
    "budget", "tax", "penalty", "fine", "mandatory", "deleted", "charged",
    "crore", "lakh", "billion", "million", "percent", "rupees", "rs", "blocked",
    "suspended", "declared", "verified", "rejected", "clarified",
}

MANIPULATION_TACTICS: Dict[str, List[str]] = {
    "False Urgency": [
        "right now", "immediately", "act fast", "tonight", "midnight", "last chance",
        "before deleted", "before it is deleted", "limited time", "turant", "jaldi",
        "within 24 hours", "expire today", "account will be blocked",
    ],
    "Conspiracy Framing": [
        "they don't want you to know", "they dont want you to know", "media won't show",
        "media wont show", "hidden truth", "secret agenda", "mainstream media is hiding",
        "cover up", "cover-up", "deep state", "big pharma", "paid media", "suppressed",
    ],
    "Miracle / Too-Good-To-Be-True": [
        "miracle cure", "100% cure", "guaranteed return", "double your money",
        "free recharge", "free laptop", "free smartphone", "overnight", "secret trick",
        "cures all disease", "instant cash", "no registration required",
    ],
    "Unverified Authority Appeal": [
        "nasa confirmed", "unesco declared", "who secretly", "doctors are shocked",
        "scientists admit", "forwarded as received", "insider revealed", "supreme court secret",
        "rbi secret", "whatsapp team announced",
    ],
    "Fear-Mongering": [
        "account will be deleted", "arrest warrant", "electricity disconnected",
        "sim card blocked", "kyc suspended", "poisonous", "deadly virus", "panic",
        "emergency alert", "curfew imposed", "bank account frozen",
    ],
}

TOPIC_KEYWORDS: Dict[str, Set[str]] = {
    "Indian Politics": {
        "modi", "bjp", "congress", "rahul", "gandhi", "parliament", "election",
        "elections", "lok sabha", "rajya sabha", "kejriwal", "aap", "cm", "pm",
        "minister", "government", "govt", "vote", "evm", "nda", "india bloc",
    },
    "Government Policy & Schemes": {
        "scheme", "yojana", "subsidy", "aadhaar", "pan", "upi", "rbi", "tax", "gst",
        "pension", "ration", "passport", "bill", "act", "policy", "circular", "pib",
    },
    "Indian History": {
        "independence", "freedom", "bose", "netaji", "nehru", "patel", "ambedkar",
        "bhagat singh", "mughal", "british", "1947", "history", "historical", "ina",
    },
    "Health & Medicine": {
        "covid", "vaccine", "medicine", "cure", "cancer", "diabetes", "doctor",
        "hospital", "virus", "disease", "health", "remedy", "ayurvedic", "who",
        "side effect", "infection", "garlic", "lemon", "turmeric", "boil", "icmr",
    },
    "Economy & Finance": {
        "bank", "banks", "rupee", "inflation", "gdp", "stock", "market", "crypto",
        "investment", "loan", "interest", "note", "currency", "demonetisation",
        "atm", "credit card", "salary", "kyc", "otp", "sebi",
    },
    "Science & Technology": {
        "isro", "nasa", "ai", "artificial intelligence", "5g", "satellite", "space",
        "quantum", "whatsapp", "meta", "google", "iphone", "hack", "cyber",
    },
    "Security & Communal": {
        "riot", "attack", "terror", "army", "border", "pakistan", "china", "police",
        "mob", "communal", "blast", "curfew", "emergency",
    },
    "Entertainment & Viral": {
        "bollywood", "actor", "celebrity", "gaming", "vlog", "elvish", "youtuber",
        "movie", "viral", "meme", "trending", "instagram", "reel",
    },
}

RIGHT_FRAMING = {
    "anti-national", "tukde", "sickular", "appeasement", "libtard", "urban naxal",
    "masterstroke", "vishwaguru",
}
LEFT_FRAMING = {
    "bhakt", "andhbhakt", "godi", "fascist", "dictatorship", "crony", "jumla",
    "saffronization",
}
EMOTIONAL_WORDS = {
    "outrage", "fury", "shocking", "horrifying", "unbelievable", "evil", "traitor",
    "heroic", "disaster", "destroy", "destroyed", "slammed", "blasted", "crushed",
    "panic", "chaos", "urgent", "alarming", "shameful", "disgrace", "exposed",
}


def _compile_phrase_map(phrases: Iterable[str]) -> List[Tuple[str, Pattern[str]]]:
    compiled: List[Tuple[str, Pattern[str]]] = []
    for phrase in phrases:
        p = phrase.lower().strip()
        if not p:
            continue
        compiled.append((phrase, re.compile(r"(?<!\w)" + re.escape(p) + r"(?!\w)")))
    return compiled


_SENSATIONAL_COMPILED = _compile_phrase_map(SENSATIONAL_PHRASES)
_ATTRIBUTION_COMPILED = _compile_phrase_map(ATTRIBUTION_PHRASES)
_BALANCED_COMPILED = _compile_phrase_map(BALANCED_PHRASES)
_CLAIM_TRIGGER_COMPILED = _compile_phrase_map(CLAIM_TRIGGER_WORDS)
_RIGHT_COMPILED = _compile_phrase_map(RIGHT_FRAMING)
_LEFT_COMPILED = _compile_phrase_map(LEFT_FRAMING)
_EMOTIONAL_COMPILED = _compile_phrase_map(EMOTIONAL_WORDS)
_TOPIC_COMPILED = {topic: _compile_phrase_map(kws) for topic, kws in TOPIC_KEYWORDS.items()}
_TACTIC_COMPILED = {name: _compile_phrase_map(kws) for name, kws in MANIPULATION_TACTICS.items()}


def _match_compiled(text_lower: str, compiled: List[Tuple[str, Pattern[str]]]) -> List[str]:
    return [phrase for phrase, pattern in compiled if pattern.search(text_lower)]


def count_phrase_hits(text_lower: str, phrases: List[str] | Set[str]) -> List[str]:
    """Match whole words/phrases cleanly so 'like' doesn't match 'likely'."""
    hits: List[str] = []
    for phrase in phrases:
        p = phrase.lower().strip()
        if not p:
            continue
        pattern = r"(?<!\w)" + re.escape(p) + r"(?!\w)"
        if re.search(pattern, text_lower):
            hits.append(phrase)
    return hits


def extract_urls(text: str) -> List[str]:
    raw = URL_RE.findall(text)
    cleaned: List[str] = []
    seen: Set[str] = set()
    for url in raw:
        trimmed = url.rstrip(".,;:!?)]}\"'")
        if trimmed not in seen:
            seen.add(trimmed)
            cleaned.append(trimmed)
    return cleaned


def detect_topics(text: str) -> List[str]:
    text_lower = text.lower()
    scored = []
    for topic, compiled in _TOPIC_COMPILED.items():
        hits = _match_compiled(text_lower, compiled)
        if hits:
            scored.append((len(hits), topic))
    scored.sort(reverse=True)
    return [topic for _, topic in scored[:3]] or ["General News"]


def detect_manipulation_tactics(text_lower: str) -> List[Dict[str, object]]:
    """Identify rhetorical manipulation tactics commonly seen in misinformation."""
    detected: List[Dict[str, object]] = []
    for tactic_name, compiled in _TACTIC_COMPILED.items():
        matches = _match_compiled(text_lower, compiled)
        if matches:
            detected.append(
                {
                    "tactic": tactic_name,
                    "matches": matches[:4],
                    "severity": "high" if len(matches) >= 2 else "medium",
                }
            )
    return detected


def _classify_claim_category(sentence_lower: str) -> str:
    if any(w in sentence_lower for w in ("cure", "vaccine", "medicine", "disease", "virus", "health", "doctor")):
        return "health"
    if any(w in sentence_lower for w in ("otp", "kyc", "free recharge", "prize", "lottery", "account will be deleted")):
        return "scam_threat"
    if any(w in sentence_lower for w in ("rs", "₹", "rupee", "tax", "bank", "rbi", "crore", "lakh", "gdp")):
        return "financial"
    if any(w in sentence_lower for w in ("election", "minister", "govt", "government", "parliament", "scheme", "yojana")):
        return "political"
    if re.search(r"\d+\s*(%|percent|million|billion|crore|lakh)", sentence_lower):
        return "statistical"
    return "general"


def extract_claims_detailed(text: str, max_claims: int = 5) -> List[Dict[str, object]]:
    """Extract verifiable factual claims with confidence score and category."""
    candidates: List[Tuple[int, str, str]] = []
    for raw_sentence in SENTENCE_SPLIT_RE.split(text.strip()):
        sentence = " ".join(raw_sentence.split())
        if len(sentence) < 25 or len(sentence) > 280:
            continue
        lower = sentence.lower()
        score = 0
        if NUMBER_RE.search(lower):
            score += 2
        if YEAR_RE.search(lower):
            score += 1
        trigger_hits = _match_compiled(lower, _CLAIM_TRIGGER_COMPILED)
        score += min(3, len(trigger_hits))
        if score >= 2:
            candidates.append((score, sentence, _classify_claim_category(lower)))

    candidates.sort(key=lambda item: item[0], reverse=True)
    seen: Set[str] = set()
    results: List[Dict[str, object]] = []
    for score, sentence, category in candidates:
        key = sentence.lower()[:60]
        if key not in seen:
            seen.add(key)
            results.append(
                {
                    "text": sentence,
                    "category": category,
                    "checkability_score": min(100, score * 20),
                }
            )
        if len(results) >= max_claims:
            break
    return results


def extract_claims(text: str, max_claims: int = 5) -> List[str]:
    """Extract sentences that appear to assert verifiable factual claims."""
    return [str(item["text"]) for item in extract_claims_detailed(text, max_claims=max_claims)]


def analyze_sentiment(text: str) -> Dict[str, object]:
    """Word-boundary sentiment scoring with negation window handling."""
    tokens = [t.lower() for t in WORD_RE.findall(text)]
    if not tokens:
        return {"label": "Neutral", "score": 0.0, "positive_hits": 0, "negative_hits": 0}

    pos = 0
    neg = 0
    for idx, token in enumerate(tokens):
        negated = any(t in NEGATION_WORDS for t in tokens[max(0, idx - 2) : idx])
        if token in POSITIVE_WORDS:
            if negated:
                neg += 1
            else:
                pos += 1
        elif token in NEGATIVE_WORDS:
            if negated:
                pos += 1
            else:
                neg += 1

    total = pos + neg
    if total == 0:
        return {"label": "Neutral", "score": 0.0, "positive_hits": 0, "negative_hits": 0}

    norm = round((pos - neg) / total, 2)
    if pos > neg:
        label = "Positive"
    elif neg > pos:
        label = "Negative"
    else:
        label = "Neutral"
    return {"label": label, "score": norm, "positive_hits": pos, "negative_hits": neg}


def analyze_text_signals(text: str) -> Dict[str, object]:
    """Comprehensive deterministic linguistic, tactic, readability & credibility analysis."""
    text_lower = text.lower()
    words = WORD_RE.findall(text)
    word_count = len(words)
    sentences = [s.strip() for s in SENTENCE_SPLIT_RE.split(text.strip()) if s.strip()]
    sentence_count = max(1, len(sentences)) if words else 0
    avg_sentence_length = round(word_count / sentence_count, 1) if sentence_count else 0.0
    unique_words = {w.lower() for w in words}
    lexical_diversity = round(len(unique_words) / word_count, 2) if word_count else 0.0

    # Uppercase ratio (ignore short acronyms <= 3 chars)
    alpha_words = [w for w in words if w.isalpha() and len(w) > 3]
    caps_words = [w for w in alpha_words if w.isupper()]
    caps_ratio = round(len(caps_words) / len(alpha_words), 2) if alpha_words else 0.0

    excl_count = text.count("!")
    quest_count = text.count("?")
    repeated_char_hits = len(REPEATED_CHAR_RE.findall(text))

    sensational_hits = _match_compiled(text_lower, _SENSATIONAL_COMPILED)
    attribution_hits = _match_compiled(text_lower, _ATTRIBUTION_COMPILED)
    balanced_hits = _match_compiled(text_lower, _BALANCED_COMPILED)
    emotional_hits = _match_compiled(text_lower, _EMOTIONAL_COMPILED)
    right_hits = _match_compiled(text_lower, _RIGHT_COMPILED)
    left_hits = _match_compiled(text_lower, _LEFT_COMPILED)
    tactics = detect_manipulation_tactics(text_lower)
    has_quotes = bool(QUOTE_RE.search(text))
    has_numbers = bool(NUMBER_RE.search(text_lower))

    # Sensationalism score (0-100)
    sensational_score = min(
        100,
        len(sensational_hits) * 24
        + len(emotional_hits) * 8
        + (20 if caps_ratio > 0.25 else 10 if caps_ratio > 0.12 else 0)
        + min(20, max(0, excl_count - 1) * 5)
        + min(10, max(0, quest_count - 2) * 3)
        + min(12, repeated_char_hits * 4),
    )

    # Bias framing indicator (0 = neutral, 100 = strongly loaded)
    partisan_total = len(right_hits) + len(left_hits)
    bias_score = min(
        100,
        partisan_total * 28 + len(emotional_hits) * 10 + (15 if sensational_hits else 0),
    )

    if partisan_total == 0 and len(emotional_hits) <= 1 and not sensational_hits:
        bias_label = "Neutral / Objective Tone"
    elif len(right_hits) > len(left_hits):
        bias_label = "Right-Leaning Framing Cues"
    elif len(left_hits) > len(right_hits):
        bias_label = "Left-Leaning Framing Cues"
    elif partisan_total > 0:
        bias_label = "Mixed Partisan Framing"
    else:
        bias_label = "Emotionally Loaded Tone"

    # Journalistic evidence score (0-100)
    evidence_score = min(
        100,
        len(attribution_hits) * 22
        + len(balanced_hits) * 18
        + (15 if has_quotes else 0)
        + (10 if has_numbers else 0)
        + (10 if word_count >= 120 else 0),
    )

    topics = detect_topics(text)
    detailed_claims = extract_claims_detailed(text)
    claims = [str(c["text"]) for c in detailed_claims]
    sentiment = analyze_sentiment(text)
    urls = extract_urls(text)

    if evidence_score >= 55 and sensational_score < 35 and len(tactics) == 0:
        factuality = "High"
    elif sensational_score >= 60 or len(tactics) >= 2 or (partisan_total >= 2 and not attribution_hits):
        factuality = "Low"
    else:
        factuality = "Medium"

    return {
        "word_count": word_count,
        "char_count": len(text),
        "sentence_count": sentence_count,
        "avg_sentence_length": avg_sentence_length,
        "lexical_diversity": lexical_diversity,
        "caps_ratio": caps_ratio,
        "caps_word_count": len(caps_words),
        "exclamation_count": excl_count,
        "repeated_char_hits": repeated_char_hits,
        "sensational_score": sensational_score,
        "sensational_phrases": sensational_hits,
        "emotional_words": emotional_hits,
        "attribution_hits": attribution_hits,
        "balanced_hits": balanced_hits,
        "manipulation_tactics": tactics,
        "has_quotes": has_quotes,
        "has_numbers": has_numbers,
        "evidence_score": evidence_score,
        "bias_score": bias_score,
        "bias_label": bias_label,
        "factuality_rating": factuality,
        "topics": topics,
        "claims": claims,
        "claims_detailed": detailed_claims,
        "sentiment": sentiment,
        "embedded_urls": urls,
        "indian_context": any(
            t in {"Indian Politics", "Government Policy & Schemes", "Indian History", "Security & Communal"}
            for t in topics
        ),
    }
