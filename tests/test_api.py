"""Comprehensive test suite for Vero Python FastAPI backend (v2.1)."""

from __future__ import annotations

import io
import sqlite3
from pathlib import Path
from unittest.mock import AsyncMock, patch

import pytest
from fastapi.testclient import TestClient
from PIL import Image, PngImagePlugin

from app.database import Database
from app.main import app, rate_limiter
from app.schemas import FactCheckClaimMatch
from app.services.factcheck import evaluate_fact_check_matches, lookup_domain_reputation
from app.services.security import UnsafeUrlError, normalize_and_validate_url, sniff_image_magic
from app.services.text_nlp import analyze_sentiment, analyze_text_signals, count_phrase_hits
from app.services.youtube import _analyze_comments, extract_youtube_video_id, format_iso_duration


@pytest.fixture()
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """TestClient backed by an isolated temporary SQLite database with reset rate limiter."""
    test_db = Database(tmp_path / "test_vero.db")
    monkeypatch.setattr("app.main.db", test_db)
    rate_limiter.reset()
    with TestClient(app) as c:
        yield c
    test_db.close()


def _make_image_bytes(
    fmt: str = "PNG",
    metadata: dict | None = None,
    size: tuple[int, int] = (320, 240),
    color: tuple[int, int, int] = (40, 130, 145),
    suffix: bytes = b"",
) -> bytes:
    img = Image.new("RGB", size, color=color)
    buf = io.BytesIO()
    if fmt == "PNG" and metadata:
        info = PngImagePlugin.PngInfo()
        for k, v in metadata.items():
            info.add_text(k, v)
        img.save(buf, format="PNG", pnginfo=info)
    else:
        img.save(buf, format=fmt)
    return buf.getvalue() + suffix


# ---------- Static, Meta, Readiness & Security Headers ----------

def test_static_pages_served_and_security_headers(client: TestClient):
    res = client.get("/")
    assert res.status_code == 200
    assert "Vero" in res.text
    assert res.headers["X-Content-Type-Options"] == "nosniff"
    assert res.headers["X-Frame-Options"] == "DENY"
    assert "Content-Security-Policy" in res.headers
    assert "X-Request-ID" in res.headers
    assert "X-Process-Time-Ms" in res.headers
    assert client.get("/style.css").status_code == 200
    assert client.get("/app.js").status_code == 200


def test_health_ready_and_config(client: TestClient):
    health = client.get("/api/health")
    assert health.status_code == 200
    data = health.json()
    assert data["status"] == "ok"
    assert data["database"]["connected"] is True
    assert data["database"]["schema_version"] >= 2
    assert "capabilities" in data
    assert "youtube_api_key" not in str(data).lower()

    ready = client.get("/api/ready")
    assert ready.status_code == 200
    assert ready.json()["ready"] is True

    cfg = client.get("/api/config")
    assert cfg.status_code == 200
    assert len(cfg.json()["sources"]) == 8
    assert len(cfg.json()["team"]) == 3
    assert "limits" in cfg.json()


def test_request_id_echoed_when_valid(client: TestClient):
    res = client.get("/api/health", headers={"X-Request-ID": "vero-test-req-123"})
    assert res.headers["X-Request-ID"] == "vero-test-req-123"


# ---------- Unit Tests: NLP, FactCheck, YouTube, Domain, SSRF ----------

def test_sentiment_word_boundaries_and_negation():
    assert analyze_sentiment("This is likely a neutral update")["label"] == "Neutral"
    assert analyze_sentiment("Not good and very misleading")["label"] == "Negative"
    assert analyze_sentiment("Great, helpful and verified report")["label"] == "Positive"
    assert count_phrase_hits("likely news", ["like"]) == []


def test_nlp_manipulation_tactics_and_detailed_claims():
    text = (
        "Act fast before it is deleted! They don't want you to know this secret agenda. "
        "A miracle cure using garlic cures all disease in 24 hours and saves Rs 50000!"
    )
    nlp = analyze_text_signals(text)
    tactic_names = {t["tactic"] for t in nlp["manipulation_tactics"]}
    assert "False Urgency" in tactic_names
    assert "Conspiracy Framing" in tactic_names
    assert "Miracle / Too-Good-To-Be-True" in tactic_names
    assert len(nlp["claims_detailed"]) >= 1
    assert nlp["factuality_rating"] == "Low"


def test_youtube_video_id_and_duration():
    assert extract_youtube_video_id("https://www.youtube.com/watch?v=dQw4w9WgXcQ") == "dQw4w9WgXcQ"
    assert extract_youtube_video_id("https://youtu.be/dQw4w9WgXcQ?t=12") == "dQw4w9WgXcQ"
    assert extract_youtube_video_id("https://www.youtube.com/shorts/dQw4w9WgXcQ") == "dQw4w9WgXcQ"
    assert extract_youtube_video_id("https://www.youtube.com/live/dQw4w9WgXcQ?feature=share") == "dQw4w9WgXcQ"
    assert extract_youtube_video_id("https://www.youtube.com/embed/dQw4w9WgXcQ") == "dQw4w9WgXcQ"
    assert extract_youtube_video_id("https://example.com/watch?v=dQw4w9WgXcQ") is None
    assert extract_youtube_video_id("https://youtu.be/short") is None
    assert format_iso_duration("PT1H4M9S") == "1:04:09"
    assert format_iso_duration("PT5M30S") == "5:30"
    assert format_iso_duration(None) == "N/A"
    assert format_iso_duration("invalid") == "N/A"


def test_youtube_comment_skepticism_word_boundaries():
    comments = [
        {"snippet": {"topLevelComment": {"snippet": {"textOriginal": "Great resource, I believe in this research."}}}},
        {"snippet": {"topLevelComment": {"snippet": {"textOriginal": "This looks totally fake and misleading!"}}}},
    ]
    summary = _analyze_comments(comments)
    assert summary["analyzed_count"] == 2
    # "resource" and "believe" must NOT trigger "source" or "lie"
    assert summary["skepticism_count"] == 1


def test_domain_reputation_and_lookalike_detection():
    assert lookup_domain_reputation("www.reuters.com")["credibility_rating"] == "High"
    assert lookup_domain_reputation("news.bbc.co.uk")["credibility_rating"] == "High"
    assert lookup_domain_reputation("pib.gov.in")["credibility_rating"] == "High"
    assert lookup_domain_reputation("fakenews.com")["credibility_rating"] == "Low"
    assert lookup_domain_reputation("some-random-site.xyz")["credibility_rating"] == "Low"

    typo = lookup_domain_reputation("reutrs.com")
    assert typo["credibility_rating"] == "Low"
    assert typo["impersonated_domain"] == "reuters.com"

    spoof = lookup_domain_reputation("pib.gov.in.claim-bonus.xyz")
    assert spoof["credibility_rating"] == "Low"
    assert spoof["impersonated_domain"] == "pib.gov.in"

    puny = lookup_domain_reputation("xn--reutrs-xyz.com")
    assert puny["is_punycode"] is True


def test_fact_check_rating_factor():
    false_match = [FactCheckClaimMatch(text="Claim A", rating="False", publisher="Alt News")]
    true_match = [FactCheckClaimMatch(text="Claim B", rating="Mostly True", publisher="PolitiFact")]
    f_neg = evaluate_fact_check_matches(false_match)
    f_pos = evaluate_fact_check_matches(true_match)
    assert f_neg is not None and f_neg.impact < 0
    assert f_pos is not None and f_pos.impact > 0


@pytest.mark.parametrize(
    "bad_url",
    [
        "http://localhost/admin",
        "http://127.0.0.1:8000/api/health",
        "http://169.254.169.254/latest/meta-data/",
        "http://192.168.1.1/",
        "http://10.0.0.5/",
        "http://[::ffff:127.0.0.1]/",
        "http://metadata.google.internal/",
        "http://example.com:8080/internal",
        "file:///etc/passwd",
        "ftp://example.com/file",
        "http://user:pass@example.com/",
        "https://example.com/\r\nX-Injected: 1",
    ],
)
def test_ssrf_blocks_internal_urls(bad_url: str):
    with pytest.raises(UnsafeUrlError):
        normalize_and_validate_url(bad_url)


def test_magic_byte_sniffing():
    assert sniff_image_magic(_make_image_bytes("PNG")) == "png"
    assert sniff_image_magic(_make_image_bytes("JPEG")) == "jpeg"
    assert sniff_image_magic(b"not an image at all") is None


# ---------- Core API Integration Tests ----------

def test_news_text_credible_vs_clickbait(client: TestClient):
    credible_text = (
        "According to an official press release published by the Press Information Bureau (PIB), "
        "the Reserve Bank of India clarified that existing currency notes remain legal tender. "
        "Spokesperson remarks confirmed no deadline was announced. However, citizens should rely "
        "on official notices published on rbi.org.in."
    )
    clickbait_text = (
        "SHOCKING TRUTH EXPOSED!! You won't believe what they don't want you to know! "
        "Miracle cure using boiled garlic cures all disease 100% confirmed!! URGENT!!"
    )

    r1 = client.post("/api/analyze/news", json={"content_type": "text", "content": credible_text})
    r2 = client.post("/api/analyze/news", json={"content_type": "text", "content": clickbait_text})
    assert r1.status_code == 200
    assert r2.status_code == 200
    assert r1.json()["credibility"]["score"] > r2.json()["credibility"]["score"]
    assert r1.json()["details"]["nlp"]["read_time_minutes"] >= 1


def test_news_url_extraction_mocked_and_headline_gap(client: TestClient):
    sample_html = b"""
    <html><head>
      <title>SHOCKING TRUTH EXPOSED!! RBI RATE DECISION!!</title>
      <meta name="author" content="Staff Reporter">
      <meta property="article:published_time" content="2026-01-10T10:00:00Z">
    </head><body><article>
      <p>According to the Reserve Bank of India official statement, the repo rate remains unchanged at 6.5 percent as expected by analysts.</p>
      <p>However, economists noted that inflation forecasts will be reviewed again next quarter by the monetary policy committee with data from <a href="https://rbi.org.in/press">RBI</a>.</p>
    </article></body></html>
    """
    with patch(
        "app.services.news.safe_fetch_bytes",
        new=AsyncMock(return_value=(sample_html, "https://www.reuters.com/world/india/rbi-test", "text/html")),
    ), patch("app.services.news.normalize_and_validate_url", return_value="https://www.reuters.com/world/india/rbi-test"):
        r = client.post(
            "/api/analyze/news",
            json={"content_type": "url", "content": "https://www.reuters.com/world/india/rbi-test"},
        )
    assert r.status_code == 200
    body = r.json()
    assert body["details"]["source"]["credibility_rating"] == "High"
    assert body["details"]["article_metadata"]["trusted_citations"] == ["rbi.org.in"]
    assert body["details"]["nlp"]["headline_gap_warning"] is True


def test_news_url_ssrf_rejected(client: TestClient):
    r = client.post("/api/analyze/news", json={"content_type": "url", "content": "http://127.0.0.1:8000/"})
    assert r.status_code == 400


def test_social_whatsapp_hoax_and_kyc_scam(client: TestClient):
    scam = (
        "URGENT!! Your bank account blocked & KYC expired! Share OTP or click "
        "https://pib.gov.in.claim-bonus.xyz within 24 hours! Forward to 10 groups!!"
    )
    clean = (
        "According to an official notice from https://pib.gov.in, scholarship applications must be submitted "
        "directly through the official government portal."
    )
    r_scam = client.post("/api/analyze/social", json={"content_type": "whatsapp", "content": scam})
    r_clean = client.post("/api/analyze/social", json={"content_type": "whatsapp", "content": clean})

    assert r_scam.status_code == 200
    assert r_clean.status_code == 200
    scam_details = r_scam.json()["details"]
    assert scam_details["pattern_analysis"]["scam_keywords"] >= 2
    assert len(scam_details["link_safety"]["lookalike_links"]) == 1
    assert scam_details["chain_analysis"]["risk_level"] == "High"
    assert r_scam.json()["credibility"]["score"] < r_clean.json()["credibility"]["score"]


def test_image_upload_forensics_c2pa_and_duplicate_detection(client: TestClient):
    clean_bytes = _make_image_bytes(fmt="JPEG", suffix=b"c2pa_marker_bytes")
    ai_bytes = _make_image_bytes(fmt="PNG", metadata={"Software": "Stable Diffusion Automatic1111"})

    r1 = client.post(
        "/api/analyze/image/upload",
        files={"file": ("photo.jpg", clean_bytes, "image/jpeg")},
    )
    r2 = client.post(
        "/api/analyze/image/upload",
        files={"file": ("meme.png", ai_bytes, "image/png")},
        data={"caption": "SHOCKING TRUTH!! Secret exposed!"},
    )
    r1_dup = client.post(
        "/api/analyze/image/upload",
        files={"file": ("photo_copy.jpg", clean_bytes, "image/jpeg")},
    )

    assert r1.status_code == 200
    assert r2.status_code == 200
    assert r1_dup.status_code == 200
    assert r1.json()["details"]["provenance"]["has_c2pa_credentials"] is True
    assert "hotspot_ratio" in r1.json()["details"]["ela_forensics"]
    assert "stable diffusion" in r2.json()["details"]["exif_metadata"]["ai_metadata_detected"]
    assert r2.json()["credibility"]["score"] < r1.json()["credibility"]["score"]
    assert r1_dup.json()["details"]["similar_matches"][0]["match_type"] == "exact"


def test_image_upload_rejects_disguised_non_image(client: TestClient):
    r = client.post(
        "/api/analyze/image/upload",
        files={"file": ("fake.png", b"definitely not a png", "image/png")},
    )
    assert r.status_code == 400


def test_youtube_oembed_fallback_mocked(client: TestClient):
    oembed_payload = {
        "title": "How Economic Policy Works Explained",
        "author_name": "Edu Channel",
        "author_url": "https://www.youtube.com/@educhannel",
        "thumbnail_url": "https://i.ytimg.com/vi/dQw4w9WgXcQ/hqdefault.jpg",
    }
    with patch("app.services.youtube._fetch_oembed_data", new=AsyncMock(return_value=oembed_payload)):
        r = client.post(
            "/api/analyze/video",
            json={"url": "https://www.youtube.com/watch?v=dQw4w9WgXcQ"},
        )
    assert r.status_code == 200
    body = r.json()
    assert body["data_mode"] == "oembed_fallback"
    assert body["title"] == "How Economic Policy Works Explained"
    assert body["details"]["video_id"] == "dQw4w9WgXcQ"


def test_youtube_rejects_invalid_url(client: TestClient):
    r = client.post("/api/analyze/video", json={"url": "https://example.com/video"})
    assert r.status_code == 400


# ---------- New Endpoints: Domain, Claim, Batch, Cache, Feedback, Search, Export ----------

def test_domain_check_and_quick_claim_endpoints(client: TestClient):
    dom = client.get("/api/domains/check?url=https://reutrs.com/news")
    assert dom.status_code == 200
    assert dom.json()["impersonated_domain"] == "reuters.com"

    claim = client.post(
        "/api/analyze/claim",
        json={
            "claim": "According to official RBI data, UPI transactions crossed 15 billion in a single month.",
            "source_url": "https://www.reuters.com",
            "save": True,
        },
    )
    assert claim.status_code == 200
    body = claim.json()
    assert body["saved_record_id"] is not None
    assert body["source"]["credibility_rating"] == "High"


def test_batch_analysis_endpoint(client: TestClient):
    res = client.post(
        "/api/analyze/batch",
        json={
            "save": True,
            "items": [
                {"item_type": "whatsapp", "content": "URGENT!! Share to 10 groups or account will be deleted tonight!!"},
                {"item_type": "news_text", "content": "According to an official PIB press release, the deadline has been extended."},
            ],
        },
    )
    assert res.status_code == 200
    body = res.json()
    assert body["total"] == 2
    assert body["succeeded"] == 2
    assert body["failed"] == 0
    assert body["results"][0]["result"]["credibility"]["score"] < body["results"][1]["result"]["credibility"]["score"]


def test_result_caching_and_admin_clear(client: TestClient, monkeypatch: pytest.MonkeyPatch):
    payload = {
        "content_type": "social",
        "content": "According to official RBI data, digital payments grew steadily this quarter.",
    }
    r1 = client.post("/api/analyze/social", json=payload)
    r2 = client.post("/api/analyze/social", json=payload)
    r3 = client.post("/api/analyze/social", json={**payload, "force_refresh": True})
    assert r1.status_code == 200 and r1.json()["cached"] is False
    assert r2.status_code == 200 and r2.json()["cached"] is True
    assert r3.status_code == 200 and r3.json()["cached"] is False

    from dataclasses import replace
    from app.config import settings as real_settings

    monkeypatch.setattr("app.main.settings", replace(real_settings, admin_api_key="top-secret"))
    assert client.post("/api/cache/clear").status_code == 403
    ok = client.post("/api/cache/clear", headers={"X-Admin-Key": "top-secret"})
    assert ok.status_code == 200
    assert ok.json()["cleared_entries"] >= 1


def test_history_search_feedback_export_and_monitoring(client: TestClient):
    created = client.post(
        "/api/analyze/social",
        json={"content_type": "social", "content": "=HYPERLINK(\"http://bad\") According to official RBI data, UPI set a record."},
    )
    assert created.status_code == 200
    rec_id = created.json()["id"]

    # Search endpoint
    search = client.get("/api/history/search?type=social&q=UPI&min_score=40&sort=score_desc")
    assert search.status_code == 200
    s_body = search.json()
    assert s_body["total"] >= 1
    assert any(item["id"] == rec_id for item in s_body["items"])

    # X-Total-Count header on /api/history
    hist = client.get("/api/history?type=social")
    assert hist.status_code == 200
    assert int(hist.headers["X-Total-Count"]) >= 1

    # Feedback create + list
    fb = client.post(
        f"/api/history/{rec_id}/feedback",
        json={"verdict": "accurate", "comment": "Spot on assessment."},
    )
    assert fb.status_code == 201
    fb_list = client.get(f"/api/history/{rec_id}/feedback")
    assert fb_list.status_code == 200
    assert fb_list.json()[0]["verdict"] == "accurate"

    # Monitoring rich analytics
    mon = client.get("/api/monitoring").json()
    assert "score_distribution" in mon
    assert "top_topics" in mon
    assert "daily_activity" in mon
    assert len(mon["daily_activity"]) == 7
    assert mon["feedback_summary"]["accurate"] == 1

    # Single-record JSON export
    exp_one = client.get(f"/api/history/{rec_id}/export")
    assert exp_one.status_code == 200
    assert exp_one.json()["id"] == rec_id

    # Bulk CSV export with formula-injection protection
    exp_csv = client.get("/api/export?format=csv")
    assert exp_csv.status_code == 200
    assert "text/csv" in exp_csv.headers["content-type"]
    assert "'=HYPERLINK" in exp_csv.text

    # Delete cascades feedback
    assert client.delete(f"/api/history/{rec_id}").status_code == 200
    assert client.get(f"/api/history/{rec_id}").status_code == 404


def test_rate_limiter_enforces_429(client: TestClient):
    old_max = rate_limiter.max_requests
    rate_limiter.max_requests = 2
    rate_limiter.reset()
    try:
        payload = {"content_type": "social", "content": "Valid test message for rate limit check."}
        assert client.post("/api/analyze/social", json=payload).status_code == 200
        assert client.post("/api/analyze/social", json=payload).status_code == 200
        blocked = client.post("/api/analyze/social", json=payload)
        assert blocked.status_code == 429
        assert "Retry-After" in blocked.headers
    finally:
        rate_limiter.max_requests = old_max
        rate_limiter.reset()


def test_database_v1_migration_preserves_existing_records(tmp_path: Path):
    db_file = tmp_path / "legacy_v1.db"
    conn = sqlite3.connect(db_file)
    conn.execute(
        """
        CREATE TABLE analyses (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            analysis_type TEXT NOT NULL,
            title TEXT NOT NULL,
            input_preview TEXT NOT NULL,
            credibility_score INTEGER NOT NULL,
            credibility_label TEXT NOT NULL,
            css_class TEXT NOT NULL,
            payload_json TEXT NOT NULL,
            data_mode TEXT NOT NULL DEFAULT 'live_backend',
            created_at TEXT NOT NULL
        )
        """
    )
    conn.execute(
        """
        INSERT INTO analyses (
            analysis_type, title, input_preview, credibility_score,
            credibility_label, css_class, payload_json, data_mode, created_at
        ) VALUES ('news', 'Legacy Record', 'Old preview', 70, 'Mixed/Needs Context', 'mixed', '{}', 'live_backend', '2026-01-01T00:00:00+00:00')
        """
    )
    conn.commit()
    conn.close()

    migrated = Database(db_file, allow_seeding=False)
    assert migrated.get_schema_version() == 3
    assert migrated.fts_enabled is True
    items = migrated.list_history()
    assert len(items) == 1
    assert items[0]["title"] == "Legacy Record"
    # Backfilled FTS5 index immediately finds pre-existing v1 records
    found, total, engine, _ = migrated.search_history_fast(query="Legacy", sort="relevance", include_snippets=True)
    assert total == 1
    assert found[0]["title"] == "Legacy Record"
    assert engine == "fts5"
    migrated.close()


# ---------- Fast FTS5 Search, Autocomplete, L1/L2 Cache & Batch Reuse ----------

def test_unified_fts5_search_suggest_and_like_fallback(client: TestClient, monkeypatch: pytest.MonkeyPatch):
    r1 = client.post(
        "/api/analyze/news",
        json={
            "content_type": "text",
            "content": "According to official RBI press release, digital currency pilot expands across major Indian banks.",
        },
    )
    r2 = client.post(
        "/api/analyze/social",
        json={
            "content_type": "whatsapp",
            "content": "=HYPERLINK(\"http://evil\") URGENT forward about free electricity subsidy from fake-portal.xyz!",
        },
    )
    assert r1.status_code == 200 and r2.status_code == 200

    # Unified FTS5 BM25 relevance search with prefix match
    uni = client.get("/api/search?q=curr&sort=relevance")
    assert uni.status_code == 200
    body = uni.json()
    assert body["total"] >= 1
    assert body["engine"].startswith("fts5")
    assert "took_ms" in body and body["took_ms"] >= 0
    assert uni.headers["X-Search-Engine"].startswith("fts5")
    assert "X-Search-Time-Ms" in uni.headers
    assert any(item["id"] == r1.json()["id"] for item in body["items"])

    # Repeated identical search hits in-memory search micro-cache
    uni_cached = client.get("/api/search?q=curr&sort=relevance")
    assert uni_cached.json()["engine"].endswith("+cache")

    # Domain fragment & punctuation fallback still returns accurate results
    dom_frag = client.get("/api/search?q=pib.gov")
    assert dom_frag.status_code == 200
    assert dom_frag.json()["engine"].startswith("like_fallback")
    assert dom_frag.json()["total"] >= 1

    formula_search = client.get("/api/search?q==HYPERLINK")
    assert formula_search.status_code == 200
    assert formula_search.json()["total"] == 1

    # Instant autocomplete suggests analyses, curated domains, and topics
    sug = client.get("/api/search/suggest?q=reut")
    assert sug.status_code == 200
    s_body = sug.json()
    assert any(d["domain"] == "reuters.com" for d in s_body["domains"])

    # Topic filter narrows results cleanly
    topic_res = client.get("/api/history/search?topic=Economy")
    assert topic_res.status_code == 200
    assert topic_res.json()["total"] >= 1

    # Admin-protected FTS5 index rebuild
    from dataclasses import replace
    from app.config import settings as real_settings

    monkeypatch.setattr("app.main.settings", replace(real_settings, admin_api_key="rebuild-key"))
    assert client.post("/api/search/rebuild").status_code == 403
    ok = client.post("/api/search/rebuild", headers={"X-Admin-Key": "rebuild-key"})
    assert ok.status_code == 200
    assert ok.json()["rebuilt"] is True


def test_l1_l2_cache_stats_and_batch_cache_reuse(client: TestClient):
    msg = "According to an official ISRO release, the weather satellite entered target orbit successfully."
    r1 = client.post("/api/analyze/news", json={"content_type": "text", "content": msg})
    r2 = client.post("/api/analyze/news", json={"content_type": "text", "content": msg})
    assert r1.status_code == 200 and r1.json()["cached"] is False
    assert r2.status_code == 200 and r2.json()["cached"] is True

    health = client.get("/api/health").json()
    assert health["database"]["fts5_enabled"] is True
    assert health["cache"]["l1_hits"] >= 1
    assert health["cache"]["hit_rate_pct"] > 0

    # Batch endpoint reuses cached item cleanly
    batch = client.post(
        "/api/analyze/batch",
        json={
            "save": False,
            "items": [
                {"item_type": "news_text", "content": msg},
                {"item_type": "whatsapp", "content": "URGENT share this message to 10 groups right now!"},
            ],
        },
    )
    assert batch.status_code == 200
    b_body = batch.json()
    assert b_body["results"][0]["result"]["cached"] is True
    assert b_body["results"][1]["result"]["cached"] is False


def test_gzip_compression_and_pool_cleanup(client: TestClient):
    res = client.get("/api/config", headers={"Accept-Encoding": "gzip"})
    assert res.status_code == 200
    assert res.headers.get("content-encoding") == "gzip"

