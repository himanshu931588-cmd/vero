"""WhatsApp forward, scam/phishing, & social media misinformation detection."""

from __future__ import annotations

import asyncio
import re
from typing import Any, Dict, List
from urllib.parse import urlparse

from app.schemas import ScoreFactor
from app.services.factcheck import (
    build_fact_check_links,
    evaluate_fact_check_matches,
    lookup_domain_reputation,
    search_google_fact_check,
)
from app.services.scoring import build_credibility
from app.services.text_nlp import _compile_phrase_map, _match_compiled, analyze_text_signals

URGENCY_PATTERNS = [
    "urgent", "breaking", "immediately", "quickly", "emergency", "alert",
    "right now", "tonight", "midnight", "last chance", "limited time",
    "hurry", "before it is deleted", "before deleted", "act fast", "turant", "jaldi",
    "within 24 hours", "expires today",
]

SHARE_PATTERNS = [
    "forward", "forwarded", "share", "send to", "spread", "tell everyone",
    "all groups", "maximum groups", "10 groups", "5 groups", "save everyone",
    "inform all", "copy paste", "share karo", "forward karo", "sabko bhejo",
    "forwarded as received",
]

HOAX_PATTERNS = [
    "whatsapp will be paid", "account will be deleted", "blue tick will cost",
    "free recharge", "free laptop", "free smartphone", "free money", "lottery",
    "pm yojana free", "claim your prize", "click this link", "register now",
    "nasa confirmed", "unesco declared", "world's best anthem", "unesco best",
    "no 1 prime minister", "secret cure", "boiled garlic", "warm water cures",
    "doctors are shocked", "they dont want you to know", "they don't want you to know",
    "conspiracy", "hoax", "chip in 2000", "gps chip", "5g causes",
]

FINANCIAL_SCAM_PATTERNS = [
    "share otp", "enter otp", "upi pin", "kyc update", "kyc expired", "kyc suspended",
    "bank account blocked", "electricity bill", "power will be cut", "customs duty",
    "parcel held", "work from home", "daily income", "guaranteed return",
    "double your money", "install anydesk", "teamviewer", "refund link",
    "sim will be blocked", "pan card blocked",
]

SHORTENER_DOMAINS = {
    "bit.ly", "tinyurl.com", "t.co", "goo.gl", "ow.ly", "shorturl.at",
    "is.gd", "rb.gy", "cutt.ly", "tiny.cc", "t.ly", "rebrand.ly",
}

SUSPICIOUS_URL_TOKENS = {
    "free-", "bonus", "claim", "reward", "gift", "recharge", "subsidy", "yojana-",
    "lottery", "win-", "verify-account", "kyc-", "upi-", "refund-", "login-",
}


ALERT_EMOJI_RE = re.compile(r"[🚨⚠️❗‼️🔴📢👉👇🔥💯]+")
CHAIN_QUOTA_RE = re.compile(r"(share|forward|send).{0,25}(\d+|all|every|maximum)\s*(group|friend|people|contact)")

_URGENCY_COMPILED = _compile_phrase_map(URGENCY_PATTERNS)
_SHARE_COMPILED = _compile_phrase_map(SHARE_PATTERNS)
_HOAX_COMPILED = _compile_phrase_map(HOAX_PATTERNS)
_SCAM_COMPILED = _compile_phrase_map(FINANCIAL_SCAM_PATTERNS)


async def analyze_social(content_type: str, content: str) -> Dict[str, Any]:
    """Analyze a WhatsApp forward or social media post for misinformation and scam patterns."""
    text = content.strip()
    if len(text) < 5:
        raise ValueError("Please provide more text to analyze.")

    # Kick off external fact-check lookup concurrently with local NLP/pattern analysis
    fc_task = asyncio.create_task(search_google_fact_check(text))

    text_lower = text.lower()
    nlp = analyze_text_signals(text)

    urgency_hits = _match_compiled(text_lower, _URGENCY_COMPILED)
    share_hits = _match_compiled(text_lower, _SHARE_COMPILED)
    hoax_hits = _match_compiled(text_lower, _HOAX_COMPILED)
    scam_hits = _match_compiled(text_lower, _SCAM_COMPILED)

    # Check emojis commonly used in viral forwards
    alert_emojis = len(ALERT_EMOJI_RE.findall(text))

    # URL analysis (never auto-fetches untrusted spam links to prevent tracking/SSRF)
    suspicious_links: List[Dict[str, str]] = []
    shortened_links: List[str] = []
    trusted_links: List[str] = []
    lookalike_links: List[Dict[str, str]] = []

    for url in nlp["embedded_urls"]:
        host = (urlparse(url).hostname or "").lower().removeprefix("www.")
        if not host:
            continue
        if host in SHORTENER_DOMAINS:
            shortened_links.append(url)
        rep = lookup_domain_reputation(host)
        if rep.get("impersonated_domain"):
            lookalike_links.append(
                {
                    "url": url,
                    "impersonated": str(rep["impersonated_domain"]),
                    "warning": str(rep.get("lookalike_warning") or "Possible impersonation link"),
                }
            )
            suspicious_links.append({"url": url, "reason": str(rep.get("lookalike_warning") or "Impersonation domain")})
        elif rep["credibility_rating"] == "High":
            trusted_links.append(host)
        elif rep["credibility_rating"] == "Low" or any(tok in url.lower() for tok in SUSPICIOUS_URL_TOKENS):
            suspicious_links.append(
                {
                    "url": url,
                    "reason": rep["verification_status"]
                    if rep["credibility_rating"] == "Low"
                    else "Suspicious promo/phishing keyword in link",
                }
            )

    # Chain-message detection
    characteristics: List[str] = []
    chain_confidence = 0

    if urgency_hits and share_hits:
        chain_confidence += 35
        characteristics.append("Combines urgency cues with requests to forward/share")
    elif share_hits:
        chain_confidence += 20
        characteristics.append("Explicitly asks readers to forward or share")

    if hoax_hits:
        chain_confidence += min(45, len(hoax_hits) * 20)
        characteristics.append("Matches known viral hoax, scam, or myth phrases")

    if scam_hits:
        chain_confidence += min(45, len(scam_hits) * 22)
        characteristics.append("Matches financial, OTP, KYC, or utility-disconnection scam patterns")

    if CHAIN_QUOTA_RE.search(text_lower):
        chain_confidence += 25
        characteristics.append("Uses classic chain-quota forwarding instruction")

    if alert_emojis >= 2:
        chain_confidence += 10
        characteristics.append("Heavy use of alarm/attention emojis")

    if nlp["caps_ratio"] > 0.25 or nlp["exclamation_count"] >= 3:
        chain_confidence += 12
        characteristics.append("Excessive ALL-CAPS or exclamation marks")

    if lookalike_links:
        chain_confidence += 30
        characteristics.append("Contains a lookalike/impersonation phishing link")
    elif suspicious_links:
        chain_confidence += 20
        characteristics.append("Contains questionable or phishing-style links")

    if shortened_links:
        chain_confidence += 10
        characteristics.append("Uses URL shortener that hides the true destination domain")

    chain_confidence = min(100, chain_confidence)
    is_chain = chain_confidence >= 35
    if chain_confidence >= 60:
        risk_level = "High"
    elif chain_confidence >= 30:
        risk_level = "Medium"
    else:
        risk_level = "Low"

    if scam_hits or lookalike_links:
        pattern_type = "Financial / Phishing Scam Pattern"
    elif is_chain:
        pattern_type = "Chain Message / Hoax Pattern" if content_type == "whatsapp" else "Viral Misinfo Pattern"
    elif len(share_hits) >= 1 or len(urgency_hits) >= 2:
        pattern_type = "High-Urgency Viral Content"
    else:
        pattern_type = "Standard Post"

    factors: List[ScoreFactor] = []

    if chain_confidence >= 60:
        factors.append(
            ScoreFactor(
                name="Chain Message Risk",
                impact=-32,
                status="negative",
                description="Strong chain-forward or viral hoax pattern detected.",
            )
        )
    elif chain_confidence >= 30:
        factors.append(
            ScoreFactor(
                name="Chain Message Risk",
                impact=-16,
                status="warning",
                description="Moderate forwarding/urgency cues typical of unverified forwards.",
            )
        )

    if hoax_hits:
        factors.append(
            ScoreFactor(
                name="Known Hoax / Scam Cues",
                impact=-min(25, len(hoax_hits) * 12),
                status="negative",
                description=f"Matched suspicious phrases: {', '.join(hoax_hits[:3])}.",
            )
        )

    if scam_hits:
        factors.append(
            ScoreFactor(
                name="Financial / KYC Scam Risk",
                impact=-min(32, len(scam_hits) * 16),
                status="negative",
                description=f"High-risk phishing/scam cues detected: {', '.join(scam_hits[:3])}.",
            )
        )

    if lookalike_links:
        factors.append(
            ScoreFactor(
                name="Lookalike Phishing Link",
                impact=-28,
                status="negative",
                description=f"Link appears to impersonate '{lookalike_links[0]['impersonated']}'. Do NOT click.",
            )
        )
    elif suspicious_links:
        factors.append(
            ScoreFactor(
                name="Suspicious Links",
                impact=-20,
                status="negative",
                description=f"Found {len(suspicious_links)} untrusted or scam-like link(s). Do not click.",
            )
        )
    elif shortened_links:
        factors.append(
            ScoreFactor(
                name="Hidden Destination Links",
                impact=-8,
                status="warning",
                description="Shortened URL hides the real website — expand before visiting.",
            )
        )
    elif trusted_links:
        factors.append(
            ScoreFactor(
                name="Trusted Source Links",
                impact=18,
                status="positive",
                description=f"Links to recognized credible domain(s): {', '.join(sorted(set(trusted_links)))}.",
            )
        )

    if nlp["attribution_hits"] and not hoax_hits and not scam_hits:
        factors.append(
            ScoreFactor(
                name="Attribution Present",
                impact=10,
                status="positive",
                description="References named agencies, reports, or official statements.",
            )
        )
    elif not nlp["embedded_urls"] and not nlp["attribution_hits"]:
        factors.append(
            ScoreFactor(
                name="No Verifiable Source",
                impact=-10,
                status="warning",
                description="No source link or named official citation provided.",
            )
        )

    if nlp["sensational_score"] >= 50:
        factors.append(
            ScoreFactor(
                name="Emotional Manipulation",
                impact=-10,
                status="warning",
                description="Language appears designed to trigger fear, outrage, or quick sharing.",
            )
        )

    fc_links = build_fact_check_links(text, prioritize_indian=True)
    fc_matches = await fc_task
    fc_factor = evaluate_fact_check_matches(fc_matches)
    if fc_factor:
        factors.append(fc_factor)

    credibility = build_credibility(62, factors)

    if scam_hits or lookalike_links:
        recommendations = [
            "STOP: Do NOT click links, share OTP/UPI PIN, or install remote-access apps.",
            "Report suspected financial cyber fraud immediately via the official portal (cybercrime.gov.in / 1930 in India).",
        ]
    elif credibility.score >= 75:
        recommendations = ["No strong hoax indicators found, though double-check key facts before forwarding widely."]
    elif credibility.score >= 50:
        recommendations = [
            "Pause before forwarding — search key lines on BOOM Fact Check, Alt News, or PIB Fact Check.",
            "Ask the sender where they originally received this message.",
        ]
    else:
        recommendations = [
            "Do NOT forward this message — it shows strong misinformation or scam characteristics.",
            "Never click suspicious links or share personal/banking details requested in forwards.",
        ]

    educational_tips = [
        "Messages asking you to 'share with 10 groups' or threatening account deletion are almost always hoaxes.",
        "Genuine government schemes always use official .gov.in or .nic.in domains — never WhatsApp links.",
    ]

    preview = (text[:280] + "...") if len(text) > 280 else text
    label_type = "WhatsApp Forward" if content_type == "whatsapp" else "Social Media Post"

    return {
        "analysis_type": "social",
        "title": f"{label_type}: {preview[:70]}" + ("..." if len(preview) > 70 else ""),
        "input_preview": preview,
        "credibility": credibility.model_dump(),
        "details": {
            "content_type": label_type,
            "pattern_analysis": {
                "pattern_type": pattern_type,
                "urgency_indicators": len(urgency_hits),
                "urgency_matches": urgency_hits,
                "share_requests": len(share_hits),
                "share_matches": share_hits,
                "hoax_keywords": len(hoax_hits),
                "hoax_matches": hoax_hits,
                "scam_keywords": len(scam_hits),
                "scam_matches": scam_hits,
                "alert_emojis": alert_emojis,
            },
            "chain_analysis": {
                "is_chain_message": is_chain,
                "confidence": chain_confidence,
                "risk_level": risk_level,
                "characteristics": characteristics,
            },
            "link_safety": {
                "total_urls": len(nlp["embedded_urls"]),
                "trusted_domains": sorted(set(trusted_links)),
                "shortened_urls": shortened_links,
                "lookalike_links": lookalike_links,
                "suspicious_links": suspicious_links,
            },
            "manipulation_tactics": nlp["manipulation_tactics"],
            "topics": nlp["topics"],
            "claims": nlp["claims"],
            "claims_detailed": nlp["claims_detailed"],
            "sentiment": nlp["sentiment"],
        },
        "recommendations": recommendations,
        "educational_tips": educational_tips,
        "fact_check_links": [link.model_dump() for link in fc_links],
        "fact_check_matches": [m.model_dump() for m in fc_matches],
        "data_mode": "live_backend",
    }
