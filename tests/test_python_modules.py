"""Unit and API tests for Vero v2.2 pure-Python modules, reporting, and CLI."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.cli import main as cli_main
from app.database import Database
from app.main import app, rate_limiter
from app.services.domain_intel import inspect_domain_structure, shannon_entropy
from app.services.readability import analyze_readability, count_syllables, extractive_summary
from app.services.reporting import render_html_report, render_markdown_report, render_text_report
from app.services.similarity import compare_texts, cosine_tfidf_similarity, jaccard_similarity, simhash64, simhash_distance


@pytest.fixture()
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    test_db = Database(tmp_path / "test_py_modules.db")
    monkeypatch.setattr("app.main.db", test_db)
    rate_limiter.reset()
    with TestClient(app) as c:
        yield c
    test_db.close()


# ---------- Readability & Summarization ----------

def test_syllable_estimator_and_readability_metrics():
    assert count_syllables("cat") == 1
    assert count_syllables("report") == 2
    assert count_syllables("verification") >= 4

    sample = (
        "Official data published by the Reserve Bank confirms inflation eased to 4.2 percent. "
        "Economists noted that interest rates remained steady throughout the quarter. "
        "Independent analysts recommended reviewing primary monetary policy releases directly."
    )
    metrics = analyze_readability(sample)
    assert metrics["word_count"] > 20
    assert metrics["sentence_count"] == 3
    assert 0.0 <= metrics["flesch_reading_ease"] <= 100.0
    assert metrics["flesch_kincaid_grade"] >= 0.0
    assert metrics["gunning_fog_index"] >= 0.0

    summary = extractive_summary(sample, max_sentences=2)
    assert len(summary) == 2


def test_readability_empty_text():
    empty = analyze_readability("")
    assert empty["word_count"] == 0
    assert empty["reading_level"] == "N/A"


# ---------- Similarity & SimHash ----------

def test_similarity_detects_recycled_and_distinct_texts():
    a = "URGENT forward this message to 10 groups or your WhatsApp account will be deleted tonight!"
    b = "URGENT share this message to 10 groups or your WhatsApp account will be deleted tonight!"
    c = "The Indian Space Research Organisation launched a weather observation satellite from Sriharikota."

    same = compare_texts(a, b)
    diff = compare_texts(a, c)
    assert same["combined_score"] > diff["combined_score"]
    assert same["combined_score"] >= 0.5
    assert diff["verdict"] == "Distinct Content"
    assert cosine_tfidf_similarity(a, a) == pytest.approx(1.0, abs=0.01)
    assert jaccard_similarity(a, a) == 1.0
    assert simhash_distance(simhash64(a), simhash64(a)) == 0


# ---------- Domain Intelligence ----------

def test_domain_entropy_and_structure_risk():
    assert shannon_entropy("aaaa") == 0.0
    assert shannon_entropy("a1b2c3d4e5f6") > 3.0

    clean = inspect_domain_structure("https://www.thehindu.com/news")
    bad = inspect_domain_structure("https://a1b2c3d4e5f6g7h8.free.bonus.kyc.claim9999.xyz")
    assert clean["structural_risk"] == "Low"
    assert bad["structural_risk"] == "High"
    assert bad["subdomain_depth"] >= 3
    assert len(bad["suspicious_keywords"]) >= 3


# ---------- Report Generator (XSS safety) ----------

def test_report_renderers_and_html_xss_escape():
    record = {
        "id": 42,
        "analysis_type": "news",
        "title": "Test <script>alert(1)</script>",
        "input_preview": "Preview <img src=x onerror=alert(1)>",
        "credibility": {
            "score": 82,
            "label": "Likely True",
            "summary": "Looks credible.",
            "factors": [{"name": "Source", "status": "positive", "impact": 20, "description": "Trusted outlet."}],
        },
        "recommendations": ["Cross-check claims."],
        "educational_tips": ["Check dates."],
        "fact_check_links": [{"name": "Snopes", "search_url": "https://www.snopes.com/?s=test", "type": "General"}],
        "data_mode": "live_backend",
        "created_at": "2026-12-29T12:00:00+00:00",
    }
    md = render_markdown_report(record)
    txt = render_text_report(record)
    html_out = render_html_report(record)

    assert "# Vero Verification Report #42" in md
    assert "VERO VERIFICATION REPORT #42" in txt
    assert "<script>" not in html_out
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in html_out


# ---------- CLI Commands ----------

def test_cli_compare_domain_and_readability(capsys):
    rc1 = cli_main(["check-domain", "reutrs.com"])
    assert rc1 == 0
    out1 = json.loads(capsys.readouterr().out)
    assert out1["impersonated_domain"] == "reuters.com"
    assert "structure" in out1

    rc2 = cli_main(["compare", "Forward to 10 groups tonight", "Share to 10 groups tonight"])
    assert rc2 == 0
    out2 = json.loads(capsys.readouterr().out)
    assert "combined_score" in out2

    rc3 = cli_main(["readability", "Official notices confirm the deadline was extended by two weeks. Citizens should verify updates online."])
    assert rc3 == 0
    out3 = json.loads(capsys.readouterr().out)
    assert "flesch_reading_ease" in out3
    assert len(out3["extractive_summary"]) >= 1


# ---------- New v2.2 API Endpoints ----------

def test_api_similarity_readability_and_reports(client: TestClient):
    sim = client.post(
        "/api/analyze/similarity",
        json={
            "text_a": "Share this forward with 10 groups before midnight or your account closes.",
            "text_b": "Send this forward with 10 groups before midnight or your account closes.",
        },
    )
    assert sim.status_code == 200
    assert sim.json()["combined_score"] >= 0.5

    read = client.post(
        "/api/analyze/readability",
        json={
            "text": "The Press Information Bureau issued an official clarification today. Citizens should rely on official government portals rather than unverified forwards.",
            "max_summary_sentences": 1,
        },
    )
    assert read.status_code == 200
    assert len(read.json()["extractive_summary"]) == 1

    created = client.post(
        "/api/analyze/news",
        json={
            "content_type": "text",
            "content": "According to an official PIB press release, no deadline change was announced. Officials clarified the policy remains unchanged.",
        },
    )
    assert created.status_code == 200
    rec_id = created.json()["id"]
    assert "readability" in created.json()["details"]["nlp"]
    assert "extractive_summary" in created.json()["details"]["nlp"]

    md_res = client.get(f"/api/history/{rec_id}/report?format=md")
    txt_res = client.get(f"/api/history/{rec_id}/report?format=txt")
    html_res = client.get(f"/api/history/{rec_id}/report?format=html")
    assert md_res.status_code == 200 and "# Vero Verification Report" in md_res.text
    assert txt_res.status_code == 200 and "VERO VERIFICATION REPORT" in txt_res.text
    assert html_res.status_code == 200 and "<!DOCTYPE html>" in html_res.text


def test_static_theme_assets_and_cream_grey_report(client: TestClient):
    css_res = client.get("/static/fairytale.css")
    js_res = client.get("/static/fairytale.js")
    assert css_res.status_code == 200
    assert js_res.status_code == 200
    assert "#f6f2ea" in css_res.text

    sample = {
        "id": 99,
        "analysis_type": "news",
        "title": "Cream Theme Report",
        "input_preview": "Clean verification summary.",
        "credibility": {"score": 84, "label": "Likely True", "summary": "Credible.", "factors": []},
        "recommendations": [],
        "educational_tips": [],
        "fact_check_links": [],
        "data_mode": "live_backend",
        "created_at": "2027-01-01T00:00:00+00:00",
    }
    html_out = render_html_report(sample)
    assert "#f6f2ea" in html_out
    assert "#fffdf8" in html_out
