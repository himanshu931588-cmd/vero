"""Fact-checking source link builder & optional Google Fact Check Tools API client."""

from __future__ import annotations

import re
from typing import List, Optional
from urllib.parse import quote_plus

import httpx

from app.config import DOMAIN_REPUTATION, FACTCHECK_API_URL, TRUSTED_FACT_CHECKERS, settings
from app.schemas import FactCheckClaimMatch, FactCheckLink


def extract_search_query(text: str, max_words: int = 8) -> str:
    """Build a concise search query from input text for fact-checking links."""
    cleaned = re.sub(r"https?://\S+", " ", text)
    cleaned = re.sub(r"[^A-Za-z0-9\u0900-\u097F\s'-]", " ", cleaned)
    stopwords = {
        "the", "and", "for", "that", "this", "with", "from", "have", "has", "was",
        "were", "are", "is", "be", "been", "will", "would", "could", "should",
        "about", "into", "their", "there", "they", "them", "your", "you", "our",
        "please", "forward", "share", "urgent", "breaking", "news", "message",
        "whatsapp", "group", "groups", "everyone", "immediately", "just", "very",
    }
    words = [w for w in cleaned.split() if len(w) > 2 and w.lower() not in stopwords]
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


def lookup_domain_reputation(hostname: str) -> dict:
    """Look up a hostname against the curated domain credibility database."""
    host = hostname.lower().strip(".")
    if host.startswith("www."):
        host = host[4:]

    # Exact match first
    if host in DOMAIN_REPUTATION:
        rating, status, category = DOMAIN_REPUTATION[host]
        return {
            "domain": host,
            "credibility_rating": rating,
            "verification_status": status,
            "source_category": category,
            "matched_rule": host,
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
            }

    # Trusted TLDs heuristic
    if host.endswith((".gov.in", ".nic.in", ".ac.in", ".edu.in", ".gov", ".edu")):
        return {
            "domain": host,
            "credibility_rating": "High",
            "verification_status": "Official / Institutional Domain",
            "source_category": "Government / Academic",
            "matched_rule": "institutional_tld",
        }

    # Suspicious free/spammy TLDs
    if host.endswith((".xyz", ".top", ".buzz", ".click", ".gq", ".tk", ".ml", ".cf")):
        return {
            "domain": host,
            "credibility_rating": "Low",
            "verification_status": "Unverified / Caution TLD",
            "source_category": "Unrecognized Website",
            "matched_rule": "caution_tld",
        }

    return {
        "domain": host,
        "credibility_rating": "Unknown",
        "verification_status": "Unrated Source",
        "source_category": "Online Publication",
        "matched_rule": None,
    }


async def search_google_fact_check(query_text: str, *, limit: int = 5) -> List[FactCheckClaimMatch]:
    """Query Google Fact Check Tools API when GOOGLE_FACTCHECK_API_KEY is configured."""
    api_key = settings.google_factcheck_api_key
    if not api_key:
        return []

    query = extract_search_query(query_text, max_words=6)
    if not query or query == "fact check":
        return []

    try:
        async with httpx.AsyncClient(timeout=settings.request_timeout) as client:
            resp = await client.get(
                FACTCHECK_API_URL,
                params={"query": query, "key": api_key, "pageSize": limit, "languageCode": "en"},
            )
            if resp.status_code != 200:
                return []
            data = resp.json()
    except httpx.HTTPError:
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
    return matches
