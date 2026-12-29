"""Deterministic NLP helpers for misinformation, sentiment, bias, and claim analysis."""

from __future__ import annotations

import re
from typing import Dict, List, Set

URL_RE = re.compile(r"https?://[^\s<>'\"()]+", re.IGNORECASE)
SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?।])\s+|\n+")
WORD_RE = re.compile(r"[A-Za-z0-9'\u0900-\u097F]+")

NEGATION_WORDS = {"not", "no", "never", "neither", "nor", "hardly", "without", "dont", "don't", "isn't", "isnt", "wasn't", "wasnt"}

POSITIVE_WORDS = {
    "good", "great", "excellent", "amazing", "love", "like", "awesome", "fantastic",
    "wonderful", "perfect", "best", "thank", "thanks", "helpful", "informative",
    "appreciate", "verified", "accurate", "clear", "brilliant", "well", "honest",
    "true", "confirmed", "authentic", "superb", "nice", "support", "trust",
}

NEGATIVE_WORDS = {
    "bad", "terrible", "hate", "awful", "worst", "disgusting", "stupid", "dumb",
    "wrong", "false", "lies", "lie", "fake", "boring", "useless", "scam", "fraud",
    "propaganda", "misleading", "biased", "nonsense", "rubbish", "hoax", "danger",
    "dangerous", "corrupt", "cheat", "clickbait", "manipulated", "misinfo",
}

SENSATIONAL_PHRASES = [
    "shocking truth", "you won't believe", "they don't want you to know",
    "they dont want you to know", "100% confirmed", "100% real", "100% true",
    "exposed", "bombshell", "miracle cure", "secret trick", "share before deleted",
    "before it gets deleted", "banned video", "media won't show", "media wont show",
    "big revelation", "must watch", "must share", "breaking exclusive",
    "alert!!", "urgent!!", "sachai", "bada khulasa", "sabse bada", "turant share",
    "jaldi forward", "viral sach",
]

ATTRIBUTION_PHRASES = [
    "according to", "reported by", "told reporters", "spokesperson said",
    "official statement", "press release", "published in", "study found",
    "research shows", "ministry of", "court ruled", "data from", "survey by",
    "reuters", "associated press", "pti", "afp", "pib", "who", "rbi", "isro",
    "election commission", "supreme court", "high court", "peer-reviewed",
]

BALANCED_PHRASES = [
    "however", "meanwhile", "on the other hand", "critics argue", "supporters say",
    "in response", "denied the", "clarified that", "could not independently verify",
    "yet to respond", "disputed by", "differing views",
]

CLAIM_TRIGGER_WORDS = {
    "announced", "claimed", "claims", "confirmed", "banned", "launched", "passed",
    "approved", "cancelled", "dead", "arrested", "revealed", "discovered", "cure",
    "cures", "causes", "guaranteed", "free", "subsidy", "scheme", "election",
    "budget", "tax", "penalty", "fine", "mandatory", "deleted", "charged",
    "crore", "lakh", "billion", "million", "percent", "rupees", "rs",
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
        "side effect", "infection", "garlic", "lemon", "turmeric", "boil",
    },
    "Economy & Finance": {
        "bank", "banks", "rupee", "inflation", "gdp", "stock", "market", "crypto",
        "investment", "loan", "interest", "note", "currency", "demonetisation",
        "atm", "credit card", "salary",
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
    "panic", "chaos", "urgent", "alarming", "shameful", "disgrace",
}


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
    cleaned = []
    seen = set()
    for url in raw:
        trimmed = url.rstrip(".,;:!?)]}\"'")
        if trimmed not in seen:
            seen.add(trimmed)
            cleaned.append(trimmed)
    return cleaned


def detect_topics(text: str) -> List[str]:
    text_lower = text.lower()
    scored = []
    for topic, keywords in TOPIC_KEYWORDS.items():
        hits = count_phrase_hits(text_lower, keywords)
        if hits:
            scored.append((len(hits), topic))
    scored.sort(reverse=True)
    return [topic for _, topic in scored[:3]] or ["General News"]


def extract_claims(text: str, max_claims: int = 5) -> List[str]:
    """Extract sentences that appear to assert verifiable factual claims."""
    candidates: List[tuple[int, str]] = []
    for raw_sentence in SENTENCE_SPLIT_RE.split(text.strip()):
        sentence = " ".join(raw_sentence.split())
        if len(sentence) < 25 or len(sentence) > 280:
            continue
        lower = sentence.lower()
        score = 0
        if re.search(r"\d+([.,]\d+)?\s*(%|percent|crore|lakh|million|billion|rs|₹|\$)?", lower):
            score += 2
        if re.search(r"\b(19|20)\d{2}\b", lower):
            score += 1
        trigger_hits = count_phrase_hits(lower, CLAIM_TRIGGER_WORDS)
        score += min(3, len(trigger_hits))
        if score >= 2:
            candidates.append((score, sentence))

    candidates.sort(key=lambda item: item[0], reverse=True)
    seen = set()
    results = []
    for _, sentence in candidates:
        key = sentence.lower()[:60]
        if key not in seen:
            seen.add(key)
            results.append(sentence)
        if len(results) >= max_claims:
            break
    return results


def analyze_sentiment(text: str) -> Dict[str, object]:
    """Word-boundary sentiment scoring with simple negation window handling."""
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
    """Comprehensive deterministic linguistic & credibility signal analysis."""
    text_lower = text.lower()
    words = WORD_RE.findall(text)
    word_count = len(words)

    # Uppercase ratio (ignore short acronyms <= 3 chars)
    alpha_words = [w for w in words if w.isalpha() and len(w) > 3]
    caps_words = [w for w in alpha_words if w.isupper()]
    caps_ratio = round(len(caps_words) / len(alpha_words), 2) if alpha_words else 0.0

    excl_count = text.count("!")
    quest_count = text.count("?")

    sensational_hits = count_phrase_hits(text_lower, SENSATIONAL_PHRASES)
    attribution_hits = count_phrase_hits(text_lower, ATTRIBUTION_PHRASES)
    balanced_hits = count_phrase_hits(text_lower, BALANCED_PHRASES)
    emotional_hits = count_phrase_hits(text_lower, EMOTIONAL_WORDS)
    right_hits = count_phrase_hits(text_lower, RIGHT_FRAMING)
    left_hits = count_phrase_hits(text_lower, LEFT_FRAMING)
    has_quotes = bool(re.search(r'["“”][^"“”]{12,}["“”]', text))
    has_numbers = bool(re.search(r"\b\d+([.,]\d+)?\s*(%|crore|lakh|million|billion|rs|₹|\$)?\b", text_lower))

    # Sensationalism score (0-100)
    sensational_score = min(
        100,
        len(sensational_hits) * 24
        + len(emotional_hits) * 8
        + (20 if caps_ratio > 0.25 else 10 if caps_ratio > 0.12 else 0)
        + min(20, max(0, excl_count - 1) * 5)
        + min(10, max(0, quest_count - 2) * 3),
    )

    # Bias framing indicator (0 = neutral, 100 = strongly loaded)
    partisan_total = len(right_hits) + len(left_hits)
    bias_score = min(100, partisan_total * 28 + len(emotional_hits) * 10 + (15 if sensational_hits else 0))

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
    claims = extract_claims(text)
    sentiment = analyze_sentiment(text)
    urls = extract_urls(text)

    if evidence_score >= 55 and sensational_score < 35:
        factuality = "High"
    elif sensational_score >= 60 or (partisan_total >= 2 and not attribution_hits):
        factuality = "Low"
    else:
        factuality = "Medium"

    return {
        "word_count": word_count,
        "char_count": len(text),
        "caps_ratio": caps_ratio,
        "exclamation_count": excl_count,
        "sensational_score": sensational_score,
        "sensational_phrases": sensational_hits,
        "emotional_words": emotional_hits,
        "attribution_hits": attribution_hits,
        "balanced_hits": balanced_hits,
        "has_quotes": has_quotes,
        "has_numbers": has_numbers,
        "evidence_score": evidence_score,
        "bias_score": bias_score,
        "bias_label": bias_label,
        "factuality_rating": factuality,
        "topics": topics,
        "claims": claims,
        "sentiment": sentiment,
        "embedded_urls": urls,
        "indian_context": any(
            t in {"Indian Politics", "Government Policy & Schemes", "Indian History", "Security & Communal"}
            for t in topics
        ),
    }
