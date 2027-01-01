"""News article fetching, charset-aware parsing, metadata extraction, and credibility analysis."""

from __future__ import annotations

import asyncio
import json
import math
from typing import Any, Dict, List, Optional
from urllib.parse import urlparse

import httpx
from bs4 import BeautifulSoup

from app.config import settings
from app.schemas import ScoreFactor
from app.services.factcheck import (
    build_fact_check_links,
    evaluate_fact_check_matches,
    lookup_domain_reputation,
    search_google_fact_check,
)
from app.services.readability import analyze_readability, extractive_summary
from app.services.scoring import build_credibility
from app.services.security import UnsafeUrlError, normalize_and_validate_url, safe_fetch_bytes
from app.services.text_nlp import analyze_text_signals


def _decode_html_bytes(raw_bytes: bytes) -> str:
    """Decode HTML bytes accurately using charset-normalizer when available."""
    try:
        from charset_normalizer import from_bytes

        best = from_bytes(raw_bytes[:65536]).best()
        if best and best.encoding:
            return raw_bytes.decode(best.encoding, errors="replace")
    except Exception:
        pass
    return raw_bytes.decode("utf-8", errors="replace")


def _extract_json_ld_article(soup: BeautifulSoup) -> Dict[str, Optional[str]]:
    """Extract author, publisher, headline, and datePublished from JSON-LD."""
    info: Dict[str, Optional[str]] = {
        "headline": None,
        "author": None,
        "publisher": None,
        "published_at": None,
    }
    for script in soup.find_all("script", type="application/ld+json"):
        raw = script.string or script.get_text()
        if not raw:
            continue
        try:
            data = json.loads(raw)
        except json.JSONDecodeError:
            continue

        candidates = data if isinstance(data, list) else [data]
        expanded: List[dict] = []
        for item in candidates:
            if isinstance(item, dict):
                if "@graph" in item and isinstance(item["@graph"], list):
                    expanded.extend(g for g in item["@graph"] if isinstance(g, dict))
                else:
                    expanded.append(item)

        for obj in expanded:
            schema_type = obj.get("@type", "")
            types = schema_type if isinstance(schema_type, list) else [schema_type]
            if not any("Article" in str(t) or "News" in str(t) for t in types):
                continue

            info["headline"] = info["headline"] or _as_str(obj.get("headline"))
            info["published_at"] = info["published_at"] or _as_str(obj.get("datePublished"))

            author = obj.get("author")
            if isinstance(author, list) and author:
                author = author[0]
            if isinstance(author, dict):
                info["author"] = info["author"] or _as_str(author.get("name"))
            elif isinstance(author, str):
                info["author"] = info["author"] or author.strip()

            publisher = obj.get("publisher")
            if isinstance(publisher, dict):
                info["publisher"] = info["publisher"] or _as_str(publisher.get("name"))
            elif isinstance(publisher, str):
                info["publisher"] = info["publisher"] or publisher.strip()
    return info


def _as_str(value: Any) -> Optional[str]:
    if isinstance(value, str) and value.strip():
        return value.strip()
    return None


def _meta_content(soup: BeautifulSoup, *names: str) -> Optional[str]:
    for name in names:
        tag = soup.find("meta", attrs={"property": name}) or soup.find("meta", attrs={"name": name})
        if tag and tag.get("content"):
            val = str(tag["content"]).strip()
            if val:
                return val
    return None


def parse_article_html(html: str, url: str) -> Dict[str, Any]:
    """Parse title, metadata, outbound citation domains, and clean main text from HTML."""
    soup = BeautifulSoup(html, "html.parser")
    ld = _extract_json_ld_article(soup)

    canonical_tag = soup.find("link", rel=lambda v: v and "canonical" in (v if isinstance(v, list) else [v]))
    canonical_url = canonical_tag.get("href").strip() if canonical_tag and canonical_tag.get("href") else url

    title = (
        ld["headline"]
        or _meta_content(soup, "og:title", "twitter:title")
        or (soup.title.get_text(strip=True) if soup.title else None)
        or urlparse(url).hostname
        or "Untitled Article"
    )
    description = _meta_content(soup, "og:description", "description", "twitter:description")
    author = ld["author"] or _meta_content(soup, "author", "article:author")
    publisher = ld["publisher"] or _meta_content(soup, "og:site_name")
    published_at = ld["published_at"] or _meta_content(
        soup, "article:published_time", "publish-date", "pubdate", "date"
    )

    page_host = (urlparse(url).hostname or "").lower().removeprefix("www.")

    for tag in soup(["script", "style", "noscript", "nav", "footer", "header", "aside", "form", "svg"]):
        tag.decompose()

    article_root = soup.find("article") or soup.find("main") or soup.body or soup

    # Count external citations linked inside the article body
    external_domains: List[str] = []
    trusted_citation_domains: List[str] = []
    seen_hosts = set()
    for a in article_root.find_all("a", href=True):
        href = str(a["href"]).strip()
        if not href.startswith(("http://", "https://")):
            continue
        link_host = (urlparse(href).hostname or "").lower().removeprefix("www.")
        if not link_host or link_host == page_host or link_host in seen_hosts:
            continue
        seen_hosts.add(link_host)
        external_domains.append(link_host)
        if lookup_domain_reputation(link_host)["credibility_rating"] == "High":
            trusted_citation_domains.append(link_host)

    paragraphs = [
        " ".join(p.get_text(" ", strip=True).split())
        for p in article_root.find_all("p")
    ]
    paragraphs = [p for p in paragraphs if len(p) >= 35]
    body_text = "\n".join(paragraphs)

    if len(body_text) < 80 and description:
        body_text = f"{title}. {description}"
    elif len(body_text) < 40:
        body_text = " ".join(article_root.get_text(" ", strip=True).split())[:6000]

    return {
        "title": title[:220],
        "description": (description or "")[:400],
        "author": author,
        "publisher": publisher,
        "published_at": published_at,
        "canonical_url": canonical_url[:500],
        "body_text": body_text[:15000],
        "external_link_count": len(external_domains),
        "trusted_citations": trusted_citation_domains[:6],
    }


async def analyze_news(content_type: str, content: str) -> Dict[str, Any]:
    """Analyze a news article by URL (live fetch) or pasted text."""
    article_meta: Dict[str, Any] = {
        "title": None,
        "author": None,
        "publisher": None,
        "published_at": None,
        "canonical_url": None,
        "external_link_count": 0,
        "trusted_citations": [],
        "fetch_status": "not_applicable",
    }
    source_info: Dict[str, Any] = {
        "domain": "Pasted Text",
        "credibility_rating": "Unknown",
        "verification_status": "No Source URL Provided",
        "source_category": "Direct Text Input",
        "matched_rule": None,
    }
    final_url: Optional[str] = None
    headline_text: Optional[str] = None
    body_only_text: Optional[str] = None
    analysis_text = content.strip()
    data_mode = "live_backend"

    if content_type == "url":
        validated_url = await asyncio.to_thread(normalize_and_validate_url, content)
        final_url = validated_url
        hostname = urlparse(validated_url).hostname or ""
        source_info = lookup_domain_reputation(hostname)

        try:
            raw_bytes, fetched_url, resp_type = await safe_fetch_bytes(
                validated_url,
                max_bytes=settings.max_html_bytes,
                accept="text/html,application/xhtml+xml;q=0.9,*/*;q=0.5",
            )
            final_url = fetched_url
            source_info = lookup_domain_reputation(urlparse(fetched_url).hostname or hostname)

            if resp_type and "html" not in resp_type and "xml" not in resp_type and "text" not in resp_type:
                raise ValueError(f"URL returned unsupported content type: {resp_type}")

            def _decode_and_parse(data: bytes, url_str: str) -> Dict[str, Any]:
                return parse_article_html(_decode_html_bytes(data), url_str)

            parsed = await asyncio.to_thread(_decode_and_parse, raw_bytes, fetched_url)
            headline_text = parsed["title"]
            body_only_text = parsed["body_text"]
            article_meta = {
                "title": parsed["title"],
                "description": parsed["description"],
                "author": parsed["author"],
                "publisher": parsed["publisher"],
                "published_at": parsed["published_at"],
                "canonical_url": parsed["canonical_url"],
                "external_link_count": parsed["external_link_count"],
                "trusted_citations": parsed["trusted_citations"],
                "fetch_status": "fetched",
            }
            analysis_text = f"{parsed['title']}\n\n{parsed['body_text']}".strip()
        except UnsafeUrlError:
            raise
        except (httpx.HTTPError, ValueError) as exc:
            raise ValueError(
                f"Could not fetch article content from {source_info['domain']} ({exc}). "
                "The site may block automated requests or be behind a paywall. "
                "Try using the 'Paste Text' tab instead."
            ) from exc
    else:
        if len(analysis_text) < 30:
            raise ValueError("Please paste at least 30 characters of news text for meaningful analysis.")

    # Overlap external fact-check lookup with local NLP, readability, and summarization work
    prelim_query = article_meta.get("title") or analysis_text[:120]
    fc_task = asyncio.create_task(search_google_fact_check(prelim_query))

    nlp = analyze_text_signals(analysis_text)
    readability = analyze_readability(analysis_text)
    summary_sentences = extractive_summary(analysis_text, max_sentences=2)
    if content_type == "text" and nlp["embedded_urls"]:
        first_host = urlparse(nlp["embedded_urls"][0]).hostname or ""
        if first_host:
            source_info = lookup_domain_reputation(first_host)
            source_info["note"] = "Inferred from URL found inside pasted text."

    # Detect clickbait headline vs calmer body text
    headline_gap_warning = False
    if headline_text and body_only_text and len(body_only_text) >= 120:
        h_nlp = analyze_text_signals(headline_text)
        b_nlp = analyze_text_signals(body_only_text)
        if int(h_nlp["sensational_score"]) - int(b_nlp["sensational_score"]) >= 30:
            headline_gap_warning = True

    factors: List[ScoreFactor] = []

    # 1. Source reputation & lookalike detection
    rating = source_info["credibility_rating"]
    if source_info.get("impersonated_domain"):
        factors.append(
            ScoreFactor(
                name="Lookalike / Impersonation Domain",
                impact=-35,
                status="negative",
                description=str(source_info.get("lookalike_warning") or "Domain resembles a trusted institution."),
            )
        )
    elif rating == "High":
        factors.append(
            ScoreFactor(
                name="Source Reputation",
                impact=22,
                status="positive",
                description=f"{source_info['domain']} is listed as a high-credibility {source_info['source_category']}.",
            )
        )
    elif rating == "Medium":
        factors.append(
            ScoreFactor(
                name="Source Reputation",
                impact=4,
                status="neutral",
                description=f"{source_info['domain']} has mixed or opinion-heavy signals; verify key claims.",
            )
        )
    elif rating == "Low":
        factors.append(
            ScoreFactor(
                name="Source Reputation",
                impact=-28,
                status="negative",
                description=f"{source_info['domain']} is flagged as {source_info['verification_status']} ({source_info['source_category']}).",
            )
        )
    else:
        factors.append(
            ScoreFactor(
                name="Source Reputation",
                impact=0,
                status="neutral",
                description="Source domain is not in our curated rating list — check its 'About Us' and editorial standards.",
            )
        )

    # 2. Attribution & journalistic evidence
    if nlp["evidence_score"] >= 55:
        factors.append(
            ScoreFactor(
                name="Citations & Evidence",
                impact=16,
                status="positive",
                description="Contains clear source attribution, quotes, or balanced phrasing.",
            )
        )
    elif nlp["evidence_score"] >= 25:
        factors.append(
            ScoreFactor(
                name="Citations & Evidence",
                impact=6,
                status="neutral",
                description="Includes some references or figures, though independent verification is advised.",
            )
        )
    else:
        factors.append(
            ScoreFactor(
                name="Citations & Evidence",
                impact=-10,
                status="warning",
                description="Lacks named sources, official citations, or balanced viewpoints.",
            )
        )

    # 3. Primary-source outbound links inside fetched article
    if article_meta["trusted_citations"]:
        factors.append(
            ScoreFactor(
                name="Primary Source Links",
                impact=8,
                status="positive",
                description=f"Links directly to trusted source(s): {', '.join(article_meta['trusted_citations'][:3])}.",
            )
        )

    # 4. Sensationalism / clickbait
    if nlp["sensational_score"] >= 55:
        factors.append(
            ScoreFactor(
                name="Sensationalism / Clickbait",
                impact=-22,
                status="negative",
                description="High sensational language, ALL-CAPS, or urgency phrasing detected.",
            )
        )
    elif nlp["sensational_score"] >= 25:
        factors.append(
            ScoreFactor(
                name="Sensationalism / Clickbait",
                impact=-8,
                status="warning",
                description="Contains moderately emotional or clickbait-style wording.",
            )
        )

    if headline_gap_warning:
        factors.append(
            ScoreFactor(
                name="Headline Sensationalism Gap",
                impact=-10,
                status="warning",
                description="The headline is noticeably more sensational than the article body — read beyond the title.",
            )
        )

    # 5. Manipulation tactics
    if len(nlp["manipulation_tactics"]) >= 2:
        tactic_names = ", ".join(str(t["tactic"]) for t in nlp["manipulation_tactics"][:3])
        factors.append(
            ScoreFactor(
                name="Manipulation Tactics",
                impact=-14,
                status="negative",
                description=f"Multiple persuasion tactics detected: {tactic_names}.",
            )
        )

    # 6. Bias framing
    if nlp["bias_score"] >= 50:
        factors.append(
            ScoreFactor(
                name="Loaded Framing",
                impact=-12,
                status="warning",
                description=f"Detected {nlp['bias_label'].lower()}; read critically.",
            )
        )

    # 7. Author / date transparency (for fetched URLs)
    if content_type == "url":
        if article_meta.get("author") and article_meta.get("published_at"):
            factors.append(
                ScoreFactor(
                    name="Transparency Metadata",
                    impact=8,
                    status="positive",
                    description="Article clearly provides both author byline and publication date.",
                )
            )
        elif not article_meta.get("author") and not article_meta.get("published_at"):
            factors.append(
                ScoreFactor(
                    name="Transparency Metadata",
                    impact=-8,
                    status="warning",
                    description="No author byline or publication date found on the page.",
                )
            )

    # 8. High-risk health/medical claims caution
    if "Health & Medicine" in nlp["topics"] and rating != "High":
        factors.append(
            ScoreFactor(
                name="Health Claim Caution",
                impact=-12,
                status="warning",
                description="Medical claims from non-official sources require verification from WHO/MoHFW/peer-reviewed journals.",
            )
        )

    # 9. External Fact-Check API integration
    query_source = article_meta.get("title") or (nlp["claims"][0] if nlp["claims"] else analysis_text[:120])
    fc_links = build_fact_check_links(query_source, prioritize_indian=bool(nlp["indian_context"]))
    if query_source == prelim_query:
        fc_matches = await fc_task
    else:
        fc_task.cancel()
        try:
            await fc_task
        except asyncio.CancelledError:
            pass
        fc_matches = await search_google_fact_check(query_source)
    fc_factor = evaluate_fact_check_matches(fc_matches)
    if fc_factor:
        factors.append(fc_factor)

    credibility = build_credibility(50, factors)

    title = article_meta.get("title") or (
        analysis_text.splitlines()[0][:100] if analysis_text else "News Article Analysis"
    )
    preview = (analysis_text[:260] + "...") if len(analysis_text) > 260 else analysis_text
    read_time_minutes = max(1, math.ceil(int(nlp["word_count"]) / 200)) if int(nlp["word_count"]) > 0 else 1

    recommendations = []
    if credibility.score >= 75:
        recommendations.append("Signals look credible, though major breaking claims should still be cross-checked across 2+ outlets.")
    elif credibility.score >= 50:
        recommendations.append("Verify the specific claims below using the linked fact-checking search buttons before sharing.")
    else:
        recommendations.append("Hold off on sharing this content until confirmed by reputable wire services or official agencies.")

    if source_info.get("impersonated_domain"):
        recommendations.append(f"Warning: Check the URL carefully — navigate directly to {source_info['impersonated_domain']} instead.")
    if nlp["claims"]:
        recommendations.append("Compare extracted statistics, dates, and quotes directly against primary sources (e.g. PIB, RBI, WHO).")
    if content_type == "url" and source_info["credibility_rating"] == "Unknown":
        recommendations.append("Search the domain name along with 'fact check' or 'reliability' to verify who publishes it.")

    educational_tips = [
        "Check the publication date — old articles are frequently reshared as breaking news.",
        "Read beyond the headline; sensational titles often exaggerate cautious reporting inside the article.",
    ]
    if "Health & Medicine" in nlp["topics"]:
        educational_tips.append("Look for peer-reviewed studies or official guidance (WHO, ICMR, MoHFW) for any health claim.")

    return {
        "analysis_type": "news",
        "title": title,
        "input_preview": preview,
        "credibility": credibility.model_dump(),
        "details": {
            "content_type": "URL" if content_type == "url" else "Text",
            "url": final_url,
            "source": source_info,
            "article_metadata": article_meta,
            "nlp": {
                "word_count": nlp["word_count"],
                "read_time_minutes": read_time_minutes,
                "sentence_count": nlp["sentence_count"],
                "avg_sentence_length": nlp["avg_sentence_length"],
                "lexical_diversity": nlp["lexical_diversity"],
                "topics": nlp["topics"],
                "claims": nlp["claims"],
                "claims_detailed": nlp["claims_detailed"],
                "manipulation_tactics": nlp["manipulation_tactics"],
                "bias_score": nlp["bias_score"],
                "bias_label": nlp["bias_label"],
                "sensational_score": nlp["sensational_score"],
                "sensational_phrases": nlp["sensational_phrases"],
                "evidence_score": nlp["evidence_score"],
                "attribution_hits": nlp["attribution_hits"],
                "factuality_rating": nlp["factuality_rating"],
                "sentiment": nlp["sentiment"],
                "embedded_urls": nlp["embedded_urls"][:5],
                "headline_gap_warning": headline_gap_warning,
                "readability": readability,
                "extractive_summary": summary_sentences,
            },
        },
        "recommendations": recommendations,
        "educational_tips": educational_tips,
        "fact_check_links": [link.model_dump() for link in fc_links],
        "fact_check_matches": [m.model_dump() for m in fc_matches],
        "data_mode": data_mode,
    }
