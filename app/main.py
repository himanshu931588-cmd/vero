"""FastAPI application entrypoint for Vero Misinformation Detection Platform."""

from __future__ import annotations

import logging
from typing import Optional

from fastapi import FastAPI, File, Form, HTTPException, Query, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from app.config import TEAM_DATA, TRUSTED_FACT_CHECKERS, settings
from app.database import db
from app.schemas import (
    AnalysisResponse,
    AnalysisType,
    HistoryItem,
    ImageUrlAnalysisRequest,
    MonitoringSummary,
    NewsAnalysisRequest,
    SocialAnalysisRequest,
    VideoAnalysisRequest,
)
from app.services.image import analyze_image_bytes, analyze_image_url, is_tesseract_available
from app.services.news import analyze_news
from app.services.security import UnsafeUrlError
from app.services.social import analyze_social
from app.services.youtube import analyze_youtube_video

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logger = logging.getLogger("vero")

app = FastAPI(
    title="Vero API",
    description="AI-Powered Misinformation Detection & Fact-Checking Platform",
    version=settings.app_version,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=False,
    allow_methods=["GET", "POST", "DELETE", "OPTIONS"],
    allow_headers=["Content-Type"],
)


@app.exception_handler(UnsafeUrlError)
async def unsafe_url_handler(_request, exc: UnsafeUrlError):
    return JSONResponse(status_code=400, content={"detail": str(exc)})


@app.get("/api/health")
async def health_check():
    """Return backend health and active integration capabilities (no secrets exposed)."""
    return {
        "status": "ok",
        "version": settings.app_version,
        "capabilities": {
            "youtube_api_configured": bool(settings.youtube_api_key),
            "factcheck_api_configured": bool(settings.google_factcheck_api_key),
            "ocr_available": is_tesseract_available(),
            "image_forensics": True,
            "news_url_extraction": True,
            "sqlite_history": True,
        },
    }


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
    }


@app.post("/api/analyze/video", response_model=AnalysisResponse)
async def api_analyze_video(payload: VideoAnalysisRequest):
    try:
        result = await analyze_youtube_video(payload.url)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception("Video analysis error")
        raise HTTPException(status_code=500, detail="Unexpected error while analyzing video.") from exc

    saved = db.save_analysis(result)
    return saved


@app.post("/api/analyze/news", response_model=AnalysisResponse)
async def api_analyze_news(payload: NewsAnalysisRequest):
    try:
        result = await analyze_news(payload.content_type, payload.content)
    except UnsafeUrlError:
        raise
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception("News analysis error")
        raise HTTPException(status_code=500, detail="Unexpected error while analyzing news content.") from exc

    saved = db.save_analysis(result)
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

    saved = db.save_analysis(result)
    return saved


@app.post("/api/analyze/image/url", response_model=AnalysisResponse)
async def api_analyze_image_url(payload: ImageUrlAnalysisRequest):
    try:
        result = await analyze_image_url(payload.url, caption=payload.caption)
    except UnsafeUrlError:
        raise
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception("Image URL analysis error")
        raise HTTPException(status_code=500, detail="Unexpected error while analyzing image URL.") from exc

    saved = db.save_analysis(result)
    return saved


@app.post("/api/analyze/social", response_model=AnalysisResponse)
async def api_analyze_social(payload: SocialAnalysisRequest):
    try:
        result = await analyze_social(payload.content_type, payload.content)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception("Social analysis error")
        raise HTTPException(status_code=500, detail="Unexpected error while analyzing social content.") from exc

    saved = db.save_analysis(result)
    return saved


@app.get("/api/history", response_model=list[HistoryItem])
async def api_list_history(
    limit: int = Query(default=20, ge=1, le=100),
    analysis_type: Optional[AnalysisType] = Query(default=None, alias="type"),
):
    return db.list_history(limit=limit, analysis_type=analysis_type)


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


@app.get("/api/monitoring", response_model=MonitoringSummary)
async def api_monitoring():
    return db.get_monitoring_summary()


# Static frontend serving
if settings.static_dir.exists():
    app.mount("/static", StaticFiles(directory=str(settings.static_dir)), name="static")


@app.get("/", include_in_schema=False)
async def serve_index():
    return FileResponse(settings.static_dir / "index.html")


@app.get("/style.css", include_in_schema=False)
async def serve_css():
    return FileResponse(settings.static_dir / "style.css", media_type="text/css")


@app.get("/app.js", include_in_schema=False)
async def serve_js():
    return FileResponse(settings.static_dir / "app.js", media_type="application/javascript")
