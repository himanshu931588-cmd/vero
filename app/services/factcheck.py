"""Fact-checking source link builder, domain lookalike detector, & Google Fact Check API client."""

from __future__ import annotations

import logging
import re
import threading
import time
from functools import lru_cache
from typing import Dict, List, Optional, Tuple
from urllib.parse import quote_plus

import httpx

from app.config import (
    DOMAIN_REPUTATION,
    FACTCHECK_API_URL,
    PROTECTED_IMPERSONATION_DOMAINS,
    TRUSTED_FACT_CHECKERS,
    settings,
)
from app.schemas import FactCheckClaimMatch, FactCheckLink, ScoreFactor
from app.services.domain_intel import inspect_domain_structure
from app.services.http_client import get_http_client

logger = logging.getLogger("vero.factcheck")

_FC_CACHE_LOCK = threading.Lock()
_FC_CACHE: Dict[str, Tuple[float, List[FactCheckClaimMatch]]] = {}
_FC_CACHE_TTL = 900.0  # 15 minutes

_CAUTION_TLDS = (".xyz", ".top", ".buzz", ".click", ".gq", ".tk", ".ml", ".cf", ".zip", ".mov", ".loan")
_TRUSTED_TLDS = (".gov.in", ".nic.in", ".ac.in", ".edu.in", ".gov", ".edu")
_SECOND_LEVEL_IN_TLDS = (".gov.in", ".org.in", ".co.in", ".ac.in")
_PROTECTED_META = tuple(
    (d, d.split(".")[0], d.endswith(_SECOND_LEVEL_IN_TLDS))
    for d in PROTECTED_IMPERSONATION_DOMAINS
)
_IMPERSONATION_TERMS = ("gov", "official", "verify", "claim", "alert", "portal", "bonus", "kyc")
_QUERY_URL_RE = re.compile(r"https?://\S+")
_QUERY_CLEAN_RE = re.compile(r"[^A-Za-z0-9\u0900-\u097F\s'-]")
_QUERY_STOPWORDS = frozenset({
    "the", "and", "for", "that", "this", "with", "from", "have", "has", "was",
    "were", "are", "is", "be", "been", "will", "would", "could", "should",
    "about", "into", "their", "there", "they", "them", "your", "you", "our",
    "please", "forward", "share", "urgent", "breaking", "news", "message",
    "whatsapp", "group", "groups", "everyone", "immediately", "just", "very",
})


def _levenshtein(a: str, b: str) -> int:
    if a == b:
        return 0
    if not a:
        return len(b)
    if not b:
        return len(a)
    if abs(len(a) - len(b)) > 3:
        return 4
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, start=1):
        curr = [i]
        for j, cb in enumerate(b, start=1):
            cost = 0 if ca == cb else 1
            curr.append(min(curr[j - 1] + 1, prev[j] + 1, prev[j - 1] + cost))
        prev = curr
    return prev[-1]


def _detect_lookalike(host: str) -> Tuple[Optional[str], Optional[str], List[str]]:
    """Detect typosquatting, brand-in-subdomain spoofing, and suspicious hyphenation."""
    risk_signals: List[str] = []
    if host.startswith("xn--") or ".xn--" in host:
        risk_signals.append("Uses IDN punycode encoding (possible homograph lookalike attack)")

    if host.count("-") >= 3:
        risk_signals.append("Excessive hyphens in domain name")

    h_parts = host.split(".")
    h_label_std = h_parts[-2] if len(h_parts) >= 2 else h_parts[0]
    h_label_in = h_parts[-3] if len(h_parts) >= 3 else h_label_std

    # Subdomain spoofing: e.g. pib.gov.in.free-claim.xyz
    for protected, p_label, is_in_second_level in _PROTECTED_META:
        if host == protected or host.endswith("." + protected):
            continue
        if protected in host:
            return (
                protected,
                f"Suspicious subdomain/path embedding '{protected}' inside an unrelated domain.",
                [*risk_signals, f"Embeds trusted domain name '{protected}'"],
            )

        h_label = h_label_in if is_in_second_level else h_label_std

        # Skip very short labels to avoid false positives
        if len(p_label) >= 5 and len(h_label) >= 4:
            dist = _levenshtein(h_label, p_label)
            if 1 <= dist <= 2:
                return (
                    protected,
                    f"Domain closely resembles '{protected}' (possible typosquatting/impersonation).",
                    [*risk_signals, f"Edit distance {dist} from '{protected}'"],
                )
        # Catch hyphenated impersonation like pib-gov-in.com or rbi-official.xyz
        if len(p_label) >= 3 and f"{p_label}-" in host and any(
            tok in host for tok in _IMPERSONATION_TERMS
        ):
            return (
                protected,
                f"Domain pairs '{p_label}' with official/promo terms — verify it is genuinely '{protected}'.",
                [*risk_signals, f"Impersonation pattern targeting '{protected}'"],
            )

    return None, None, risk_signals


def extract_search_query(text: str, max_words: int = 8) -> str:
    """Build a concise search query from input text for fact-checking links."""
    cleaned = _QUERY_URL_RE.sub(" ", text)
    cleaned = _QUERY_CLEAN_RE.sub(" ", cleaned)
    words = [w for w in cleaned.split() if len(w) > 2 and w.lower() not in _QUERY_STOPWORDS]
    if not words:
        words = [w for w in cleaned.split() if len(w) > 1]
    return " ".join(words[:max_words]) or "fact check"


def build_fact_check_links(
    query_text: str, *, prioritize_indian: bool = False, limit: int = 6
) -> List[FactCheckLink]:
    """Return curated fact-checking source links with pre-filled search queries."""
    query = extract_search_query(query_text)
    encoded = quote_plus(query)

    sources = list(TRUSTED_FACT_CHECKERS)
    if prioritize_indian:
        sources.sort(key=lambda s: 0 if s["category"] in {"indian", "official"} else 1)

    return [
        FactCheckLink(
            name=s["name"],
            url=s["url"],
            search_url=s["search_url"].format(query=encoded),
            type=s["type"],
            credibility=s["credibility"],
        )
        for s in sources[:limit]
    ]


@lru_cache(maxsize=2048)
def _lookup_domain_reputation_cached(host: str) -> dict:
    is_punycode = host.startswith("xn--") or ".xn--" in host

    # Fast exact match first (skip structural entropy work for known verified domains)
    if host in DOMAIN_REPUTATION:
        rating, status, category = DOMAIN_REPUTATION[host]
        return {
            "domain": host,
            "credibility_rating": rating,
            "verification_status": status,
            "source_category": category,
            "matched_rule": host,
            "is_punycode": is_punycode,
            "lookalike_warning": None,
            "impersonated_domain": None,
            "risk_signals": [],
        }

    # Parent domain match (e.g., subdomain.thehindu.com -> thehindu.com)
    parts = host.split(".")
    for i in range(1, len(parts) - 1):
        candidate = ".".join(parts[i:])
        if candidate in DOMAIN_REPUTATION:
            rating, status, category = DOMAIN_REPUTATION[candidate]
            return {
                "domain": host,
                "credibility_rating": rating,
                "verification_status": status,
                "source_category": category,
                "matched_rule": candidate,
                "is_punycode": is_punycode,
                "lookalike_warning": None,
                "impersonated_domain": None,
                "risk_signals": [],
            }

    structural = inspect_domain_structure(host)
    extra_signals = list(structural.get("signals") or [])

    # Lookalike / typosquatting / homograph detection
    impersonated, lookalike_warning, risk_signals = _detect_lookalike(host)
    if impersonated:
        return {
            "domain": host,
            "credibility_rating": "Low",
            "verification_status": "Possible Impersonation / Lookalike",
            "source_category": "Suspicious Lookalike Domain",
            "matched_rule": "lookalike_detector",
            "is_punycode": is_punycode,
            "lookalike_warning": lookalike_warning,
            "impersonated_domain": impersonated,
            "risk_signals": sorted(set([*risk_signals, *extra_signals])),
            "domain_entropy": structural.get("entropy"),
            "structural_risk": structural.get("structural_risk"),
        }

    # Trusted TLDs heuristic
    if host.endswith(_TRUSTED_TLDS):
        return {
            "domain": host,
            "credibility_rating": "High",
            "verification_status": "Official / Institutional Domain",
            "source_category": "Government / Academic",
            "matched_rule": "institutional_tld",
            "is_punycode": is_punycode,
            "lookalike_warning": None,
            "impersonated_domain": None,
            "risk_signals": risk_signals,
        }

    # Suspicious free/spammy TLDs
    if host.endswith(_CAUTION_TLDS) or is_punycode:
        if host.endswith(_CAUTION_TLDS):
            risk_signals.append("Uses a high-risk/commonly abused top-level domain")
        return {
            "domain": host,
            "credibility_rating": "Low",
            "verification_status": "Unverified / Caution TLD" if not is_punycode else "Punycode / Homograph Caution",
            "source_category": "Unrecognized Website",
            "matched_rule": "caution_tld" if host.endswith(_CAUTION_TLDS) else "punycode_check",
            "is_punycode": is_punycode,
            "lookalike_warning": None,
            "impersonated_domain": None,
            "risk_signals": risk_signals,
        }

    return {
        "domain": host,
        "credibility_rating": "Unknown",
        "verification_status": "Unrated Source",
        "source_category": "Online Publication",
        "matched_rule": None,
        "is_punycode": is_punycode,
        "lookalike_warning": None,
        "impersonated_domain": None,
        "risk_signals": sorted(set([*risk_signals, *extra_signals])),
        "domain_entropy": structural.get("entropy"),
        "structural_risk": structural.get("structural_risk"),
    }


def lookup_domain_reputation(hostname: str) -> dict:
    """Look up a hostname against curated credibility DB plus lookalike/punycode checks (LRU-cached)."""
    host = hostname.lower().strip().rstrip(".")
    if host.startswith("www."):
        host = host[4:]
    cached = _lookup_domain_reputation_cached(host)
    result = dict(cached)
    result["risk_signals"] = list(cached["risk_signals"])
    return result


def evaluate_fact_check_matches(matches: List[FactCheckClaimMatch]) -> Optional[ScoreFactor]:
    """Convert live external fact-check ratings into a transparent credibility score factor."""
    if not matches:
        return None

    false_tokens = ("false", "fake", "pants on fire", "fabricated", "hoax", "altered", "scam", "debunked", "incorrect")
    mixed_tokens = ("misleading", "partly", "half", "missing context", "unproven", "mostly false", "satire")
    true_tokens = ("true", "accurate", "correct", "mostly true")

    neg_count = 0
    mix_count = 0
    pos_count = 0
    for m in matches:
        rating = (m.rating or "").lower().strip()
        if not rating:
            continue
        if any(t in rating for t in false_tokens):
            neg_count += 1
        elif any(t in rating for t in mixed_tokens):
            mix_count += 1
        elif any(t in rating for t in true_tokens):
            pos_count += 1

    if neg_count > 0 and neg_count >= pos_count:
        return ScoreFactor(
            name="External Fact-Check Match",
            impact=-min(30, 18 + (neg_count - 1) * 6),
            status="negative",
            description=f"{neg_count} related claim review(s) rated false, fake, or fabricated by fact-checkers.",
        )
    if mix_count > 0 and pos_count == 0:
        return ScoreFactor(
            name="External Fact-Check Match",
            impact=-12,
            status="warning",
            description=f"{mix_count} related claim review(s) flagged as misleading or needing context.",
        )
    if pos_count > 0 and neg_count == 0:
        return ScoreFactor(
            name="External Fact-Check Match",
            impact=min(22, 14 + (pos_count - 1) * 4),
            status="positive",
            description=f"{pos_count} related claim review(s) rated true or accurate by fact-checkers.",
        )
    return None


async def search_google_fact_check(query_text: str, *, limit: int = 5) -> List[FactCheckClaimMatch]:
    """Query Google Fact Check Tools API with TTL caching when configured."""
    api_key = settings.google_factcheck_api_key
    if not api_key:
        return []

    query = extract_search_query(query_text, max_words=6)
    if not query or query == "fact check":
        return []

    cache_key = f"{query.lower()}:{limit}"
    now = time.monotonic()
    with _FC_CACHE_LOCK:
        cached = _FC_CACHE.get(cache_key)
        if cached and cached[0] > now:
            return cached[1]

    try:
        client = get_http_client()
        resp = await client.get(
            FACTCHECK_API_URL,
            params={"query": query, "key": api_key, "pageSize": limit, "languageCode": "en"},
            timeout=settings.request_timeout,
        )
        if resp.status_code != 200:
            logger.warning("Google Fact Check API returned HTTP %s", resp.status_code)
            return []
        data = resp.json()
    except httpx.HTTPError as exc:
        logger.warning("Google Fact Check API request failed: %s", exc)
        return []

    matches: List[FactCheckClaimMatch] = []
    for claim in data.get("claims", [])[:limit]:
        review = (claim.get("claimReview") or [{}])[0]
        publisher = review.get("publisher") or {}
        matches.append(
            FactCheckClaimMatch(
                text=claim.get("text", ""),
                claimant=claim.get("claimant"),
                publisher=publisher.get("name") or publisher.get("site"),
                rating=review.get("textualRating"),
                url=review.get("url"),
                review_date=review.get("reviewDate"),
            )
        )

    with _FC_CACHE_LOCK:
        if len(_FC_CACHE) > 256:
            _FC_CACHE.clear()
        _FC_CACHE[cache_key] = (now + _FC_CACHE_TTL, matches)
    return matches
