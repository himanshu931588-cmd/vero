"""Pure-Python readability metrics, writing quality scoring, and extractive summarization."""

from __future__ import annotations

import math
import re
from collections import Counter
from typing import Dict, List

SENTENCE_RE = re.compile(r"(?<=[.!?।])\s+|\n+")
WORD_RE = re.compile(r"[A-Za-z]+")
VOWEL_GROUP_RE = re.compile(r"[aeiouy]+", re.IGNORECASE)
PASSIVE_AUX_RE = re.compile(r"\b(is|are|was|were|be|been|being)\s+\w+ed\b", re.IGNORECASE)

STOPWORDS = {
    "the", "and", "for", "that", "this", "with", "from", "have", "has", "had",
    "was", "were", "are", "is", "be", "been", "being", "will", "would", "could",
    "should", "may", "might", "can", "about", "into", "over", "after", "before",
    "between", "through", "during", "their", "there", "they", "them", "your",
    "you", "our", "his", "her", "its", "who", "whom", "which", "what", "when",
    "where", "why", "how", "all", "any", "both", "each", "more", "most", "other",
    "some", "such", "than", "then", "too", "very", "just", "also", "not", "only",
    "but", "out", "off", "own", "same", "now", "said", "says",
}


def count_syllables(word: str) -> int:
    """Estimate English syllable count for a single word using vowel-group heuristics."""
    cleaned = re.sub(r"[^a-z]", "", word.lower())
    if not cleaned:
        return 0
    if len(cleaned) <= 3:
        return 1

    # Strip silent trailing 'e' when not ending in 'le'
    if cleaned.endswith("e") and not cleaned.endswith("le"):
        cleaned = cleaned[:-1]

    groups = VOWEL_GROUP_RE.findall(cleaned)
    return max(1, len(groups))


def split_sentences(text: str) -> List[str]:
    """Split text into non-empty normalized sentences."""
    results: List[str] = []
    for raw in SENTENCE_RE.split(text.strip()):
        cleaned = " ".join(raw.split())
        if len(cleaned) >= 10:
            results.append(cleaned)
    return results


def analyze_readability(text: str) -> Dict[str, object]:
    """Compute Flesch Reading Ease, FK Grade Level, Gunning Fog, and passive-voice ratio."""
    sentences = split_sentences(text)
    words = WORD_RE.findall(text)
    word_count = len(words)
    sentence_count = max(1, len(sentences)) if word_count else 0

    if word_count == 0:
        return {
            "word_count": 0,
            "sentence_count": 0,
            "syllable_count": 0,
            "complex_word_count": 0,
            "avg_sentence_length": 0.0,
            "avg_syllables_per_word": 0.0,
            "flesch_reading_ease": 0.0,
            "flesch_kincaid_grade": 0.0,
            "gunning_fog_index": 0.0,
            "reading_level": "N/A",
            "passive_voice_ratio": 0.0,
            "estimated_read_seconds": 0,
        }

    syllables = [count_syllables(w) for w in words]
    total_syllables = sum(syllables)
    complex_words = sum(1 for w, s in zip(words, syllables) if s >= 3 and len(w) >= 6)

    avg_sent_len = word_count / sentence_count
    avg_syl_per_word = total_syllables / word_count

    flesch_ease = 206.835 - (1.015 * avg_sent_len) - (84.6 * avg_syl_per_word)
    flesch_ease = round(max(0.0, min(100.0, flesch_ease)), 1)

    fk_grade = (0.39 * avg_sent_len) + (11.8 * avg_syl_per_word) - 15.59
    fk_grade = round(max(0.0, fk_grade), 1)

    fog = 0.4 * (avg_sent_len + 100.0 * (complex_words / word_count))
    fog = round(max(0.0, fog), 1)

    if flesch_ease >= 80:
        level = "Very Easy (Conversational / Viral)"
    elif flesch_ease >= 60:
        level = "Standard (General News)"
    elif flesch_ease >= 40:
        level = "Moderately Difficult (Analytical)"
    else:
        level = "Complex (Academic / Legal)"

    passive_hits = len(PASSIVE_AUX_RE.findall(text))
    passive_ratio = round(min(1.0, passive_hits / sentence_count), 2)

    return {
        "word_count": word_count,
        "sentence_count": sentence_count,
        "syllable_count": total_syllables,
        "complex_word_count": complex_words,
        "avg_sentence_length": round(avg_sent_len, 1),
        "avg_syllables_per_word": round(avg_syl_per_word, 2),
        "flesch_reading_ease": flesch_ease,
        "flesch_kincaid_grade": fk_grade,
        "gunning_fog_index": fog,
        "reading_level": level,
        "passive_voice_ratio": passive_ratio,
        "estimated_read_seconds": max(1, math.ceil((word_count / 200) * 60)),
    }


def extractive_summary(text: str, *, max_sentences: int = 2) -> List[str]:
    """Return the most informative sentences using word-frequency weighting."""
    sentences = split_sentences(text)
    if len(sentences) <= max_sentences:
        return sentences

    freq: Counter[str] = Counter()
    for sent in sentences:
        for w in WORD_RE.findall(sent.lower()):
            if len(w) >= 3 and w not in STOPWORDS:
                freq[w] += 1

    if not freq:
        return sentences[:max_sentences]

    max_f = max(freq.values())
    norm_freq = {w: c / max_f for w, c in freq.items()}

    scored = []
    for idx, sent in enumerate(sentences):
        tokens = [w for w in WORD_RE.findall(sent.lower()) if len(w) >= 3 and w not in STOPWORDS]
        if not tokens:
            continue
        score = sum(norm_freq.get(t, 0.0) for t in tokens) / math.sqrt(len(tokens))
        # Slight boost for lead sentence typical in journalistic inverted-pyramid writing
        if idx == 0:
            score *= 1.1
        scored.append((score, idx, sent))

    scored.sort(key=lambda item: item[0], reverse=True)
    top = sorted(scored[:max_sentences], key=lambda item: item[1])
    return [item[2] for item in top]
