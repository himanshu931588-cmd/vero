"""YouTube video analysis service with parallel Data API v3 calls + public oEmbed fallback."""

from __future__ import annotations

import asyncio
import logging
import re
from typing import Any, Dict, List, Optional
from urllib.parse import parse_qs, urlparse

import httpx

from app.config import CREDIBLE_YOUTUBE_CHANNELS, YOUTUBE_API_BASE, settings
from app.schemas import ScoreFactor
from app.services.factcheck import (
    build_fact_check_links,
    evaluate_fact_check_matches,
    search_google_fact_check,
)
from app.services.http_client import get_http_client
from app.services.scoring import build_credibility
from app.services.text_nlp import _compile_phrase_map, _match_compiled, analyze_sentiment, analyze_text_signals

logger = logging.getLogger("vero.youtube")

VIDEO_ID_RE = re.compile(r"^[A-Za-z0-9_-]{11}$")
DURATION_RE = re.compile(r"^PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?$")
SKEPTIC_WORDS = [
    "fake", "misleading", "clickbait", "lie", "lies", "propaganda",
    "false", "source", "proof", "debunk", "debunked", "scripted", "misinfo",
]
_SKEPTIC_COMPILED = _compile_phrase_map(SKEPTIC_WORDS)
CLICKBAIT_BRACKET_RE = re.compile(r"\[(shocking|exposed|banned|leaked|urgent|exclusive|breaking|100%)\]", re.IGNORECASE)


def extract_youtube_video_id(raw_url: str) -> Optional[str]:
    """Extract and validate the 11-character YouTube video ID from common URL formats."""
    url = raw_url.strip()
    if not url:
        return None
    if not url.startswith(("http://", "https://")):
        url = "https://" + url

    parsed = urlparse(url)
    host = (parsed.hostname or "").lower().removeprefix("www.").removeprefix("m.")

    candidate: Optional[str] = None
    if host == "youtu.be":
        candidate = parsed.path.strip("/").split("/")[0]
    elif host in {"youtube.com", "youtube-nocookie.com"}:
        if parsed.path == "/watch":
            candidate = parse_qs(parsed.query).get("v", [None])[0]
        else:
            match = re.match(r"^/(?:embed|shorts|live|v)/([^/?#]+)", parsed.path)
            if match:
                candidate = match.group(1)
    else:
        return None

    if candidate and VIDEO_ID_RE.match(candidate):
        return candidate
    return None


def format_iso_duration(duration: Optional[str]) -> str:
    """Convert ISO-8601 YouTube duration (e.g. PT1H4M9S) to human-readable H:MM:SS."""
    if not duration:
        return "N/A"
    match = DURATION_RE.match(duration)
    if not match:
        return "N/A"
    hours = int(match.group(1) or 0)
    minutes = int(match.group(2) or 0)
    seconds = int(match.group(3) or 0)
    if hours > 0:
        return f"{hours}:{minutes:02d}:{seconds:02d}"
    return f"{minutes}:{seconds:02d}"


def _safe_int(value: Any) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return 0


def _calculate_engagement_level(stats: Dict[str, Any]) -> Dict[str, Any]:
    views = _safe_int(stats.get("viewCount"))
    likes = _safe_int(stats.get("likeCount"))
    comments = _safe_int(stats.get("commentCount"))
    if views <= 0:
        return {"level": "Unknown", "like_rate": 0.0, "comment_rate": 0.0}
    like_rate = round((likes / views) * 100, 2)
    comment_rate = round((comments / views) * 100, 2)
    if like_rate >= 5 or comment_rate >= 0.8:
        level = "High"
    elif like_rate >= 2 or comment_rate >= 0.3:
        level = "Medium"
    else:
        level = "Low"
    return {"level": level, "like_rate": like_rate, "comment_rate": comment_rate}


def _is_known_credible_channel(channel_title: str) -> bool:
    normalized = " ".join(channel_title.lower().strip().split())
    return normalized in CREDIBLE_YOUTUBE_CHANNELS


async def _fetch_channel(client: httpx.AsyncClient, channel_id: str, api_key: str) -> Optional[Dict[str, Any]]:
    try:
        c_resp = await client.get(
            f"{YOUTUBE_API_BASE}/channels",
            params={"id": channel_id, "part": "snippet,statistics", "key": api_key},
        )
        if c_resp.status_code == 200:
            items = c_resp.json().get("items") or []
            return items[0] if items else None
    except httpx.HTTPError as exc:
        logger.warning("YouTube channel fetch failed: %s", exc)
    return None


async def _fetch_comments(client: httpx.AsyncClient, video_id: str, api_key: str) -> List[Dict[str, Any]]:
    try:
        cm_resp = await client.get(
            f"{YOUTUBE_API_BASE}/commentThreads",
            params={
                "videoId": video_id,
                "part": "snippet",
                "maxResults": 40,
                "order": "relevance",
                "textFormat": "plainText",
                "key": api_key,
            },
        )
        if cm_resp.status_code == 200:
            return cm_resp.json().get("items") or []
    except httpx.HTTPError as exc:
        logger.warning("YouTube comment fetch failed: %s", exc)
    return []


async def _fetch_youtube_api_data(video_id: str, api_key: str) -> Dict[str, Any]:
    timeout = httpx.Timeout(settings.request_timeout, connect=5.0)
    client = get_http_client()
    v_resp = await client.get(
        f"{YOUTUBE_API_BASE}/videos",
        params={"id": video_id, "part": "snippet,statistics,contentDetails", "key": api_key},
        timeout=timeout,
    )
    if v_resp.status_code != 200:
        raise ValueError(f"YouTube API returned HTTP {v_resp.status_code}.")
    items = v_resp.json().get("items") or []
    if not items:
        raise ValueError("Video not found, removed, or set to private.")
    video = items[0]

    channel_id = video.get("snippet", {}).get("channelId")
    if channel_id:
        channel, comments = await asyncio.gather(
            _fetch_channel(client, channel_id, api_key),
            _fetch_comments(client, video_id, api_key),
        )
    else:
        channel = None
        comments = await _fetch_comments(client, video_id, api_key)

    return {"video": video, "channel": channel, "comments": comments}


async def _fetch_oembed_data(video_id: str) -> Dict[str, Any]:
    watch_url = f"https://www.youtube.com/watch?v={video_id}"
    timeout = httpx.Timeout(settings.request_timeout, connect=5.0)
    client = get_http_client()
    resp = await client.get(
        "https://www.youtube.com/oembed",
        params={"url": watch_url, "format": "json"},
        timeout=timeout,
    )
    if resp.status_code == 404:
        raise ValueError("Video not found or unavailable.")
    if resp.status_code in {401, 403}:
        raise ValueError("Video embedding/metadata is restricted by the uploader.")
    resp.raise_for_status()
    return resp.json()


def _analyze_comments(comments: List[Dict[str, Any]]) -> Dict[str, Any]:
    if not comments:
        return {
            "analyzed_count": 0,
            "positive": 0,
            "neutral": 0,
            "negative": 0,
            "samples": [],
            "skepticism_count": 0,
        }

    pos = neu = neg = skepticism = 0
    samples = []

    for item in comments:
        snippet = (
            item.get("snippet", {})
            .get("topLevelComment", {})
            .get("snippet", {})
        )
        text = snippet.get("textOriginal") or snippet.get("textDisplay") or ""
        if not text:
            continue
        sent = analyze_sentiment(text)
        label = sent["label"]
        if label == "Positive":
            pos += 1
        elif label == "Negative":
            neg += 1
        else:
            neu += 1

        # Whole-word boundary check avoids false positives like "resource" matching "source"
        if _match_compiled(text.lower(), _SKEPTIC_COMPILED):
            skepticism += 1

        if len(samples) < 5:
            samples.append(
                {
                    "author": snippet.get("authorDisplayName", "YouTube Viewer"),
                    "text": text[:240] + ("..." if len(text) > 240 else ""),
                    "likes": _safe_int(snippet.get("likeCount")),
                    "sentiment": label,
                }
            )

    total = pos + neu + neg or 1
    return {
        "analyzed_count": pos + neu + neg,
        "positive": round((pos / total) * 100),
        "neutral": round((neu / total) * 100),
        "negative": round((neg / total) * 100),
        "skepticism_count": skepticism,
        "samples": samples,
    }


async def analyze_youtube_video(raw_url: str) -> Dict[str, Any]:
    """Analyze a YouTube video using Data API v3 when configured, or oEmbed fallback."""
    video_id = extract_youtube_video_id(raw_url)
    if not video_id:
        raise ValueError(
            "Invalid YouTube URL. Supported formats: youtube.com/watch?v=..., "
            "youtu.be/..., youtube.com/shorts/..., youtube.com/live/..., youtube.com/embed/..."
        )

    canonical_url = f"https://www.youtube.com/watch?v={video_id}"
    thumbnail_url = f"https://i.ytimg.com/vi/{video_id}/hqdefault.jpg"
    api_key = settings.youtube_api_key

    data_mode = "oembed_fallback"
    title = ""
    description = ""
    channel_title = "Unknown Channel"
    channel_url = None
    channel_subs: Optional[int] = None
    channel_videos: Optional[int] = None
    published_at = None
    duration = "N/A"
    stats = {"viewCount": 0, "likeCount": 0, "commentCount": 0}
    comment_summary = {
        "analyzed_count": 0,
        "positive": 0,
        "neutral": 0,
        "negative": 0,
        "skepticism_count": 0,
        "samples": [],
    }
    api_note: Optional[str] = None

    if api_key:
        try:
            api_data = await _fetch_youtube_api_data(video_id, api_key)
            data_mode = "youtube_api_v3"
            video = api_data["video"]
            channel = api_data["channel"]
            snippet = video.get("snippet", {})
            stats = video.get("statistics", {})
            content_details = video.get("contentDetails", {})

            title = snippet.get("title", "")
            description = snippet.get("description", "")
            channel_title = snippet.get("channelTitle", "Unknown Channel")
            published_at = snippet.get("publishedAt")
            duration = format_iso_duration(content_details.get("duration"))

            thumbs = snippet.get("thumbnails") or {}
            thumbnail_url = (
                (thumbs.get("high") or thumbs.get("medium") or thumbs.get("default") or {}).get("url")
                or thumbnail_url
            )

            if channel:
                c_stats = channel.get("statistics", {})
                if not c_stats.get("hiddenSubscriberCount"):
                    channel_subs = _safe_int(c_stats.get("subscriberCount"))
                channel_videos = _safe_int(c_stats.get("videoCount"))
                custom_url = channel.get("snippet", {}).get("customUrl")
                if custom_url:
                    channel_url = f"https://www.youtube.com/{custom_url}"

            comment_summary = _analyze_comments(api_data["comments"])
        except (ValueError, httpx.HTTPError) as exc:
            api_note = f"YouTube Data API unavailable ({exc}); switched to public oEmbed fallback."

    if data_mode != "youtube_api_v3":
        try:
            oembed = await _fetch_oembed_data(video_id)
            title = oembed.get("title", f"YouTube Video ({video_id})")
            channel_title = oembed.get("author_name", "Unknown Channel")
            channel_url = oembed.get("author_url")
            thumbnail_url = oembed.get("thumbnail_url") or thumbnail_url
            if not api_note:
                api_note = (
                    "Running in public oEmbed mode (no YOUTUBE_API_KEY configured). "
                    "Add YOUTUBE_API_KEY in .env for view counts, subscriber count, and comment sentiment analysis."
                )
        except (ValueError, httpx.HTTPError) as exc:
            raise ValueError(
                f"Unable to retrieve YouTube metadata for video '{video_id}': {exc}"
            ) from exc

    combined_text = f"{title}\n\n{description}".strip()
    fc_task = asyncio.create_task(search_google_fact_check(title))
    nlp = analyze_text_signals(combined_text)
    engagement = _calculate_engagement_level(stats)
    known_credible = _is_known_credible_channel(channel_title)
    has_clickbait_bracket = bool(CLICKBAIT_BRACKET_RE.search(title))

    factors: List[ScoreFactor] = []

    if known_credible:
        factors.append(
            ScoreFactor(
                name="Recognized News / Official Channel",
                impact=16,
                status="positive",
                description=f"'{channel_title}' matches a recognized news, fact-check, or official channel.",
            )
        )

    if nlp["sensational_score"] >= 50 or has_clickbait_bracket:
        factors.append(
            ScoreFactor(
                name="Title / Description Clickbait",
                impact=-18,
                status="negative",
                description="High sensationalism, clickbait tags, urgency, or ALL-CAPS wording in title/description.",
            )
        )
    elif nlp["sensational_score"] >= 20:
        factors.append(
            ScoreFactor(
                name="Title / Description Tone",
                impact=-6,
                status="warning",
                description="Moderately sensational phrasing detected in title or description.",
            )
        )
    else:
        factors.append(
            ScoreFactor(
                name="Title / Description Tone",
                impact=8,
                status="positive",
                description="Title and metadata avoid extreme clickbait language.",
            )
        )

    if data_mode == "youtube_api_v3":
        if channel_subs is not None:
            if channel_subs >= 500_000:
                factors.append(
                    ScoreFactor(
                        name="Established Channel",
                        impact=10,
                        status="positive",
                        description=f"Channel has {channel_subs:,} subscribers (popularity alone doesn't guarantee accuracy).",
                    )
                )
            elif channel_subs >= 50_000:
                factors.append(
                    ScoreFactor(
                        name="Established Channel",
                        impact=5,
                        status="neutral",
                        description=f"Channel has {channel_subs:,} subscribers.",
                    )
                )

        if comment_summary["analyzed_count"] >= 5:
            skeptic_ratio = comment_summary["skepticism_count"] / comment_summary["analyzed_count"]
            if skeptic_ratio >= 0.25:
                factors.append(
                    ScoreFactor(
                        name="Audience Fact-Check Flags",
                        impact=-18,
                        status="negative",
                        description=f"{comment_summary['skepticism_count']} of {comment_summary['analyzed_count']} top comments question accuracy or cite 'fake/clickbait'.",
                    )
                )
            elif comment_summary["positive"] >= 60:
                factors.append(
                    ScoreFactor(
                        name="Audience Reception",
                        impact=8,
                        status="positive",
                        description=f"{comment_summary['positive']}% of analyzed comments express positive reception.",
                    )
                )

        if nlp["evidence_score"] >= 40:
            factors.append(
                ScoreFactor(
                    name="Source References in Description",
                    impact=10,
                    status="positive",
                    description="Description includes attribution markers, links, or structured citations.",
                )
            )
        elif len(description) < 40:
            factors.append(
                ScoreFactor(
                    name="Sparse Description",
                    impact=-8,
                    status="warning",
                    description="Video description provides little context or source citations.",
                )
            )
    else:
        factors.append(
            ScoreFactor(
                name="Limited Metadata Mode",
                impact=0,
                status="neutral",
                description="Scored using title and channel info only; add YOUTUBE_API_KEY for full analysis.",
            )
        )

    fc_links = build_fact_check_links(title, prioritize_indian=bool(nlp["indian_context"]))
    fc_matches = await fc_task
    fc_factor = evaluate_fact_check_matches(fc_matches)
    if fc_factor:
        factors.append(fc_factor)

    credibility = build_credibility(55, factors)

    recommendations = [
        "Check whether the video description links to primary sources (official reports, studies, or raw footage).",
        "Cross-check bold political, historical, or medical claims using the fact-check links below.",
    ]
    if data_mode != "youtube_api_v3":
        recommendations.append("Configure YOUTUBE_API_KEY in .env to enable view/like stats, subscriber count, and comment sentiment.")

    educational_tips = [
        "High views or subscriber count do not automatically make a video factually accurate.",
        "Watch out for edited clips without timestamps, missing context, or dramatic background music.",
    ]

    return {
        "analysis_type": "video",
        "title": title,
        "input_preview": canonical_url,
        "credibility": credibility.model_dump(),
        "details": {
            "video_id": video_id,
            "url": canonical_url,
            "thumbnail_url": thumbnail_url,
            "channel_title": channel_title,
            "channel_url": channel_url,
            "channel_subscribers": channel_subs,
            "channel_video_count": channel_videos,
            "known_credible_channel": known_credible,
            "published_at": published_at,
            "duration": duration,
            "statistics": {
                "views": _safe_int(stats.get("viewCount")) if data_mode == "youtube_api_v3" else None,
                "likes": _safe_int(stats.get("likeCount")) if data_mode == "youtube_api_v3" else None,
                "comments": _safe_int(stats.get("commentCount")) if data_mode == "youtube_api_v3" else None,
                "engagement": engagement if data_mode == "youtube_api_v3" else None,
            },
            "content_analysis": {
                "topics": nlp["topics"],
                "claims": nlp["claims"],
                "manipulation_tactics": nlp["manipulation_tactics"],
                "sensational_score": nlp["sensational_score"],
                "bias_label": nlp["bias_label"],
                "description_preview": (description[:350] + "...") if len(description) > 350 else description,
                "description_urls": nlp["embedded_urls"][:5],
            },
            "comment_analysis": comment_summary,
            "api_note": api_note,
        },
        "recommendations": recommendations,
        "educational_tips": educational_tips,
        "fact_check_links": [link.model_dump() for link in fc_links],
        "fact_check_matches": [m.model_dump() for m in fc_matches],
        "data_mode": data_mode,
    }
