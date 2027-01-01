"""FastAPI application entrypoint for Vero Misinformation Detection Platform."""

from __future__ import annotations

import asyncio
import csv
import hashlib
import hmac
import io
import logging
import time
import uuid
from contextlib import asynccontextmanager
from typing import Optional
from urllib.parse import urlparse

from fastapi import FastAPI, File, Form, Header, HTTPException, Query, Request, Response, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, PlainTextResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles

from app.config import TEAM_DATA, TRUSTED_FACT_CHECKERS, settings
from app.database import compute_content_hash, db
from app.schemas import (
    AnalysisResponse,
    AnalysisType,
    BatchAnalysisRequest,
    BatchAnalysisResponse,
    BatchItemResult,
    ClaimCheckRequest,
    ClaimCheckResponse,
    DomainCheckResponse,
    FeedbackItem,
    FeedbackRequest,
    HistoryItem,
    HistorySort,
    ImageUrlAnalysisRequest,
    MonitoringSummary,
    NewsAnalysisRequest,
    PaginatedHistoryResponse,
    ReadabilityRequest,
    ReadabilityResponse,
    ScoreFactor,
    SearchSuggestResponse,
    SimilarityRequest,
    SimilarityResponse,
    SocialAnalysisRequest,
    UnifiedSearchResponse,
    VideoAnalysisRequest,
)
from app.services.factcheck import (
    build_fact_check_links,
    evaluate_fact_check_matches,
    lookup_domain_reputation,
    search_google_fact_check,
)
from app.services.http_client import close_http_client
from app.services.image import analyze_image_bytes, analyze_image_url, is_tesseract_available
from app.services.news import analyze_news
from app.services.rate_limit import SlidingWindowRateLimiter
from app.services.readability import analyze_readability, extractive_summary
from app.services.reporting import render_html_report, render_markdown_report, render_text_report
from app.services.scoring import build_credibility
from app.services.security import UnsafeUrlError
from app.services.similarity import compare_texts
from app.services.social import analyze_social
from app.services.text_nlp import analyze_text_signals
from app.services.youtube import analyze_youtube_video

logging.basicConfig(
    level=getattr(logging, settings.log_level, logging.INFO),
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
logger = logging.getLogger("vero")

_STARTED_AT = time.monotonic()
rate_limiter = SlidingWindowRateLimiter(max_requests=settings.rate_limit_per_minute, window_seconds=60.0)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    logger.info(
        "Starting Vero API v%s (db=%s, schema=v%d, fts5=%s, rate_limit=%d/min, cache_ttl=%ds)",
        settings.app_version,
        db.db_path,
        db.get_schema_version(),
        db.fts_enabled,
        settings.rate_limit_per_minute,
        settings.cache_ttl_seconds,
    )
    yield
    await close_http_client()
    logger.info("Shutting down Vero API v%s", settings.app_version)


app = FastAPI(
    title="Vero API",
    description="AI-Powered Misinformation Detection & Fact-Checking Platform",
    version=settings.app_version,
    lifespan=lifespan,
)

app.add_middleware(GZipMiddleware, minimum_size=500)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=False,
    allow_methods=["GET", "POST", "DELETE", "OPTIONS"],
    allow_headers=["Content-Type", "X-Request-ID", "X-Admin-Key"],
    expose_headers=[
        "X-Request-ID",
        "X-Process-Time-Ms",
        "X-Total-Count",
        "X-RateLimit-Remaining",
        "X-Search-Engine",
        "X-Search-Time-Ms",
    ],
)


def _client_key(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for", "").split(",")[0].strip()
    return forwarded or (request.client.host if request.client else "unknown")


def _safe_csv_cell(value: object) -> str:
    """Neutralize spreadsheet formula injection characters in CSV exports."""
    text = "" if value is None else str(value)
    if text and text[0] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + text
    return text


def _verify_admin_key(provided: Optional[str]) -> None:
    if not settings.admin_api_key:
        return
    if not provided or not hmac.compare_digest(provided.strip(), settings.admin_api_key):
        raise HTTPException(status_code=403, detail="Invalid or missing X-Admin-Key header.")


def _enrich_similar_images(result: dict) -> dict:
    """Detect exact SHA-256 or visually near-duplicate images already stored in SQLite."""
    details = result.get("details") or {}
    file_info = details.get("file_info") or {}
    sha256 = str(file_info.get("sha256") or "")
    dhash = str(file_info.get("perceptual_dhash") or "")
    if not (sha256 or dhash):
        return result

    matches = db.find_similar_images(sha256=sha256, dhash=dhash)
    if matches:
        details["similar_matches"] = matches
        top = matches[0]
        cred = result.get("credibility") or {}
        factors = list(cred.get("factors") or [])
        impact = -6 if top["credibility_score"] < 50 else 0
        factors.append(
            ScoreFactor(
                name="Previously Analyzed Image",
                impact=impact,
                status="warning" if impact < 0 else "neutral",
                description=(
                    f"Matches prior record #{top['id']} "
                    f"({top['match_type']}, dHash distance {top['hamming_distance']})."
                ),
            ).model_dump()
        )
        # Recompute score cleanly if a prior flagged image matched
        base_score = 60
        updated = build_credibility(base_score, [ScoreFactor(**f) for f in factors])
        result["credibility"] = updated.model_dump()
    return result


@app.middleware("http")
async def security_and_observability_middleware(request: Request, call_next):
    raw_req_id = request.headers.get("x-request-id", "").strip()
    request_id = raw_req_id[:64] if raw_req_id and raw_req_id.replace("-", "").isalnum() else str(uuid.uuid4())
    request.state.request_id = request_id
    start = time.perf_counter()

    # Apply sliding-window rate limiting on heavy analysis endpoints
    rl_remaining: Optional[int] = None
    if request.method == "POST" and request.url.path.startswith("/api/analyze/"):
        allowed, remaining, retry_after = rate_limiter.allow(_client_key(request))
        rl_remaining = remaining
        if not allowed:
            return JSONResponse(
                status_code=429,
                content={
                    "detail": f"Rate limit exceeded ({settings.rate_limit_per_minute} requests/minute). Please retry shortly.",
                    "request_id": request_id,
                },
                headers={
                    "X-Request-ID": request_id,
                    "Retry-After": str(retry_after),
                    "X-RateLimit-Limit": str(settings.rate_limit_per_minute),
                    "X-RateLimit-Remaining": "0",
                },
            )

    response = await call_next(request)
    elapsed_ms = round((time.perf_counter() - start) * 1000, 2)

    response.headers["X-Request-ID"] = request_id
    response.headers["X-Process-Time-Ms"] = str(elapsed_ms)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; "
        "script-src 'self'; "
        "style-src 'self' 'unsafe-inline'; "
        "img-src 'self' data: https:; "
        "connect-src 'self'; "
        "frame-ancestors 'none'; "
        "base-uri 'self'"
    )
    if rl_remaining is not None:
        response.headers["X-RateLimit-Limit"] = str(settings.rate_limit_per_minute)
        response.headers["X-RateLimit-Remaining"] = str(rl_remaining)

    if request.url.path.startswith("/api/"):
        logger.info(
            "%s %s -> %s (%.2fms) [req=%s]",
            request.method,
            request.url.path,
            response.status_code,
            elapsed_ms,
            request_id,
        )
    return response


@app.exception_handler(UnsafeUrlError)
async def unsafe_url_handler(request: Request, exc: UnsafeUrlError):
    return JSONResponse(
        status_code=400,
        content={"detail": str(exc), "request_id": getattr(request.state, "request_id", None)},
    )


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception):
    req_id = getattr(request.state, "request_id", None)
    logger.exception("Unhandled error [req=%s]: %s", req_id, exc)
    return JSONResponse(
        status_code=500,
        content={"detail": "An unexpected server error occurred.", "request_id": req_id},
    )


# ---------- Health, Readiness & Config ----------

@app.get("/api/health")
async def health_check():
    """Return backend health, uptime, cache stats, and active capabilities (no secrets exposed)."""
    db_ok = db.ping()
    return {
        "status": "ok" if db_ok else "degraded",
        "version": settings.app_version,
        "uptime_seconds": round(time.monotonic() - _STARTED_AT, 1),
        "database": {
            "connected": db_ok,
            "schema_version": db.get_schema_version(),
            "fts5_enabled": db.fts_enabled,
        },
        "cache": db.get_cache_stats(),
        "capabilities": {
            "youtube_api_configured": bool(settings.youtube_api_key),
            "factcheck_api_configured": bool(settings.google_factcheck_api_key),
            "ocr_available": is_tesseract_available(),
            "image_forensics": True,
            "c2pa_provenance_scan": True,
            "near_duplicate_image_detection": True,
            "news_url_extraction": True,
            "domain_lookalike_detection": True,
            "sqlite_history": True,
            "fts5_search": db.fts_enabled,
            "result_caching": settings.cache_ttl_seconds > 0,
            "two_tier_cache": settings.cache_ttl_seconds > 0,
            "http_connection_pooling": True,
            "gzip_compression": True,
            "rate_limiting": True,
            "batch_analysis": True,
            "export_csv_json": True,
            "readability_analysis": True,
            "similarity_detection": True,
            "structured_reports": True,
            "python_cli": True,
        },
    }


@app.get("/api/ready")
async def readiness_check():
    """Orchestration readiness probe verifying SQLite connectivity."""
    if not db.ping():
        raise HTTPException(status_code=503, detail="Database is unavailable.")
    return {"ready": True, "version": settings.app_version}


@app.get("/api/config")
async def get_config():
    """Return trusted sources, team members, and capability metadata for the frontend."""
    return {
        "app_name": settings.app_name,
        "version": settings.app_version,
        "sources": TRUSTED_FACT_CHECKERS,
        "team": TEAM_DATA,
        "capabilities": {
            "youtube_api_configured": bool(settings.youtube_api_key),
            "factcheck_api_configured": bool(settings.google_factcheck_api_key),
            "ocr_available": is_tesseract_available(),
        },
        "limits": {
            "rate_limit_per_minute": settings.rate_limit_per_minute,
            "max_image_mb": settings.max_image_bytes // (1024 * 1024),
            "max_batch_items": settings.max_batch_items,
        },
    }


# ---------- Domain & Quick Claim Endpoints ----------

@app.get("/api/domains/check", response_model=DomainCheckResponse)
async def api_check_domain(url: str = Query(..., min_length=3, max_length=1000)):
    """Inspect a domain or URL for credibility rating, punycode, and lookalike impersonation."""
    raw = url.strip()
    candidate = raw if raw.startswith(("http://", "https://")) else f"https://{raw}"
    hostname = urlparse(candidate).hostname
    if not hostname:
        raise HTTPException(status_code=400, detail="Could not extract a valid hostname from the provided input.")
    return lookup_domain_reputation(hostname)


@app.post("/api/analyze/claim", response_model=ClaimCheckResponse)
async def api_analyze_claim(payload: ClaimCheckRequest):
    """Lightweight single-claim verification with NLP tactics, optional domain check, and live fact-check lookup."""
    fc_task = asyncio.create_task(search_google_fact_check(payload.claim))
    nlp = analyze_text_signals(payload.claim)
    source_info = None
    factors = []

    if payload.source_url:
        raw_url = payload.source_url if payload.source_url.startswith(("http://", "https://")) else f"https://{payload.source_url}"
        host = urlparse(raw_url).hostname
        if not host:
            fc_task.cancel()
            raise HTTPException(status_code=400, detail="Invalid source URL provided.")
        source_info = lookup_domain_reputation(host)
        if source_info.get("impersonated_domain"):
            factors.append(
                ScoreFactor(
                    name="Lookalike Domain",
                    impact=-30,
                    status="negative",
                    description=str(source_info.get("lookalike_warning")),
                )
            )
        elif source_info["credibility_rating"] == "High":
            factors.append(
                ScoreFactor(name="Source Reputation", impact=18, status="positive", description=f"{host} is a high-credibility source.")
            )
        elif source_info["credibility_rating"] == "Low":
            factors.append(
                ScoreFactor(name="Source Reputation", impact=-24, status="negative", description=f"{host} is rated low credibility ({source_info['verification_status']}).")
            )

    if nlp["evidence_score"] >= 45:
        factors.append(ScoreFactor(name="Attribution Cues", impact=12, status="positive", description="Claim references named agencies, data, or reports."))
    elif nlp["sensational_score"] >= 50:
        factors.append(ScoreFactor(name="Sensational Phrasing", impact=-18, status="negative", description="Uses clickbait or extreme urgency cues."))

    if len(nlp["manipulation_tactics"]) >= 1:
        names = ", ".join(str(t["tactic"]) for t in nlp["manipulation_tactics"][:3])
        factors.append(ScoreFactor(name="Manipulation Tactics", impact=-12, status="warning", description=f"Detected: {names}."))

    fc_links = build_fact_check_links(payload.claim, prioritize_indian=bool(nlp["indian_context"]))
    fc_matches = await fc_task
    fc_factor = evaluate_fact_check_matches(fc_matches)
    if fc_factor:
        factors.append(fc_factor)

    credibility = build_credibility(55, factors)
    recommendations = [
        "Cross-check this claim using the linked fact-checking search URLs before sharing.",
    ]
    if fc_matches:
        recommendations.insert(0, f"Found {len(fc_matches)} external fact-check review(s) related to this claim.")

    saved_id = None
    if payload.save:
        saved = db.save_analysis(
            {
                "analysis_type": "news",
                "title": f"Claim Check: {payload.claim[:75]}" + ("..." if len(payload.claim) > 75 else ""),
                "input_preview": payload.claim[:260],
                "credibility": credibility.model_dump(),
                "details": {"content_type": "Claim", "source": source_info, "nlp": nlp},
                "recommendations": recommendations,
                "educational_tips": ["Always look for primary official sources before accepting viral claims."],
                "fact_check_links": [l.model_dump() for l in fc_links],
                "fact_check_matches": [m.model_dump() for m in fc_matches],
                "data_mode": "live_backend",
            },
            content_hash=compute_content_hash("claim", payload.claim),
        )
        saved_id = saved["id"]

    return ClaimCheckResponse(
        claim=payload.claim,
        credibility=credibility,
        source=DomainCheckResponse(**source_info) if source_info else None,
        nlp=nlp,
        fact_check_links=fc_links,
        fact_check_matches=fc_matches,
        recommendations=recommendations,
        saved_record_id=saved_id,
    )


# ---------- Core Analysis Endpoints (with Caching) ----------

@app.post("/api/analyze/video", response_model=AnalysisResponse)
async def api_analyze_video(payload: VideoAnalysisRequest):
    cache_key = compute_content_hash("video", payload.url)
    if not payload.force_refresh:
        cached = db.get_cache(cache_key)
        if cached:
            saved = db.save_analysis(cached, content_hash=cache_key)
            saved["cached"] = True
            return saved

    try:
        result = await analyze_youtube_video(payload.url)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception("Video analysis error")
        raise HTTPException(status_code=500, detail="Unexpected error while analyzing video.") from exc

    db.set_cache(cache_key, "video", result)
    saved = db.save_analysis(result, content_hash=cache_key)
    saved["cached"] = False
    return saved


@app.post("/api/analyze/news", response_model=AnalysisResponse)
async def api_analyze_news(payload: NewsAnalysisRequest):
    cache_key = compute_content_hash(f"news:{payload.content_type}", payload.content)
    if not payload.force_refresh:
        cached = db.get_cache(cache_key)
        if cached:
            saved = db.save_analysis(cached, content_hash=cache_key)
            saved["cached"] = True
            return saved

    try:
        result = await analyze_news(payload.content_type, payload.content)
    except UnsafeUrlError:
        raise
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception("News analysis error")
        raise HTTPException(status_code=500, detail="Unexpected error while analyzing news content.") from exc

    db.set_cache(cache_key, "news", result)
    saved = db.save_analysis(result, content_hash=cache_key)
    saved["cached"] = False
    return saved


@app.post("/api/analyze/image/upload", response_model=AnalysisResponse)
async def api_analyze_image_upload(
    file: UploadFile = File(...),
    caption: Optional[str] = Form(default=None),
):
    if file.content_type and not (
        file.content_type.startswith("image/") or file.content_type == "application/octet-stream"
    ):
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported file type '{file.content_type}'. Please upload JPG, PNG, GIF, or WEBP.",
        )

    data = await file.read(settings.max_image_bytes + 1)
    if len(data) > settings.max_image_bytes:
        raise HTTPException(
            status_code=413,
            detail=f"Image exceeds maximum allowed size ({settings.max_image_bytes // (1024 * 1024)} MB).",
        )

    try:
        result = await analyze_image_bytes(
            data,
            filename=(file.filename or "uploaded-image")[:100],
            source_type="File Upload",
            caption=caption,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception("Image upload analysis error")
        raise HTTPException(status_code=500, detail="Unexpected error while analyzing image.") from exc

    result = _enrich_similar_images(result)
    content_hash = hashlib.sha256(data).hexdigest()
    saved = db.save_analysis(result, content_hash=content_hash)
    return saved


@app.post("/api/analyze/image/url", response_model=AnalysisResponse)
async def api_analyze_image_url(payload: ImageUrlAnalysisRequest):
    cache_key = compute_content_hash("image_url", f"{payload.url}|{payload.caption or ''}")
    if not payload.force_refresh:
        cached = db.get_cache(cache_key)
        if cached:
            cached = _enrich_similar_images(cached)
            saved = db.save_analysis(cached, content_hash=cache_key)
            saved["cached"] = True
            return saved

    try:
        result = await analyze_image_url(payload.url, caption=payload.caption)
    except UnsafeUrlError:
        raise
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception("Image URL analysis error")
        raise HTTPException(status_code=500, detail="Unexpected error while analyzing image URL.") from exc

    db.set_cache(cache_key, "image", result)
    result = _enrich_similar_images(result)
    saved = db.save_analysis(result, content_hash=cache_key)
    saved["cached"] = False
    return saved


@app.post("/api/analyze/social", response_model=AnalysisResponse)
async def api_analyze_social(payload: SocialAnalysisRequest):
    cache_key = compute_content_hash(f"social:{payload.content_type}", payload.content)
    if not payload.force_refresh:
        cached = db.get_cache(cache_key)
        if cached:
            saved = db.save_analysis(cached, content_hash=cache_key)
            saved["cached"] = True
            return saved

    try:
        result = await analyze_social(payload.content_type, payload.content)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception("Social analysis error")
        raise HTTPException(status_code=500, detail="Unexpected error while analyzing social content.") from exc

    db.set_cache(cache_key, "social", result)
    saved = db.save_analysis(result, content_hash=cache_key)
    saved["cached"] = False
    return saved


@app.post("/api/analyze/similarity", response_model=SimilarityResponse)
async def api_analyze_similarity(payload: SimilarityRequest):
    """Compare two texts using TF-IDF cosine, Jaccard 3-grams, and 64-bit SimHash."""
    return compare_texts(payload.text_a, payload.text_b)


@app.post("/api/analyze/readability", response_model=ReadabilityResponse)
async def api_analyze_readability(payload: ReadabilityRequest):
    """Compute readability metrics and extractive summary for news or social text."""
    metrics = analyze_readability(payload.text)
    metrics["extractive_summary"] = extractive_summary(
        payload.text, max_sentences=payload.max_summary_sentences
    )
    return metrics


@app.post("/api/analyze/batch", response_model=BatchAnalysisResponse)
async def api_analyze_batch(payload: BatchAnalysisRequest):
    """Analyze up to 10 news-text, WhatsApp, or social items concurrently with cache reuse."""

    async def _run_one(index: int, item_type: str, content: str) -> BatchItemResult:
        try:
            cache_ns = "news:text" if item_type == "news_text" else f"social:{item_type}"
            cache_key = compute_content_hash(cache_ns, content)
            cached_hit = False
            raw = db.get_cache(cache_key)
            if raw is not None:
                cached_hit = True
            else:
                if item_type == "news_text":
                    raw = await analyze_news("text", content)
                    db.set_cache(cache_key, "news", raw)
                else:
                    raw = await analyze_social(item_type, content)
                    db.set_cache(cache_key, "social", raw)
            if payload.save:
                saved = db.save_analysis(raw, content_hash=cache_key)
            else:
                saved = {**raw, "id": 0, "created_at": raw.get("created_at") or ""}
            saved["cached"] = cached_hit
            return BatchItemResult(index=index, item_type=item_type, ok=True, result=AnalysisResponse(**saved))
        except Exception as exc:
            return BatchItemResult(index=index, item_type=item_type, ok=False, error=str(exc))

    results = await asyncio.gather(
        *[_run_one(i, item.item_type, item.content) for i, item in enumerate(payload.items)]
    )
    scores = [r.result.credibility.score for r in results if r.ok and r.result is not None]
    avg_score = round(sum(scores) / len(scores), 1) if scores else 0.0
    succeeded = sum(1 for r in results if r.ok)
    return BatchAnalysisResponse(
        total=len(results),
        succeeded=succeeded,
        failed=len(results) - succeeded,
        average_score=avg_score,
        results=list(results),
    )


# ---------- History, Fast Search, Feedback & Export ----------

@app.get("/api/search", response_model=UnifiedSearchResponse)
async def api_unified_search(
    response: Response,
    q: str = Query(default="", max_length=200),
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    analysis_type: Optional[AnalysisType] = Query(default=None, alias="type"),
    min_score: Optional[int] = Query(default=None, ge=0, le=100),
    max_score: Optional[int] = Query(default=None, ge=0, le=100),
    topic: Optional[str] = Query(default=None, max_length=80),
    sort: HistorySort = Query(default="relevance"),
):
    """Fast unified FTS5 BM25 search across analyses, curated domains, and topics."""
    effective_sort = sort if q.strip() or sort != "relevance" else "newest"
    items, total, engine, took_ms = db.search_history_fast(
        limit=limit,
        offset=offset,
        analysis_type=analysis_type,
        query=q,
        min_score=min_score,
        max_score=max_score,
        topic=topic,
        sort=effective_sort,
        include_snippets=True,
    )
    suggest = db.suggest_search(q, limit=5) if q.strip() else {"domains": [], "topics": []}
    response.headers["X-Total-Count"] = str(total)
    response.headers["X-Search-Engine"] = engine
    response.headers["X-Search-Time-Ms"] = str(took_ms)
    return UnifiedSearchResponse(
        query=q.strip(),
        items=items,
        total=total,
        limit=limit,
        offset=offset,
        has_more=(offset + len(items)) < total,
        domains=suggest["domains"],
        topics=suggest["topics"],
        engine=engine,
        took_ms=took_ms,
    )


@app.get("/api/search/suggest", response_model=SearchSuggestResponse)
async def api_search_suggest(
    response: Response,
    q: str = Query(default="", max_length=120),
    limit: int = Query(default=8, ge=1, le=20),
):
    """Instant type-ahead autocomplete across FTS5 analyses, domains, and topics."""
    data = db.suggest_search(q, limit=limit)
    response.headers["X-Search-Engine"] = data["engine"]
    response.headers["X-Search-Time-Ms"] = str(data["took_ms"])
    return data


@app.post("/api/search/rebuild")
async def api_rebuild_search_index(x_admin_key: Optional[str] = Header(default=None, alias="X-Admin-Key")):
    """Admin-protected endpoint to rebuild and optimize the SQLite FTS5 inverted index."""
    _verify_admin_key(x_admin_key)
    rebuilt = db.rebuild_search_index()
    return {"rebuilt": rebuilt, "fts5_enabled": db.fts_enabled}


@app.get("/api/history", response_model=list[HistoryItem])
async def api_list_history(
    response: Response,
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    analysis_type: Optional[AnalysisType] = Query(default=None, alias="type"),
    q: Optional[str] = Query(default=None, max_length=200),
    min_score: Optional[int] = Query(default=None, ge=0, le=100),
    max_score: Optional[int] = Query(default=None, ge=0, le=100),
    topic: Optional[str] = Query(default=None, max_length=80),
    sort: HistorySort = Query(default="newest"),
):
    items, total, engine, took_ms = db.search_history_fast(
        limit=limit,
        offset=offset,
        analysis_type=analysis_type,
        query=q,
        min_score=min_score,
        max_score=max_score,
        topic=topic,
        sort=sort,
        include_snippets=bool(q and q.strip()),
    )
    response.headers["X-Total-Count"] = str(total)
    response.headers["X-Search-Engine"] = engine
    response.headers["X-Search-Time-Ms"] = str(took_ms)
    return items


@app.get("/api/history/search", response_model=PaginatedHistoryResponse)
async def api_search_history(
    response: Response,
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    analysis_type: Optional[AnalysisType] = Query(default=None, alias="type"),
    q: Optional[str] = Query(default=None, max_length=200),
    min_score: Optional[int] = Query(default=None, ge=0, le=100),
    max_score: Optional[int] = Query(default=None, ge=0, le=100),
    topic: Optional[str] = Query(default=None, max_length=80),
    sort: HistorySort = Query(default="newest"),
):
    items, total, engine, took_ms = db.search_history_fast(
        limit=limit,
        offset=offset,
        analysis_type=analysis_type,
        query=q,
        min_score=min_score,
        max_score=max_score,
        topic=topic,
        sort=sort,
        include_snippets=bool(q and q.strip()),
    )
    response.headers["X-Search-Engine"] = engine
    response.headers["X-Search-Time-Ms"] = str(took_ms)
    return PaginatedHistoryResponse(
        items=items,
        total=total,
        limit=limit,
        offset=offset,
        has_more=(offset + len(items)) < total,
        engine=engine,
        took_ms=took_ms,
    )


@app.get("/api/history/{record_id}", response_model=AnalysisResponse)
async def api_get_history_item(record_id: int):
    record = db.get_analysis(record_id)
    if not record:
        raise HTTPException(status_code=404, detail="Analysis record not found.")
    return record


@app.delete("/api/history/{record_id}")
async def api_delete_history_item(record_id: int):
    deleted = db.delete_analysis(record_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Analysis record not found.")
    return {"deleted": True, "id": record_id}


@app.post("/api/history/{record_id}/feedback", response_model=FeedbackItem, status_code=201)
async def api_add_feedback(record_id: int, payload: FeedbackRequest):
    saved = db.add_feedback(record_id, payload.verdict, payload.comment)
    if not saved:
        raise HTTPException(status_code=404, detail="Analysis record not found.")
    return saved


@app.get("/api/history/{record_id}/feedback", response_model=list[FeedbackItem])
async def api_list_feedback(record_id: int):
    if not db.get_analysis(record_id):
        raise HTTPException(status_code=404, detail="Analysis record not found.")
    return db.list_feedback(record_id)


@app.get("/api/history/{record_id}/export")
async def api_export_record(record_id: int):
    record = db.get_analysis(record_id)
    if not record:
        raise HTTPException(status_code=404, detail="Analysis record not found.")
    return JSONResponse(
        content=record,
        headers={"Content-Disposition": f'attachment; filename="vero-analysis-{record_id}.json"'},
    )


@app.get("/api/history/{record_id}/report")
async def api_record_report(
    record_id: int,
    fmt: str = Query(default="md", alias="format", pattern="^(md|txt|html)$"),
):
    record = db.get_analysis(record_id)
    if not record:
        raise HTTPException(status_code=404, detail="Analysis record not found.")
    if fmt == "html":
        return HTMLResponse(
            content=render_html_report(record),
            headers={"Content-Disposition": f'inline; filename="vero-report-{record_id}.html"'},
        )
    if fmt == "txt":
        return PlainTextResponse(
            content=render_text_report(record),
            headers={"Content-Disposition": f'inline; filename="vero-report-{record_id}.txt"'},
        )
    return PlainTextResponse(
        content=render_markdown_report(record),
        media_type="text/markdown; charset=utf-8",
        headers={"Content-Disposition": f'inline; filename="vero-report-{record_id}.md"'},
    )


@app.get("/api/export")
async def api_export_history(
    fmt: str = Query(default="csv", alias="format", pattern="^(csv|json)$"),
    analysis_type: Optional[AnalysisType] = Query(default=None, alias="type"),
    limit: int = Query(default=500, ge=1, le=2000),
):
    rows = db.export_rows(analysis_type=analysis_type, limit=limit)
    if fmt == "json":
        return JSONResponse(
            content={"count": len(rows), "records": rows},
            headers={"Content-Disposition": 'attachment; filename="vero-history.json"'},
        )

    fieldnames = [
        "id", "analysis_type", "title", "credibility_score",
        "credibility_label", "source_domain", "data_mode", "created_at", "input_preview",
    ]

    def _csv_stream():
        buf = io.StringIO()
        writer = csv.DictWriter(buf, fieldnames=fieldnames)
        writer.writeheader()
        yield buf.getvalue()
        buf.seek(0)
        buf.truncate(0)
        for row in rows:
            writer.writerow({k: _safe_csv_cell(row.get(k, "")) for k in fieldnames})
            yield buf.getvalue()
            buf.seek(0)
            buf.truncate(0)

    return StreamingResponse(
        _csv_stream(),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="vero-history.csv"'},
    )


# ---------- Monitoring & Admin Cache Control ----------

@app.get("/api/monitoring", response_model=MonitoringSummary)
async def api_monitoring():
    return db.get_monitoring_summary()


@app.post("/api/cache/clear")
async def api_clear_cache(x_admin_key: Optional[str] = Header(default=None, alias="X-Admin-Key")):
    _verify_admin_key(x_admin_key)
    cleared = db.clear_cache()
    return {"cleared_entries": cleared}


# ---------- Static Frontend Serving ----------

if settings.static_dir.exists():
    app.mount("/static", StaticFiles(directory=str(settings.static_dir)), name="static")


@app.get("/", include_in_schema=False)
async def serve_index():
    return FileResponse(settings.static_dir / "index.html")


@app.get("/style.css", include_in_schema=False)
async def serve_css():
    return FileResponse(
        settings.static_dir / "style.css",
        media_type="text/css",
        headers={"Cache-Control": "public, max-age=300"},
    )


@app.get("/app.js", include_in_schema=False)
async def serve_js():
    return FileResponse(
        settings.static_dir / "app.js",
        media_type="application/javascript",
        headers={"Cache-Control": "public, max-age=300"},
    )
