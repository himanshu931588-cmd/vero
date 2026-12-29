"""Pure-Python domain intelligence: entropy/DGA scoring, subdomain depth, and risk signals."""

from __future__ import annotations

import math
import re
from collections import Counter
from typing import Dict, List
from urllib.parse import urlparse

DIGIT_RUN_RE = re.compile(r"\d{4,}")
SUSPICIOUS_HOST_KEYWORDS = (
    "free", "bonus", "claim", "reward", "gift", "kyc", "otp", "verify",
    "login", "refund", "subsidy", "yojana", "recharge", "lottery", "secure",
    "account", "alert", "urgent", "official-",
)


def shannon_entropy(text: str) -> float:
    """Calculate Shannon entropy (bits/char) to detect random/DGA-generated hostnames."""
    if not text:
        return 0.0
    counts = Counter(text)
    total = len(text)
    entropy = 0.0
    for count in counts.values():
        p = count / total
        entropy -= p * math.log2(p)
    return round(entropy, 3)


def extract_clean_hostname(url_or_host: str) -> str:
    raw = url_or_host.strip()
    if not raw:
        return ""
    candidate = raw if raw.startswith(("http://", "https://")) else f"https://{raw}"
    host = (urlparse(candidate).hostname or "").lower().rstrip(".")
    return host.removeprefix("www.")


def inspect_domain_structure(url_or_host: str) -> Dict[str, object]:
    """Analyze hostname structure for DGA entropy, deep subdomains, digits, and phishing keywords."""
    host = extract_clean_hostname(url_or_host)
    if not host:
        return {
            "domain": "",
            "subdomain_depth": 0,
            "length": 0,
            "entropy": 0.0,
            "digit_ratio": 0.0,
            "suspicious_keywords": [],
            "structural_risk": "Unknown",
            "signals": [],
        }

    parts = host.split(".")
    subdomain_depth = max(0, len(parts) - 2)
    label_text = ".".join(parts[:-1]) if len(parts) >= 2 else host
    entropy = shannon_entropy(label_text.replace(".", "").replace("-", ""))
    digits = sum(1 for ch in host if ch.isdigit())
    digit_ratio = round(digits / max(1, len(host)), 3)
    kw_hits = [kw for kw in SUSPICIOUS_HOST_KEYWORDS if kw in host]

    signals: List[str] = []
    risk_points = 0

    if subdomain_depth >= 3:
        signals.append(f"Unusually deep subdomain chain (depth {subdomain_depth})")
        risk_points += 2
    if len(host) >= 40:
        signals.append(f"Very long hostname ({len(host)} characters)")
        risk_points += 1
    if entropy >= 3.8 and len(label_text) >= 12:
        signals.append(f"High character entropy ({entropy} bits/char) — possible auto-generated domain")
        risk_points += 2
    if digit_ratio >= 0.25 or DIGIT_RUN_RE.search(host):
        signals.append("Heavy numeric sequence inside domain name")
        risk_points += 1
    if kw_hits:
        signals.append(f"Contains phishing/promo keyword(s): {', '.join(kw_hits[:4])}")
        risk_points += min(3, len(kw_hits))

    if risk_points >= 4:
        risk = "High"
    elif risk_points >= 2:
        risk = "Medium"
    else:
        risk = "Low"

    return {
        "domain": host,
        "subdomain_depth": subdomain_depth,
        "length": len(host),
        "entropy": entropy,
        "digit_ratio": digit_ratio,
        "suspicious_keywords": kw_hits,
        "structural_risk": risk,
        "risk_points": risk_points,
        "signals": signals,
    }
