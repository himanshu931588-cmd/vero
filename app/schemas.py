"""Pydantic request and response schemas for Vero API."""

from __future__ import annotations

from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, Field, field_validator


AnalysisType = Literal["video", "news", "image", "social"]
SocialContentType = Literal["whatsapp", "social"]
NewsContentType = Literal["url", "text"]
FeedbackVerdict = Literal["helpful", "accurate", "inaccurate", "needs_review"]
HistorySort = Literal["newest", "oldest", "score_asc", "score_desc", "relevance"]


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
    force_refresh: bool = False

    @field_validator("url")
    @classmethod
    def strip_url(cls, v: str) -> str:
        return v.strip()


class NewsAnalysisRequest(BaseModel):
    content_type: NewsContentType
    content: str = Field(..., min_length=5, max_length=50000)
    force_refresh: bool = False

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
    force_refresh: bool = False

    @field_validator("url")
    @classmethod
    def strip_url(cls, v: str) -> str:
        return v.strip()


class SocialAnalysisRequest(BaseModel):
    content_type: SocialContentType = "whatsapp"
    content: str = Field(..., min_length=5, max_length=20000)
    force_refresh: bool = False

    @field_validator("content")
    @classmethod
    def strip_content(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("Content cannot be empty")
        return v


class ClaimCheckRequest(BaseModel):
    claim: str = Field(..., min_length=8, max_length=5000)
    source_url: Optional[str] = Field(default=None, max_length=1000)
    save: bool = False

    @field_validator("claim")
    @classmethod
    def strip_claim(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("Claim cannot be empty")
        return v


class BatchItemRequest(BaseModel):
    item_type: Literal["news_text", "whatsapp", "social"] = "news_text"
    content: str = Field(..., min_length=5, max_length=20000)

    @field_validator("content")
    @classmethod
    def strip_content(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("Content cannot be empty")
        return v


class BatchAnalysisRequest(BaseModel):
    items: List[BatchItemRequest] = Field(..., min_length=1, max_length=10)
    save: bool = True


class FeedbackRequest(BaseModel):
    verdict: FeedbackVerdict
    comment: Optional[str] = Field(default=None, max_length=1000)

    @field_validator("comment")
    @classmethod
    def strip_comment(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        cleaned = v.strip()
        return cleaned or None


class FeedbackItem(BaseModel):
    id: int
    analysis_id: int
    verdict: FeedbackVerdict
    comment: Optional[str] = None
    created_at: str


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
    cached: bool = False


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
    source_domain: Optional[str] = None
    snippet: Optional[str] = None
    relevance_score: Optional[float] = None


class PaginatedHistoryResponse(BaseModel):
    items: List[HistoryItem]
    total: int
    limit: int
    offset: int
    has_more: bool
    engine: Optional[str] = None
    took_ms: Optional[float] = None


class DomainSuggestion(BaseModel):
    domain: str
    credibility_rating: str
    verification_status: str
    source_category: str


class SearchSuggestResponse(BaseModel):
    query: str
    analyses: List[HistoryItem]
    total_analyses: int
    domains: List[DomainSuggestion] = []
    topics: List[str] = []
    engine: str
    took_ms: float


class UnifiedSearchResponse(BaseModel):
    query: str
    items: List[HistoryItem]
    total: int
    limit: int
    offset: int
    has_more: bool
    domains: List[DomainSuggestion] = []
    topics: List[str] = []
    engine: str
    took_ms: float


class DomainCheckResponse(BaseModel):
    domain: str
    credibility_rating: str
    verification_status: str
    source_category: str
    matched_rule: Optional[str] = None
    is_punycode: bool = False
    lookalike_warning: Optional[str] = None
    impersonated_domain: Optional[str] = None
    risk_signals: List[str] = []


class ClaimCheckResponse(BaseModel):
    claim: str
    credibility: CredibilityInfo
    source: Optional[DomainCheckResponse] = None
    nlp: Dict[str, Any]
    fact_check_links: List[FactCheckLink]
    fact_check_matches: List[FactCheckClaimMatch] = []
    recommendations: List[str]
    saved_record_id: Optional[int] = None


class BatchItemResult(BaseModel):
    index: int
    item_type: str
    ok: bool
    result: Optional[AnalysisResponse] = None
    error: Optional[str] = None


class BatchAnalysisResponse(BaseModel):
    total: int
    succeeded: int
    failed: int
    average_score: float
    results: List[BatchItemResult]


class MonitoringSummary(BaseModel):
    total_analyses: int
    verified_count: int
    mixed_count: int
    flagged_count: int
    average_score: float
    source_count: int
    type_breakdown: Dict[str, int]
    recent_alerts: List[HistoryItem]
    score_distribution: Dict[str, int] = {}
    top_flagged_domains: List[Dict[str, Any]] = []
    top_topics: List[Dict[str, Any]] = []
    daily_activity: List[Dict[str, Any]] = []
    feedback_summary: Dict[str, int] = {}
    cache_stats: Dict[str, Any] = {}


class SimilarityRequest(BaseModel):
    text_a: str = Field(..., min_length=5, max_length=30000)
    text_b: str = Field(..., min_length=5, max_length=30000)

    @field_validator("text_a", "text_b")
    @classmethod
    def strip_text(cls, v: str) -> str:
        cleaned = v.strip()
        if not cleaned:
            raise ValueError("Text cannot be empty")
        return cleaned


class SimilarityResponse(BaseModel):
    combined_score: float
    verdict: str
    cosine_tfidf: float
    jaccard_3gram: float
    simhash_a: str
    simhash_b: str
    simhash_hamming_distance: int
    simhash_similarity: float


class ReadabilityRequest(BaseModel):
    text: str = Field(..., min_length=10, max_length=50000)
    max_summary_sentences: int = Field(default=2, ge=1, le=6)

    @field_validator("text")
    @classmethod
    def strip_text(cls, v: str) -> str:
        cleaned = v.strip()
        if not cleaned:
            raise ValueError("Text cannot be empty")
        return cleaned


class ReadabilityResponse(BaseModel):
    word_count: int
    sentence_count: int
    syllable_count: int
    complex_word_count: int
    avg_sentence_length: float
    avg_syllables_per_word: float
    flesch_reading_ease: float
    flesch_kincaid_grade: float
    gunning_fog_index: float
    reading_level: str
    passive_voice_ratio: float
    estimated_read_seconds: int
    extractive_summary: List[str] = []
