"""Shared 5-tier credibility scoring utilities."""

from __future__ import annotations

from typing import List, Tuple

from app.schemas import CredibilityInfo, ScoreFactor


def get_credibility_tier(score: int) -> Tuple[str, str, str]:
    """Return (label, css_class, summary) for a 0-100 credibility score."""
    clamped = max(0, min(100, int(round(score))))
    if clamped >= 90:
        return (
            "Verified True",
            "verified-true",
            "Strongly supported by trusted sources and credible reporting signals.",
        )
    if clamped >= 75:
        return (
            "Likely True",
            "likely-true",
            "Generally credible signals with minor items worth double-checking.",
        )
    if clamped >= 50:
        return (
            "Mixed/Needs Context",
            "mixed",
            "Contains unverified claims or incomplete context; cross-check before sharing.",
        )
    if clamped >= 25:
        return (
            "Likely False",
            "likely-false",
            "Shows multiple misinformation indicators or low-credibility signals.",
        )
    return (
        "Verified False",
        "verified-false",
        "Strong risk of fabricated, manipulated, or misleading content. Do not share.",
    )


def build_credibility(base_score: int, factors: List[ScoreFactor]) -> CredibilityInfo:
    """Aggregate factor impacts onto a base score and clamp to [0, 100]."""
    raw_score = base_score + sum(f.impact for f in factors)
    final_score = max(0, min(100, int(round(raw_score))))
    label, css_class, summary = get_credibility_tier(final_score)
    return CredibilityInfo(
        score=final_score,
        label=label,
        css_class=css_class,
        summary=summary,
        factors=factors,
    )
