"""Pydantic request and response schemas for Vero API."""

from __future__ import annotations

from typing import Any, Dict, List, Literal, Optional
from pydantic import BaseModel, Field, field_validator


AnalysisType = Literal["video", "news", "image", "social"]
SocialContentType = Literal["whatsapp", "social"]
NewsContentType = Literal["url", "text"]


class ScoreFactor(BaseModel):
    name: str
    impact: int
    status: Literal["positive", "neutral", "warning", "negative"]
    description: str


class CredibilityInfo(BaseModel):
    score: int = Field(..., ge=0, le=100)
    label: str
    css_class: str
    summary: str
    factors: List[ScoreFactor] = []


class FactCheckLink(BaseModel):
    name: str
    url: str
    search_url: str
    type: str
    credibility: str


class FactCheckClaimMatch(BaseModel):
    text: str
    claimant: Optional[str] = None
    publisher: Optional[str] = None
    rating: Optional[str] = None
    url: Optional[str] = None
    review_date: Optional[str] = None


class VideoAnalysisRequest(BaseModel):
    url: str = Field(..., min_length=8, max_length=500)

    @field_validator("url")
    @classmethod
    def strip_url(cls, v: str) -> str:
        return v.strip()


class NewsAnalysisRequest(BaseModel):
    content_type: NewsContentType
    content: str = Field(..., min_length=5, max_length=50000)

    @field_validator("content")
    @classmethod
    def strip_content(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("Content cannot be empty")
        return v


class ImageUrlAnalysisRequest(BaseModel):
    url: str = Field(..., min_length=8, max_length=1000)
    caption: Optional[str] = Field(default=None, max_length=4000)

    @field_validator("url")
    @classmethod
    def strip_url(cls, v: str) -> str:
        return v.strip()


class SocialAnalysisRequest(BaseModel):
    content_type: SocialContentType = "whatsapp"
    content: str = Field(..., min_length=5, max_length=20000)

    @field_validator("content")
    @classmethod
    def strip_content(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("Content cannot be empty")
        return v


class AnalysisResponse(BaseModel):
    id: int
    analysis_type: AnalysisType
    title: str
    input_preview: str
    credibility: CredibilityInfo
    details: Dict[str, Any]
    recommendations: List[str]
    educational_tips: List[str]
    fact_check_links: List[FactCheckLink]
    fact_check_matches: List[FactCheckClaimMatch] = []
    data_mode: str = "live_backend"
    created_at: str


class HistoryItem(BaseModel):
    id: int
    analysis_type: AnalysisType
    title: str
    input_preview: str
    credibility_score: int
    credibility_label: str
    css_class: str
    data_mode: str
    created_at: str


class MonitoringSummary(BaseModel):
    total_analyses: int
    verified_count: int
    mixed_count: int
    flagged_count: int
    average_score: float
    source_count: int
    type_breakdown: Dict[str, int]
    recent_alerts: List[HistoryItem]
