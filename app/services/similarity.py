"""Pure-Python text similarity: TF-IDF cosine, Jaccard n-gram shingles, and 64-bit SimHash."""

from __future__ import annotations

import hashlib
import math
import re
from collections import Counter
from typing import Dict, List, Set

TOKEN_RE = re.compile(r"[A-Za-z0-9\u0900-\u097F]+")
STOPWORDS = {
    "the", "and", "for", "that", "this", "with", "from", "have", "has", "was",
    "were", "are", "is", "be", "been", "will", "would", "could", "should",
    "about", "into", "their", "there", "they", "them", "your", "you", "our",
    "its", "his", "her", "not", "but", "all", "can", "who", "what", "when",
    "where", "why", "how", "more", "than", "then", "also", "very", "just",
}


def tokenize(text: str, *, remove_stopwords: bool = True) -> List[str]:
    tokens = [t.lower() for t in TOKEN_RE.findall(text)]
    if remove_stopwords:
        filtered = [t for t in tokens if len(t) > 1 and t not in STOPWORDS]
        return filtered or tokens
    return tokens


def word_shingles(text: str, k: int = 3) -> Set[str]:
    tokens = tokenize(text, remove_stopwords=False)
    if len(tokens) < k:
        return {" ".join(tokens)} if tokens else set()
    return {" ".join(tokens[i : i + k]) for i in range(len(tokens) - k + 1)}


def jaccard_similarity(text_a: str, text_b: str, *, k: int = 3) -> float:
    """Compute Jaccard similarity over word k-shingles in [0.0, 1.0]."""
    sa = word_shingles(text_a, k=k)
    sb = word_shingles(text_b, k=k)
    if not sa or not sb:
        return 0.0
    return round(len(sa & sb) / len(sa | sb), 4)


def cosine_tfidf_similarity(text_a: str, text_b: str) -> float:
    """Compute pairwise TF-IDF cosine similarity in [0.0, 1.0] using pure Python."""
    ta = tokenize(text_a)
    tb = tokenize(text_b)
    if not ta or not tb:
        return 0.0

    ca = Counter(ta)
    cb = Counter(tb)
    vocab = set(ca) | set(cb)

    def _idf(term: str) -> float:
        df = (1 if term in ca else 0) + (1 if term in cb else 0)
        return math.log((1 + 2) / (1 + df)) + 1.0

    va = {term: (ca[term] / len(ta)) * _idf(term) for term in vocab if term in ca}
    vb = {term: (cb[term] / len(tb)) * _idf(term) for term in vocab if term in cb}

    dot = sum(va[t] * vb[t] for t in set(va) & set(vb))
    norm_a = math.sqrt(sum(v * v for v in va.values()))
    norm_b = math.sqrt(sum(v * v for v in vb.values()))
    if norm_a == 0.0 or norm_b == 0.0:
        return 0.0
    return round(max(0.0, min(1.0, dot / (norm_a * norm_b))), 4)


def simhash64(text: str) -> str:
    """Compute a 64-bit locality-sensitive SimHash fingerprint as 16 hex chars."""
    tokens = tokenize(text)
    if not tokens:
        return "0" * 16

    weights = Counter(tokens)
    acc = [0] * 64
    for token, weight in weights.items():
        digest = hashlib.blake2b(token.encode("utf-8"), digest_size=8).digest()
        val = int.from_bytes(digest, byteorder="big", signed=False)
        for bit in range(64):
            if (val >> bit) & 1:
                acc[bit] += weight
            else:
                acc[bit] -= weight

    fingerprint = 0
    for bit in range(64):
        if acc[bit] > 0:
            fingerprint |= 1 << bit
    return f"{fingerprint:016x}"


def simhash_distance(hex_a: str, hex_b: str) -> int:
    """Bit-level Hamming distance between two 64-bit SimHash hex strings."""
    if not hex_a or not hex_b or len(hex_a) != len(hex_b):
        return 64
    try:
        return (int(hex_a, 16) ^ int(hex_b, 16)).bit_count()
    except ValueError:
        return 64


def compare_texts(text_a: str, text_b: str) -> Dict[str, object]:
    """Compare two texts to detect recycled, slightly edited, or viral-variant forwards."""
    cosine = cosine_tfidf_similarity(text_a, text_b)
    jaccard = jaccard_similarity(text_a, text_b, k=3)
    sh_a = simhash64(text_a)
    sh_b = simhash64(text_b)
    distance = simhash_distance(sh_a, sh_b)
    simhash_score = round(1.0 - (distance / 64.0), 4)

    combined = round((0.5 * cosine) + (0.3 * jaccard) + (0.2 * simhash_score), 4)

    if combined >= 0.80 or (distance <= 8 and cosine >= 0.7):
        verdict = "Near-Identical / Recycled"
    elif combined >= 0.50:
        verdict = "Highly Similar / Mutated Variant"
    elif combined >= 0.25:
        verdict = "Partially Overlapping"
    else:
        verdict = "Distinct Content"

    return {
        "combined_score": combined,
        "verdict": verdict,
        "cosine_tfidf": cosine,
        "jaccard_3gram": jaccard,
        "simhash_a": sh_a,
        "simhash_b": sh_b,
        "simhash_hamming_distance": distance,
        "simhash_similarity": simhash_score,
    }
