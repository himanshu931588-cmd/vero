"""Application configuration, trusted sources, and team metadata."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import List

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")


def _parse_bool(value: str | None, default: bool = False) -> bool:
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def _parse_int(value: str | None, default: int, *, minimum: int = 1, maximum: int = 1_000_000) -> int:
    if value is None or not value.strip():
        return default
    try:
        parsed = int(value.strip())
    except ValueError:
        return default
    return max(minimum, min(maximum, parsed))


def _parse_float(value: str | None, default: float, *, minimum: float = 0.5, maximum: float = 120.0) -> float:
    if value is None or not value.strip():
        return default
    try:
        parsed = float(value.strip())
    except ValueError:
        return default
    return max(minimum, min(maximum, parsed))


def _parse_origins(value: str | None) -> List[str]:
    if not value:
        return ["http://127.0.0.1:8000", "http://localhost:8000"]
    return [origin.strip() for origin in value.split(",") if origin.strip()]


@dataclass(frozen=True)
class Settings:
    app_name: str = "Vero"
    app_version: str = "2.2.0"
    host: str = field(default_factory=lambda: os.getenv("VERO_HOST", "127.0.0.1"))
    port: int = field(default_factory=lambda: _parse_int(os.getenv("VERO_PORT"), 8000, minimum=1, maximum=65535))
    debug: bool = field(default_factory=lambda: _parse_bool(os.getenv("VERO_DEBUG"), False))
    log_level: str = field(default_factory=lambda: os.getenv("VERO_LOG_LEVEL", "INFO").upper())
    db_path: Path = field(
        default_factory=lambda: Path(os.getenv("VERO_DB_PATH", str(BASE_DIR / "data" / "vero.db")))
        if os.path.isabs(os.getenv("VERO_DB_PATH", ""))
        else BASE_DIR / os.getenv("VERO_DB_PATH", "data/vero.db")
    )
    cors_origins: List[str] = field(
        default_factory=lambda: _parse_origins(os.getenv("VERO_CORS_ORIGINS"))
    )
    youtube_api_key: str = field(default_factory=lambda: os.getenv("YOUTUBE_API_KEY", "").strip())
    google_factcheck_api_key: str = field(
        default_factory=lambda: os.getenv("GOOGLE_FACTCHECK_API_KEY", "").strip()
    )
    admin_api_key: str = field(default_factory=lambda: os.getenv("VERO_ADMIN_API_KEY", "").strip())
    request_timeout: float = field(
        default_factory=lambda: _parse_float(os.getenv("VERO_REQUEST_TIMEOUT"), 10.0, minimum=1.0, maximum=60.0)
    )
    rate_limit_per_minute: int = field(
        default_factory=lambda: _parse_int(os.getenv("VERO_RATE_LIMIT_PER_MIN"), 60, minimum=5, maximum=10000)
    )
    cache_ttl_seconds: int = field(
        default_factory=lambda: _parse_int(os.getenv("VERO_CACHE_TTL_SECONDS"), 900, minimum=0, maximum=86400)
    )
    allow_seeding: bool = field(default_factory=lambda: _parse_bool(os.getenv("VERO_ALLOW_SEEDING"), True))
    max_html_bytes: int = 2 * 1024 * 1024  # 2 MB
    max_image_bytes: int = 10 * 1024 * 1024  # 10 MB
    max_image_pixels: int = 25_000_000  # 25 MP decompression-bomb guard
    max_batch_items: int = 10
    static_dir: Path = BASE_DIR / "static"


settings = Settings()

YOUTUBE_API_BASE = "https://www.googleapis.com/youtube/v3"
FACTCHECK_API_URL = "https://factchecktools.googleapis.com/v1alpha1/claims:search"

TRUSTED_FACT_CHECKERS = [
    {
        "id": "factcheck_org",
        "name": "FactCheck.org",
        "icon": "🌐",
        "url": "https://www.factcheck.org",
        "search_url": "https://www.factcheck.org/?s={query}",
        "type": "International",
        "category": "international",
        "specialization": ["Political claims", "Government data", "Public statements"],
        "credibility": "High",
    },
    {
        "id": "the_wire",
        "name": "The Wire Fact Check",
        "icon": "🇮🇳",
        "url": "https://thewire.in/category/the-wire-fact-check",
        "search_url": "https://thewire.in/search?q={query}",
        "type": "Indian Focus",
        "category": "indian",
        "specialization": ["Indian politics", "Social issues", "Government policies"],
        "credibility": "High",
    },
    {
        "id": "bbc_verify",
        "name": "BBC Verify",
        "icon": "📺",
        "url": "https://www.bbc.com/news/reality_check",
        "search_url": "https://www.bbc.co.uk/search?q={query}",
        "type": "International",
        "category": "international",
        "specialization": ["International news", "Statistics", "Policy analysis"],
        "credibility": "High",
    },
    {
        "id": "politifact",
        "name": "PolitiFact",
        "icon": "⚖️",
        "url": "https://www.politifact.com",
        "search_url": "https://www.politifact.com/search/?q={query}",
        "type": "International",
        "category": "international",
        "specialization": ["Political statements", "Campaign promises", "Elections"],
        "credibility": "High",
    },
    {
        "id": "snopes",
        "name": "Snopes",
        "icon": "🔍",
        "url": "https://www.snopes.com",
        "search_url": "https://www.snopes.com/search/{query}/",
        "type": "General",
        "category": "international",
        "specialization": ["Urban legends", "Viral content", "General claims"],
        "credibility": "High",
    },
    {
        "id": "pib",
        "name": "PIB Fact Check",
        "icon": "🏛️",
        "url": "https://factcheck.pib.gov.in",
        "search_url": "https://www.google.com/search?q=site%3Apib.gov.in+fact+check+{query}",
        "type": "Official",
        "category": "official",
        "specialization": ["Government schemes", "Official policies", "Public information"],
        "credibility": "Official",
    },
    {
        "id": "boom",
        "name": "BOOM Fact Check",
        "icon": "💥",
        "url": "https://www.boomlive.in/fact-check",
        "search_url": "https://www.boomlive.in/search?search={query}",
        "type": "Indian Focus",
        "category": "indian",
        "specialization": ["Social media claims", "WhatsApp forwards", "Viral content"],
        "credibility": "High",
    },
    {
        "id": "altnews",
        "name": "Alt News",
        "icon": "📱",
        "url": "https://www.altnews.in",
        "search_url": "https://www.altnews.in/?s={query}",
        "type": "Indian Focus",
        "category": "indian",
        "specialization": ["Communal claims", "Social media misinformation", "Image verification"],
        "credibility": "High",
    },
]

# Source credibility knowledge base (domain -> (rating, status, category))
DOMAIN_REPUTATION = {
    # High credibility - International & wire services
    "reuters.com": ("High", "Verified", "Wire Service"),
    "apnews.com": ("High", "Verified", "Wire Service"),
    "bbc.com": ("High", "Verified", "Public Broadcaster"),
    "bbc.co.uk": ("High", "Verified", "Public Broadcaster"),
    "bbc.in": ("High", "Verified", "Public Broadcaster"),
    "afp.com": ("High", "Verified", "Wire Service"),
    "dw.com": ("High", "Verified", "Public Broadcaster"),
    "npr.org": ("High", "Verified", "Public Broadcaster"),
    "theguardian.com": ("High", "Verified", "Mainstream News"),
    "nytimes.com": ("High", "Verified", "Mainstream News"),
    "washingtonpost.com": ("High", "Verified", "Mainstream News"),
    "economist.com": ("High", "Verified", "Mainstream News"),
    "nature.com": ("High", "Verified", "Scientific Journal"),
    "science.org": ("High", "Verified", "Scientific Journal"),
    "thelancet.com": ("High", "Verified", "Scientific Journal"),
    "nejm.org": ("High", "Verified", "Scientific Journal"),
    "pubmed.ncbi.nlm.nih.gov": ("High", "Verified", "Scientific Database"),
    "who.int": ("High", "Verified", "Official Health Agency"),
    "cdc.gov": ("High", "Verified", "Official Health Agency"),
    "nasa.gov": ("High", "Verified", "Official Science"),
    "factcheck.org": ("High", "Verified", "Fact-Checker"),
    "politifact.com": ("High", "Verified", "Fact-Checker"),
    "snopes.com": ("High", "Verified", "Fact-Checker"),
    "fullfact.org": ("High", "Verified", "Fact-Checker"),
    "leadstories.com": ("High", "Verified", "Fact-Checker"),
    # High credibility - Indian mainstream & official
    "thehindu.com": ("High", "Verified", "Indian Mainstream News"),
    "indianexpress.com": ("High", "Verified", "Indian Mainstream News"),
    "deccanherald.com": ("High", "Verified", "Indian Mainstream News"),
    "pti.in": ("High", "Verified", "Wire Service"),
    "ptinews.com": ("High", "Verified", "Wire Service"),
    "livemint.com": ("High", "Verified", "Business News"),
    "business-standard.com": ("High", "Verified", "Business News"),
    "theprint.in": ("High", "Verified", "Digital News"),
    "scroll.in": ("High", "Verified", "Digital News"),
    "newslaundry.com": ("High", "Verified", "Digital News"),
    "thewire.in": ("High", "Verified", "Digital News"),
    "ndtv.com": ("High", "Verified", "Broadcast News"),
    "hindustantimes.com": ("High", "Verified", "Indian Mainstream News"),
    "timesofindia.indiatimes.com": ("High", "Verified", "Indian Mainstream News"),
    "economictimes.indiatimes.com": ("High", "Verified", "Business News"),
    "boomlive.in": ("High", "Verified", "Fact-Checker"),
    "altnews.in": ("High", "Verified", "Fact-Checker"),
    "vishvasnews.com": ("High", "Verified", "Fact-Checker"),
    "factly.in": ("High", "Verified", "Fact-Checker"),
    "newschecker.in": ("High", "Verified", "Fact-Checker"),
    "factcrescendo.com": ("High", "Verified", "Fact-Checker"),
    "pib.gov.in": ("High", "Verified", "Official Government"),
    "rbi.org.in": ("High", "Verified", "Official Financial"),
    "isro.gov.in": ("High", "Verified", "Official Science"),
    "mohfw.gov.in": ("High", "Verified", "Official Health"),
    "icmr.gov.in": ("High", "Verified", "Official Health"),
    "eci.gov.in": ("High", "Verified", "Official Election Authority"),
    "sebi.gov.in": ("High", "Verified", "Official Financial"),
    "mygov.in": ("High", "Verified", "Official Government"),
    "gov.in": ("High", "Verified", "Official Government"),
    "nic.in": ("High", "Verified", "Official Government"),
    "newsonair.gov.in": ("High", "Verified", "Public Broadcaster"),
    "ddnews.gov.in": ("High", "Verified", "Public Broadcaster"),
    # Medium / Mixed credibility or opinion-heavy
    "news18.com": ("Medium", "Verify Independently", "Broadcast News"),
    "indiatoday.in": ("Medium", "Verify Independently", "Broadcast News"),
    "firstpost.com": ("Medium", "Verify Independently", "Digital News"),
    "dnaindia.com": ("Medium", "Verify Independently", "Digital News"),
    "zeenews.india.com": ("Medium", "Verify Independently", "Broadcast News"),
    "republicworld.com": ("Medium", "Verify Independently", "Broadcast News"),
    "wionews.com": ("Medium", "Verify Independently", "Broadcast News"),
    "swarajyamag.com": ("Medium", "Verify Independently", "Opinion / News"),
    "medium.com": ("Medium", "User-Generated", "Blogging Platform"),
    "substack.com": ("Medium", "User-Generated", "Newsletter Platform"),
    "wordpress.com": ("Medium", "User-Generated", "Personal Blog"),
    "quora.com": ("Medium", "User-Generated", "Q&A Forum"),
    # Low credibility / social / partisan
    "opindia.com": ("Low", "Often Biased / Verify", "Partisan Commentary"),
    "reddit.com": ("Low", "Unverified Social", "Social Forum"),
    "x.com": ("Low", "Unverified Social", "Social Media"),
    "twitter.com": ("Low", "Unverified Social", "Social Media"),
    "facebook.com": ("Low", "Unverified Social", "Social Media"),
    "instagram.com": ("Low", "Unverified Social", "Social Media"),
    "threads.net": ("Low", "Unverified Social", "Social Media"),
    "whatsapp.com": ("Low", "Unverified Social", "Messaging Platform"),
    "t.me": ("Low", "Unverified Social", "Messaging Platform"),
    "blogspot.com": ("Low", "User-Generated", "Personal Blog"),
    # Satire / known hoax domains
    "theonion.com": ("Low", "Satire", "Satire Publication"),
    "babylonbee.com": ("Low", "Satire", "Satire Publication"),
    "fakingnews.com": ("Low", "Satire", "Satire Publication"),
    "clickhole.com": ("Low", "Satire", "Satire Publication"),
    "thebeaverton.com": ("Low", "Satire", "Satire Publication"),
    "worldnewsdailyreport.com": ("Low", "Satire / Hoax", "Satire Publication"),
    "empirenews.net": ("Low", "Satire / Hoax", "Satire Publication"),
    "whatsappforwards.com": ("Low", "Disputed", "Questionable Site"),
    "fakenews.com": ("Low", "Disputed", "Questionable Site"),
    "clickbait.com": ("Low", "Disputed", "Questionable Site"),
    "beforeitsnews.com": ("Low", "Disputed", "Conspiracy / Unverified"),
    "naturalnews.com": ("Low", "Disputed", "Pseudoscience / Health Misinfo"),
}

# High-value domains monitored for typosquatting / lookalike impersonation checks
PROTECTED_IMPERSONATION_DOMAINS = (
    "reuters.com", "apnews.com", "bbc.com", "thehindu.com", "indianexpress.com",
    "ndtv.com", "pib.gov.in", "rbi.org.in", "isro.gov.in", "mohfw.gov.in",
    "eci.gov.in", "who.int", "cdc.gov", "altnews.in", "boomlive.in",
    "snopes.com", "politifact.com", "factcheck.org", "sbi.co.in", "uidai.gov.in",
)

# Known credible YouTube channel handles/names (informational signal only)
CREDIBLE_YOUTUBE_CHANNELS = {
    "reuters", "associated press", "bbc news", "bbc verify", "dw news", "npr",
    "the hindu", "indian express", "ndtv", "pti news", "sansad tv", "dd news",
    "press information bureau", "pib india", "world health organization", "who",
    "isro official", "nasa", "boom live", "alt news", "factcheck.org", "newslaundry",
}

TEAM_DATA = [
    {
        "name": "Himanshu Mishra",
        "role": "Co-Founder & Team Leader",
        "education": "B.Tech Computer Science Engineering — First Year",
        "status": "Current Student",
        "description": (
            "Leading platform development, frontend experience, and YouTube analysis "
            "architecture for accessible misinformation verification."
        ),
        "contributions": [
            "Platform vision & frontend interface",
            "YouTube video analysis workflow",
            "AI verification system design",
            "Multi-platform user experience",
        ],
    },
    {
        "name": "Faisal Akhtar Khan",
        "role": "Co-Founder & Backend Lead",
        "education": "B.Tech AI & Data Science — First Year",
        "status": "Current Student",
        "description": (
            "Architecting the Python backend services, NLP analysis pipelines, "
            "and multi-source fact-checking integrations."
        ),
        "contributions": [
            "FastAPI REST backend architecture",
            "News article extraction & NLP analysis",
            "Fact-checking pipeline integration",
            "Credibility scoring framework",
        ],
    },
    {
        "name": "Aditya Kumar",
        "role": "Database & Operations Lead",
        "education": "First Year Engineering Student",
        "status": "Current Student",
        "description": (
            "Managing database persistence, image forensics pipelines, "
            "WhatsApp forward detection, and live monitoring dashboards."
        ),
        "contributions": [
            "SQLite analysis history & monitoring store",
            "Image forensics & OCR pipeline",
            "Social media & chain message detection",
            "Testing & platform reliability",
        ],
    },
]
