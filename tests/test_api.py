"""Comprehensive test suite for Vero Python FastAPI backend."""

from __future__ import annotations

import io
from pathlib import Path
from unittest.mock import AsyncMock, patch

import pytest
from fastapi.testclient import TestClient
from PIL import Image, PngImagePlugin

from app.database import Database
from app.main import app
from app.services.factcheck import lookup_domain_reputation
from app.services.security import UnsafeUrlError, normalize_and_validate_url
from app.services.text_nlp import analyze_sentiment, count_phrase_hits
from app.services.youtube import extract_youtube_video_id, format_iso_duration


@pytest.fixture()
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """TestClient backed by an isolated temporary SQLite database."""
    test_db = Database(tmp_path / "test_vero.db")
    monkeypatch.setattr("app.main.db", test_db)
    with TestClient(app) as c:
        yield c


def _make_image_bytes(fmt: str = "PNG", metadata: dict | None = None, size=(320, 240)) -> bytes:
    img = Image.new("RGB", size, color=(40, 130, 145))
    buf = io.BytesIO()
    if fmt == "PNG" and metadata:
        info = PngImagePlugin.PngInfo()
        for k, v in metadata.items():
            info.add_text(k, v)
        img.save(buf, format="PNG", pnginfo=info)
    else:
        img.save(buf, format=fmt)
    return buf.getvalue()


# ---------- Static & Meta Endpoints ----------

def test_static_pages_served(client: TestClient):
    assert client.get("/").status_code == 200
    assert "Vero" in client.get("/").text
    assert client.get("/style.css").status_code == 200
    assert client.get("/app.js").status_code == 200


def test_health_and_config(client: TestClient):
    health = client.get("/api/health")
    assert health.status_code == 200
    data = health.json()
    assert data["status"] == "ok"
    assert "capabilities" in data
    # Ensure no secret values are exposed
    assert "youtube_api_key" not in str(data).lower()

    cfg = client.get("/api/config")
    assert cfg.status_code == 200
    assert len(cfg.json()["sources"]) == 8
    assert len(cfg.json()["team"]) == 3


# ---------- Unit Tests: NLP, YouTube, Domain, SSRF ----------

def test_sentiment_word_boundaries_and_negation():
    assert analyze_sentiment("This is likely a neutral update")["label"] == "Neutral"
    assert analyze_sentiment("Not good and very misleading")["label"] == "Negative"
    assert analyze_sentiment("Great, helpful and verified report")["label"] == "Positive"
    assert count_phrase_hits("likely news", ["like"]) == []


def test_youtube_video_id_extraction():
    assert extract_youtube_video_id("https://www.youtube.com/watch?v=dQw4w9WgXcQ") == "dQw4w9WgXcQ"
    assert extract_youtube_video_id("https://youtu.be/dQw4w9WgXcQ?t=12") == "dQw4w9WgXcQ"
    assert extract_youtube_video_id("https://www.youtube.com/shorts/dQw4w9WgXcQ") == "dQw4w9WgXcQ"
    assert extract_youtube_video_id("https://www.youtube.com/live/dQw4w9WgXcQ?feature=share") == "dQw4w9WgXcQ"
    assert extract_youtube_video_id("https://www.youtube.com/embed/dQw4w9WgXcQ") == "dQw4w9WgXcQ"
    assert extract_youtube_video_id("https://example.com/watch?v=dQw4w9WgXcQ") is None
    assert extract_youtube_video_id("https://youtu.be/short") is None


def test_iso_duration_formatting():
    assert format_iso_duration("PT1H4M9S") == "1:04:09"
    assert format_iso_duration("PT5M30S") == "5:30"
    assert format_iso_duration(None) == "N/A"
    assert format_iso_duration("invalid") == "N/A"


def test_domain_reputation():
    assert lookup_domain_reputation("www.reuters.com")["credibility_rating"] == "High"
    assert lookup_domain_reputation("news.bbc.co.uk")["credibility_rating"] == "High"
    assert lookup_domain_reputation("pib.gov.in")["credibility_rating"] == "High"
    assert lookup_domain_reputation("fakenews.com")["credibility_rating"] == "Low"
    assert lookup_domain_reputation("some-random-site.xyz")["credibility_rating"] == "Low"


@pytest.mark.parametrize(
    "bad_url",
    [
        "http://localhost/admin",
        "http://127.0.0.1:8000/api/health",
        "http://169.254.169.254/latest/meta-data/",
        "http://192.168.1.1/",
        "http://10.0.0.5/",
        "file:///etc/passwd",
        "ftp://example.com/file",
        "http://user:pass@example.com/",
    ],
)
def test_ssrf_blocks_internal_urls(bad_url: str):
    with pytest.raises(UnsafeUrlError):
        normalize_and_validate_url(bad_url)


# ---------- API Integration Tests ----------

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
    assert r1.json()["id"] != r2.json()["id"]


def test_news_url_ssrf_rejected(client: TestClient):
    r = client.post("/api/analyze/news", json={"content_type": "url", "content": "http://127.0.0.1:8000/"})
    assert r.status_code == 400


def test_news_url_extraction_mocked(client: TestClient):
    sample_html = b"""
    <html><head>
      <title>RBI Monetary Policy Statement</title>
      <meta name="author" content="Staff Reporter">
      <meta property="article:published_time" content="2026-01-10T10:00:00Z">
    </head><body><article>
      <p>According to the Reserve Bank of India official statement, the repo rate remains unchanged at 6.5 percent.</p>
      <p>However, economists noted that inflation forecasts will be reviewed again next quarter by the committee.</p>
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
    assert body["title"] == "RBI Monetary Policy Statement"
    assert body["details"]["source"]["credibility_rating"] == "High"
    assert body["credibility"]["score"] >= 75


def test_social_whatsapp_hoax_vs_clean(client: TestClient):
    hoax = (
        "URGENT ALERT!! Forward this message to 10 groups or your WhatsApp account will be deleted tonight! "
        "Claim free recharge at https://bit.ly/free-bonus-claim share karo jaldi!!"
    )
    clean = (
        "According to an official notice from https://pib.gov.in, scholarship applications must be submitted "
        "directly through the official government portal."
    )
    r_hoax = client.post("/api/analyze/social", json={"content_type": "whatsapp", "content": hoax})
    r_clean = client.post("/api/analyze/social", json={"content_type": "whatsapp", "content": clean})

    assert r_hoax.status_code == 200
    assert r_clean.status_code == 200
    assert r_hoax.json()["details"]["chain_analysis"]["is_chain_message"] is True
    assert r_hoax.json()["details"]["chain_analysis"]["risk_level"] == "High"
    assert r_hoax.json()["credibility"]["score"] < r_clean.json()["credibility"]["score"]


def test_image_upload_forensics_and_ai_flag(client: TestClient):
    clean_bytes = _make_image_bytes(fmt="JPEG")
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
    assert r1.status_code == 200
    assert r2.status_code == 200
    assert r1.json()["details"]["file_info"]["perceptual_dhash"]
    assert "stable diffusion" in r2.json()["details"]["exif_metadata"]["ai_metadata_detected"]
    assert r2.json()["credibility"]["score"] < r1.json()["credibility"]["score"]


def test_image_upload_rejects_non_image(client: TestClient):
    r = client.post(
        "/api/analyze/image/upload",
        files={"file": ("notes.txt", b"hello world", "text/plain")},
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


def test_history_crud_and_monitoring(client: TestClient):
    mon_before = client.get("/api/monitoring").json()
    created = client.post(
        "/api/analyze/social",
        json={"content_type": "social", "content": "According to official RBI data, UPI transactions reached a new monthly record."},
    )
    assert created.status_code == 200
    rec_id = created.json()["id"]

    mon_after = client.get("/api/monitoring").json()
    assert mon_after["total_analyses"] == mon_before["total_analyses"] + 1

    fetched = client.get(f"/api/history/{rec_id}")
    assert fetched.status_code == 200
    assert fetched.json()["id"] == rec_id

    filtered = client.get("/api/history?type=social").json()
    assert any(item["id"] == rec_id for item in filtered)

    deleted = client.delete(f"/api/history/{rec_id}")
    assert deleted.status_code == 200
    assert client.get(f"/api/history/{rec_id}").status_code == 404
