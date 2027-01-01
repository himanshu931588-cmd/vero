"""SQLite persistence with persistent connections, FTS5 full-text search, and two-tier L1/L2 caching."""

from __future__ import annotations

import hashlib
import json
import re
import sqlite3
import threading
import time
from collections import Counter, OrderedDict
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, Iterator, List, Optional, Tuple
from urllib.parse import urlparse

from app.config import DOMAIN_REPUTATION, TRUSTED_FACT_CHECKERS, settings

SCHEMA_VERSION = 3

_L1_CACHE_MAX_SIZE = 512
_SEARCH_CACHE_MAX_SIZE = 128
_MONITORING_CACHE_TTL = 5.0
_FTS_TOKEN_RE = re.compile(r'"([^"]+)"|([A-Za-z0-9\u0900-\u097F]+)')
_UNSAFE_FTS_CHARS_RE = re.compile(r"[=@:/\\+<>~^$#%]")

_KNOWN_TOPICS = (
    "Indian Politics",
    "Government Policy & Schemes",
    "Indian History",
    "Health & Medicine",
    "Economy & Finance",
    "Science & Technology",
    "Security & Communal",
    "Entertainment & Viral",
    "General News",
)

_SORTED_DOMAIN_REPUTATION = tuple(
    sorted(DOMAIN_REPUTATION.items(), key=lambda item: item[0])
)


def _utcnow_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def compute_content_hash(namespace: str, value: str) -> str:
    """Compute a deterministic SHA-256 hash for caching and deduplication."""
    normalized = " ".join(value.strip().lower().split())
    return hashlib.sha256(f"{namespace}:{normalized}".encode("utf-8")).hexdigest()


def hamming_distance_hex(h1: str, h2: str) -> int:
    """Compute bit-level Hamming distance between two hex perceptual hashes."""
    if not h1 or not h2 or len(h1) != len(h2):
        return 64
    try:
        x = int(h1, 16) ^ int(h2, 16)
    except ValueError:
        return 64
    return x.bit_count()


def _build_fts_query(raw: str) -> Optional[str]:
    """Translate a user search string into a safe FTS5 MATCH expression with prefix matching.

    Returns None when the query contains characters/patterns better handled by substring LIKE.
    """
    cleaned = raw.strip()
    if not cleaned:
        return None
    if _UNSAFE_FTS_CHARS_RE.search(cleaned):
        return None
    # Domain fragment lookups like "pib.gov" or "reuters.com" are handled cleanly by LIKE
    if "." in cleaned and '"' not in cleaned:
        return None

    parts: List[str] = []
    for match in _FTS_TOKEN_RE.finditer(cleaned):
        phrase, word = match.group(1), match.group(2)
        if phrase:
            safe_phrase = " ".join(phrase.replace('"', "").split())
            if safe_phrase:
                parts.append(f'"{safe_phrase}"')
        elif word:
            # Prefix matching enables fast type-ahead / partial-word search
            parts.append(f'"{word}"*')

    if not parts:
        return None
    return " AND ".join(parts)


def _extract_index_metadata(payload: Dict[str, Any]) -> Tuple[Optional[str], Optional[str], Optional[str], str]:
    """Extract (source_domain, dhash, sha256, topics_json) from an analysis payload."""
    details = payload.get("details") or {}
    source_domain: Optional[str] = None

    source_obj = details.get("source")
    if isinstance(source_obj, dict):
        dom = source_obj.get("domain")
        if dom and dom not in {"Pasted Text", "Unknown"}:
            source_domain = str(dom).lower().strip()

    if not source_domain and details.get("url"):
        try:
            host = (urlparse(str(details["url"])).hostname or "").lower().removeprefix("www.")
            if host:
                source_domain = host
        except Exception:
            pass

    if not source_domain and details.get("source_domain"):
        source_domain = str(details["source_domain"]).lower().strip()

    file_info = details.get("file_info") or {}
    dhash = file_info.get("perceptual_dhash") if isinstance(file_info, dict) else None
    sha256 = file_info.get("sha256") if isinstance(file_info, dict) else None

    topics: List[str] = []
    if isinstance(details.get("topics"), list):
        topics = [str(t) for t in details["topics"]]
    elif isinstance(details.get("nlp"), dict) and isinstance(details["nlp"].get("topics"), list):
        topics = [str(t) for t in details["nlp"]["topics"]]
    elif isinstance(details.get("content_analysis"), dict) and isinstance(
        details["content_analysis"].get("topics"), list
    ):
        topics = [str(t) for t in details["content_analysis"]["topics"]]
    elif isinstance(details.get("caption_analysis"), dict) and isinstance(
        details["caption_analysis"].get("topics"), list
    ):
        topics = [str(t) for t in details["caption_analysis"]["topics"]]

    return source_domain, dhash, sha256, json.dumps(topics)


def _escape_like(value: str) -> str:
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


class Database:
    def __init__(self, db_path: Path | None = None, *, allow_seeding: bool | None = None) -> None:
        self.db_path = Path(db_path) if db_path else settings.db_path
        self.allow_seeding = settings.allow_seeding if allow_seeding is None else allow_seeding
        self._lock = threading.RLock()
        self._local = threading.local()
        self._all_conns: List[sqlite3.Connection] = []
        self.fts_enabled = False

        # Two-tier caching state
        self._cache_lock = threading.RLock()
        self._l1_cache: OrderedDict[str, Tuple[float, str]] = OrderedDict()
        self._l1_hits = 0
        self._l2_hits = 0
        self._cache_misses = 0

        # Invalidated read micro-caches for sub-millisecond repeated search & monitoring
        self._search_cache: OrderedDict[Tuple[Any, ...], Tuple[List[Dict[str, Any]], int, str]] = OrderedDict()
        self._monitoring_cache: Optional[Tuple[float, Dict[str, Any]]] = None
        self._data_version = 0

        self.init_db()

    def _open_connection(self) -> sqlite3.Connection:
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(self.db_path, timeout=15.0, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode = WAL")
        conn.execute("PRAGMA synchronous = NORMAL")
        conn.execute("PRAGMA foreign_keys = ON")
        conn.execute("PRAGMA busy_timeout = 5000")
        conn.execute("PRAGMA temp_store = MEMORY")
        conn.execute("PRAGMA cache_size = -16000")  # 16 MB page cache
        conn.execute("PRAGMA mmap_size = 67108864")  # 64 MB mmap I/O
        with self._lock:
            self._all_conns.append(conn)
        return conn

    def _get_thread_conn(self) -> sqlite3.Connection:
        conn: Optional[sqlite3.Connection] = getattr(self._local, "conn", None)
        if conn is not None:
            try:
                # Cheap check that connection wasn't closed externally
                _ = conn.in_transaction
                return conn
            except sqlite3.ProgrammingError:
                conn = None
        conn = self._open_connection()
        self._local.conn = conn
        return conn

    def close(self) -> None:
        """Close all pooled thread-local SQLite connections."""
        with self._lock:
            conns = list(self._all_conns)
            self._all_conns.clear()
        for conn in conns:
            try:
                conn.close()
            except Exception:
                pass
        if hasattr(self._local, "conn"):
            delattr(self._local, "conn")

    def _invalidate_read_caches(self, *, clear_monitoring: bool = True, clear_search: bool = True) -> None:
        with self._cache_lock:
            self._data_version += 1
            if clear_search:
                self._search_cache.clear()
            if clear_monitoring:
                self._monitoring_cache = None

    @contextmanager
    def connect(self) -> Iterator[sqlite3.Connection]:
        conn = self._get_thread_conn()
        try:
            yield conn
            conn.commit()
        except sqlite3.ProgrammingError:
            # Connection was closed; reopen transparently once
            if hasattr(self._local, "conn"):
                delattr(self._local, "conn")
            raise
        except Exception:
            try:
                conn.rollback()
            except Exception:
                pass
            raise

    def init_db(self) -> None:
        with self._lock, self.connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS schema_migrations (
                    version INTEGER PRIMARY KEY,
                    applied_at TEXT NOT NULL
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS analyses (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    analysis_type TEXT NOT NULL,
                    title TEXT NOT NULL,
                    input_preview TEXT NOT NULL,
                    credibility_score INTEGER NOT NULL,
                    credibility_label TEXT NOT NULL,
                    css_class TEXT NOT NULL,
                    payload_json TEXT NOT NULL,
                    data_mode TEXT NOT NULL DEFAULT 'live_backend',
                    created_at TEXT NOT NULL,
                    content_hash TEXT,
                    source_domain TEXT,
                    dhash TEXT,
                    sha256 TEXT,
                    topics_json TEXT DEFAULT '[]'
                )
                """
            )

            # Safe migration for pre-existing v1 databases missing new columns
            existing_cols = {
                row["name"] for row in conn.execute("PRAGMA table_info(analyses)").fetchall()
            }
            migrations = {
                "content_hash": "TEXT",
                "source_domain": "TEXT",
                "dhash": "TEXT",
                "sha256": "TEXT",
                "topics_json": "TEXT DEFAULT '[]'",
            }
            for col_name, col_def in migrations.items():
                if col_name not in existing_cols:
                    conn.execute(f"ALTER TABLE analyses ADD COLUMN {col_name} {col_def}")

            # Single-column & composite covering indexes for fast sorting/filtering
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_analyses_created_at ON analyses (created_at DESC)"
            )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_analyses_type ON analyses (analysis_type)"
            )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_analyses_score ON analyses (credibility_score)"
            )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_analyses_domain ON analyses (source_domain)"
            )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_analyses_sha256 ON analyses (sha256)"
            )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_analyses_dhash ON analyses (dhash)"
            )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_analyses_content_hash ON analyses (content_hash)"
            )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_analyses_type_id ON analyses (analysis_type, id DESC)"
            )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_analyses_type_score ON analyses (analysis_type, credibility_score DESC, id DESC)"
            )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_analyses_score_id ON analyses (credibility_score DESC, id DESC)"
            )
            conn.execute(
                """
                CREATE INDEX IF NOT EXISTS idx_analyses_image_hashes
                ON analyses (analysis_type, id DESC)
                WHERE analysis_type = 'image' AND (sha256 IS NOT NULL OR dhash IS NOT NULL)
                """
            )
            conn.execute(
                """
                CREATE INDEX IF NOT EXISTS idx_analyses_flagged_domains
                ON analyses (source_domain, credibility_score)
                WHERE source_domain IS NOT NULL AND credibility_score < 55
                """
            )

            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS feedback (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    analysis_id INTEGER NOT NULL,
                    verdict TEXT NOT NULL,
                    comment TEXT,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY (analysis_id) REFERENCES analyses (id) ON DELETE CASCADE
                )
                """
            )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_feedback_analysis ON feedback (analysis_id)"
            )

            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS analysis_cache (
                    cache_key TEXT PRIMARY KEY,
                    analysis_type TEXT NOT NULL,
                    payload_json TEXT NOT NULL,
                    created_at REAL NOT NULL,
                    expires_at REAL NOT NULL,
                    hit_count INTEGER NOT NULL DEFAULT 0
                )
                """
            )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_cache_expires ON analysis_cache (expires_at)"
            )

            # Initialize FTS5 full-text search virtual table + auto-sync triggers
            self._init_fts5(conn)

            current_ver = conn.execute("SELECT MAX(version) AS v FROM schema_migrations").fetchone()["v"]
            if current_ver is None or int(current_ver) < SCHEMA_VERSION:
                conn.execute(
                    "INSERT OR IGNORE INTO schema_migrations (version, applied_at) VALUES (?, ?)",
                    (SCHEMA_VERSION, _utcnow_iso()),
                )

            if self.allow_seeding:
                self._seed_examples_if_empty(conn)

    def _init_fts5(self, conn: sqlite3.Connection) -> None:
        try:
            existed = (
                conn.execute(
                    "SELECT 1 FROM sqlite_master WHERE type='table' AND name='analyses_fts'"
                ).fetchone()
                is not None
            )
            conn.execute(
                """
                CREATE VIRTUAL TABLE IF NOT EXISTS analyses_fts USING fts5(
                    title,
                    input_preview,
                    source_domain,
                    topics_json,
                    content='analyses',
                    content_rowid='id',
                    tokenize='porter unicode61'
                )
                """
            )
            conn.execute(
                """
                CREATE TRIGGER IF NOT EXISTS analyses_ai AFTER INSERT ON analyses BEGIN
                    INSERT INTO analyses_fts(rowid, title, input_preview, source_domain, topics_json)
                    VALUES (new.id, new.title, new.input_preview, COALESCE(new.source_domain, ''), COALESCE(new.topics_json, ''));
                END
                """
            )
            conn.execute(
                """
                CREATE TRIGGER IF NOT EXISTS analyses_ad AFTER DELETE ON analyses BEGIN
                    INSERT INTO analyses_fts(analyses_fts, rowid, title, input_preview, source_domain, topics_json)
                    VALUES ('delete', old.id, old.title, old.input_preview, COALESCE(old.source_domain, ''), COALESCE(old.topics_json, ''));
                END
                """
            )
            conn.execute(
                """
                CREATE TRIGGER IF NOT EXISTS analyses_au AFTER UPDATE OF title, input_preview, source_domain, topics_json ON analyses BEGIN
                    INSERT INTO analyses_fts(analyses_fts, rowid, title, input_preview, source_domain, topics_json)
                    VALUES ('delete', old.id, old.title, old.input_preview, COALESCE(old.source_domain, ''), COALESCE(old.topics_json, ''));
                    INSERT INTO analyses_fts(rowid, title, input_preview, source_domain, topics_json)
                    VALUES (new.id, new.title, new.input_preview, COALESCE(new.source_domain, ''), COALESCE(new.topics_json, ''));
                END
                """
            )

            if not existed:
                conn.execute("INSERT INTO analyses_fts(analyses_fts) VALUES('rebuild')")
            self.fts_enabled = True
        except sqlite3.OperationalError:
            self.fts_enabled = False

    def rebuild_search_index(self) -> bool:
        """Rebuild the FTS5 inverted index (safe maintenance operation)."""
        if not self.fts_enabled:
            return False
        with self._lock, self.connect() as conn:
            conn.execute("INSERT INTO analyses_fts(analyses_fts) VALUES('rebuild')")
            conn.execute("INSERT INTO analyses_fts(analyses_fts) VALUES('optimize')")
        self._invalidate_read_caches(clear_monitoring=False, clear_search=True)
        return True

    def get_schema_version(self) -> int:
        with self.connect() as conn:
            row = conn.execute("SELECT MAX(version) AS v FROM schema_migrations").fetchone()
            return int(row["v"] or 1)

    def ping(self) -> bool:
        try:
            with self.connect() as conn:
                conn.execute("SELECT 1").fetchone()
            return True
        except Exception:
            return False

    def _seed_examples_if_empty(self, conn: sqlite3.Connection) -> None:
        count = conn.execute("SELECT COUNT(*) FROM analyses").fetchone()[0]
        if count > 0:
            return

        now = _utcnow_iso()
        examples = [
            (
                "social",
                "Sample: WhatsApp free recharge / account threat forward",
                "URGENT!! Forward this message to 10 groups or your WhatsApp account will be deleted tonight...",
                18,
                "Verified False",
                "verified-false",
                {
                    "id": 0,
                    "analysis_type": "social",
                    "title": "Sample: WhatsApp free recharge / account threat forward",
                    "input_preview": "URGENT!! Forward this message to 10 groups or your WhatsApp account will be deleted tonight...",
                    "credibility": {
                        "score": 18,
                        "label": "Verified False",
                        "css_class": "verified-false",
                        "summary": "Classic chain-message hoax using urgency and account threat tactics.",
                        "factors": [
                            {
                                "name": "Chain Message Pattern",
                                "impact": -25,
                                "status": "negative",
                                "description": "Requests mass forwarding with threats of account suspension.",
                            },
                            {
                                "name": "Urgency Language",
                                "impact": -12,
                                "status": "negative",
                                "description": "Uses ALL-CAPS urgency cues to discourage critical reading.",
                            },
                        ],
                    },
                    "details": {
                        "content_type": "WhatsApp Forward",
                        "topics": ["Science & Technology"],
                        "is_sample": True,
                        "note": "Pre-loaded demonstration record so Monitoring starts populated.",
                    },
                    "recommendations": [
                        "Do not forward chain messages promising rewards or threatening account deletion.",
                        "Verify official announcements directly via the service's verified website or app.",
                    ],
                    "educational_tips": [
                        "Legitimate platforms never require forwarding messages to WhatsApp groups to keep your account active."
                    ],
                    "fact_check_links": [],
                    "fact_check_matches": [],
                    "data_mode": "sample_seed",
                    "created_at": now,
                },
                "sample_seed",
                now,
                None,
                json.dumps(["Science & Technology"]),
            ),
            (
                "news",
                "Sample: Government policy claim needing context",
                "Viral post claims a new nationwide subsidy scheme provides instant cash transfers without registration.",
                58,
                "Mixed/Needs Context",
                "mixed",
                {
                    "id": 0,
                    "analysis_type": "news",
                    "title": "Sample: Government policy claim needing context",
                    "input_preview": "Viral post claims a new nationwide subsidy scheme provides instant cash transfers without registration.",
                    "credibility": {
                        "score": 58,
                        "label": "Mixed/Needs Context",
                        "css_class": "mixed",
                        "summary": "Partially related to real schemes, but eligibility details are missing.",
                        "factors": [
                            {
                                "name": "Missing Primary Citation",
                                "impact": -10,
                                "status": "warning",
                                "description": "No link to an official gazette or PIB press release.",
                            }
                        ],
                    },
                    "details": {
                        "content_type": "Text",
                        "nlp": {"topics": ["Government Policy & Schemes"]},
                        "is_sample": True,
                        "note": "Pre-loaded demonstration record so Monitoring starts populated.",
                    },
                    "recommendations": [
                        "Cross-check government scheme claims on PIB Fact Check or official .gov.in portals."
                    ],
                    "educational_tips": [
                        "Always check eligibility criteria, official deadlines, and the exact ministry website."
                    ],
                    "fact_check_links": [],
                    "fact_check_matches": [],
                    "data_mode": "sample_seed",
                    "created_at": now,
                },
                "sample_seed",
                now,
                None,
                json.dumps(["Government Policy & Schemes"]),
            ),
            (
                "news",
                "Sample: Official press release verification example",
                "Press Information Bureau confirms official portal URL and public advisory details.",
                88,
                "Likely True",
                "likely-true",
                {
                    "id": 0,
                    "analysis_type": "news",
                    "title": "Sample: Official press release verification example",
                    "input_preview": "Press Information Bureau confirms official portal URL and public advisory details.",
                    "credibility": {
                        "score": 88,
                        "label": "Likely True",
                        "css_class": "likely-true",
                        "summary": "Official source attribution and neutral factual phrasing.",
                        "factors": [
                            {
                                "name": "Official Source Signal",
                                "impact": 20,
                                "status": "positive",
                                "description": "Cites an official government press agency (.gov.in).",
                            }
                        ],
                    },
                    "details": {
                        "content_type": "URL",
                        "source_domain": "pib.gov.in",
                        "nlp": {"topics": ["Government Policy & Schemes"]},
                        "is_sample": True,
                        "note": "Pre-loaded demonstration record so Monitoring starts populated.",
                    },
                    "recommendations": [
                        "Always confirm you are on the exact official domain (e.g., .gov.in, not lookalike sites)."
                    ],
                    "educational_tips": [
                        "Lookalike domains often swap letters or use .xyz/.info extensions to impersonate official agencies."
                    ],
                    "fact_check_links": [],
                    "fact_check_matches": [],
                    "data_mode": "sample_seed",
                    "created_at": now,
                },
                "sample_seed",
                now,
                "pib.gov.in",
                json.dumps(["Government Policy & Schemes"]),
            ),
        ]

        for item in examples:
            conn.execute(
                """
                INSERT INTO analyses (
                    analysis_type, title, input_preview, credibility_score,
                    credibility_label, css_class, payload_json, data_mode,
                    created_at, source_domain, topics_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    item[0],
                    item[1],
                    item[2],
                    item[3],
                    item[4],
                    item[5],
                    json.dumps(item[6]),
                    item[7],
                    item[8],
                    item[9],
                    item[10],
                ),
            )

    # ---------- Analysis CRUD & High-Speed Search ----------

    def save_analysis(
        self, payload: Dict[str, Any], *, content_hash: Optional[str] = None
    ) -> Dict[str, Any]:
        record_payload = dict(payload)
        created_at = record_payload.get("created_at") or _utcnow_iso()
        credibility = record_payload["credibility"]
        record_payload["created_at"] = created_at
        source_domain, dhash, sha256, topics_json = _extract_index_metadata(record_payload)
        serialized = json.dumps(record_payload, separators=(",", ":"))

        with self._lock, self.connect() as conn:
            cursor = conn.execute(
                """
                INSERT INTO analyses (
                    analysis_type, title, input_preview, credibility_score,
                    credibility_label, css_class, payload_json, data_mode,
                    created_at, content_hash, source_domain, dhash, sha256, topics_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    record_payload["analysis_type"],
                    record_payload["title"],
                    record_payload["input_preview"],
                    credibility["score"],
                    credibility["label"],
                    credibility["css_class"],
                    serialized,
                    record_payload.get("data_mode", "live_backend"),
                    created_at,
                    content_hash,
                    source_domain,
                    dhash,
                    sha256,
                    topics_json,
                ),
            )
            record_payload["id"] = cursor.lastrowid
        self._invalidate_read_caches()
        return record_payload

    def _build_filter_clauses(
        self,
        *,
        alias: str = "",
        analysis_type: Optional[str] = None,
        min_score: Optional[int] = None,
        max_score: Optional[int] = None,
        topic: Optional[str] = None,
    ) -> Tuple[List[str], List[Any]]:
        prefix = f"{alias}." if alias else ""
        clauses: List[str] = []
        params: List[Any] = []
        if analysis_type:
            clauses.append(f"{prefix}analysis_type = ?")
            params.append(analysis_type)
        if min_score is not None:
            clauses.append(f"{prefix}credibility_score >= ?")
            params.append(int(min_score))
        if max_score is not None:
            clauses.append(f"{prefix}credibility_score <= ?")
            params.append(int(max_score))
        if topic and topic.strip():
            clauses.append(f"LOWER(COALESCE({prefix}topics_json, '')) LIKE ? ESCAPE '\\'")
            params.append(f"%{_escape_like(topic.strip().lower())}%")
        return clauses, params

    def search_history_fast(
        self,
        *,
        limit: int = 20,
        offset: int = 0,
        analysis_type: Optional[str] = None,
        query: Optional[str] = None,
        min_score: Optional[int] = None,
        max_score: Optional[int] = None,
        topic: Optional[str] = None,
        sort: str = "newest",
        include_snippets: bool = False,
    ) -> Tuple[List[Dict[str, Any]], int, str, float]:
        """Search analysis history using FTS5 BM25 (with safe LIKE fallback) and micro-caching.

        Returns (items, total, engine, took_ms).
        """
        started = time.perf_counter()
        limit = max(1, min(100, limit))
        offset = max(0, offset)
        q_norm = (query or "").strip()
        cache_key = (
            limit,
            offset,
            analysis_type or "",
            q_norm.lower(),
            min_score,
            max_score,
            (topic or "").strip().lower(),
            sort,
            include_snippets,
        )

        with self._cache_lock:
            cached = self._search_cache.get(cache_key)
            if cached is not None:
                self._search_cache.move_to_end(cache_key)
                items_c, total_c, eng_c = cached
                took = round((time.perf_counter() - started) * 1000, 3)
                return list(items_c), total_c, f"{eng_c}+cache", took

        fts_expr = _build_fts_query(q_norm) if (self.fts_enabled and q_norm) else None
        engine = "index"
        items: List[Dict[str, Any]] = []
        total = 0

        if fts_expr:
            try:
                items, total = self._run_fts_search(
                    fts_expr=fts_expr,
                    limit=limit,
                    offset=offset,
                    analysis_type=analysis_type,
                    min_score=min_score,
                    max_score=max_score,
                    topic=topic,
                    sort=sort,
                    include_snippets=include_snippets,
                )
                engine = "fts5"
            except sqlite3.OperationalError:
                fts_expr = None

        if not fts_expr:
            items, total = self._run_like_search(
                query=q_norm,
                limit=limit,
                offset=offset,
                analysis_type=analysis_type,
                min_score=min_score,
                max_score=max_score,
                topic=topic,
                sort=sort,
                include_snippets=include_snippets,
            )
            engine = "like_fallback" if q_norm else "index"

        with self._cache_lock:
            if len(self._search_cache) >= _SEARCH_CACHE_MAX_SIZE:
                self._search_cache.popitem(last=False)
            self._search_cache[cache_key] = (list(items), total, engine)

        took_ms = round((time.perf_counter() - started) * 1000, 3)
        return items, total, engine, took_ms

    def _run_fts_search(
        self,
        *,
        fts_expr: str,
        limit: int,
        offset: int,
        analysis_type: Optional[str],
        min_score: Optional[int],
        max_score: Optional[int],
        topic: Optional[str],
        sort: str,
        include_snippets: bool,
    ) -> Tuple[List[Dict[str, Any]], int]:
        clauses, params = self._build_filter_clauses(
            alias="a",
            analysis_type=analysis_type,
            min_score=min_score,
            max_score=max_score,
            topic=topic,
        )
        where_clauses = ["analyses_fts MATCH ?", *clauses]
        where_params = [fts_expr, *params]
        where_sql = "WHERE " + " AND ".join(where_clauses)

        order_map = {
            "relevance": "bm25(analyses_fts, 3.0, 1.0, 2.5, 1.5) ASC, a.id DESC",
            "newest": "a.id DESC",
            "oldest": "a.id ASC",
            "score_asc": "a.credibility_score ASC, a.id DESC",
            "score_desc": "a.credibility_score DESC, a.id DESC",
        }
        order_sql = order_map.get(sort, order_map["newest"])

        snippet_col = (
            ", snippet(analyses_fts, 1, '', '', '...', 20) AS snippet"
            ", ROUND(-bm25(analyses_fts, 3.0, 1.0, 2.5, 1.5), 3) AS relevance_score"
            if include_snippets
            else ""
        )

        with self.connect() as conn:
            # SQLite FTS5 forbids bm25()/snippet() alongside window functions (COUNT(*) OVER()),
            # so execute the BM25-ranked query and lightweight count on the same persistent conn.
            rows = conn.execute(
                f"""
                SELECT a.id, a.analysis_type, a.title, a.input_preview, a.credibility_score,
                       a.credibility_label, a.css_class, a.data_mode, a.created_at, a.source_domain
                       {snippet_col}
                FROM analyses_fts
                JOIN analyses a ON a.id = analyses_fts.rowid
                {where_sql}
                ORDER BY {order_sql}
                LIMIT ? OFFSET ?
                """,
                [*where_params, limit, offset],
            ).fetchall()

            if not clauses and offset == 0 and len(rows) < limit:
                total = len(rows)
            elif not clauses:
                total = int(
                    conn.execute(
                        "SELECT COUNT(*) FROM analyses_fts WHERE analyses_fts MATCH ?",
                        (fts_expr,),
                    ).fetchone()[0]
                )
            elif offset == 0 and len(rows) < limit:
                total = len(rows)
            else:
                total = int(
                    conn.execute(
                        f"""
                        SELECT COUNT(*)
                        FROM analyses_fts
                        JOIN analyses a ON a.id = analyses_fts.rowid
                        {where_sql}
                        """,
                        where_params,
                    ).fetchone()[0]
                )

            return [dict(row) for row in rows], total

    def _run_like_search(
        self,
        *,
        query: str,
        limit: int,
        offset: int,
        analysis_type: Optional[str],
        min_score: Optional[int],
        max_score: Optional[int],
        topic: Optional[str],
        sort: str,
        include_snippets: bool,
    ) -> Tuple[List[Dict[str, Any]], int]:
        clauses, params = self._build_filter_clauses(
            analysis_type=analysis_type,
            min_score=min_score,
            max_score=max_score,
            topic=topic,
        )
        if query:
            like = f"%{_escape_like(query.lower())}%"
            clauses.append(
                "(LOWER(title) LIKE ? ESCAPE '\\' OR LOWER(input_preview) LIKE ? ESCAPE '\\' "
                "OR LOWER(COALESCE(source_domain, '')) LIKE ? ESCAPE '\\' "
                "OR LOWER(COALESCE(topics_json, '')) LIKE ? ESCAPE '\\')"
            )
            params.extend([like, like, like, like])
        where_sql = ("WHERE " + " AND ".join(clauses)) if clauses else ""

        order_map = {
            "newest": "id DESC",
            "oldest": "id ASC",
            "score_asc": "credibility_score ASC, id DESC",
            "score_desc": "credibility_score DESC, id DESC",
            "relevance": "id DESC",
        }
        order_sql = order_map.get(sort, "id DESC")

        with self.connect() as conn:
            rows = conn.execute(
                f"""
                SELECT id, analysis_type, title, input_preview, credibility_score,
                       credibility_label, css_class, data_mode, created_at, source_domain,
                       COUNT(*) OVER() AS _total_count
                FROM analyses
                {where_sql}
                ORDER BY {order_sql}
                LIMIT ? OFFSET ?
                """,
                [*params, limit, offset],
            ).fetchall()

            if rows:
                total = int(rows[0]["_total_count"])
                items = []
                for row in rows:
                    d = dict(row)
                    d.pop("_total_count", None)
                    if include_snippets:
                        d["snippet"] = (d.get("input_preview") or "")[:180]
                        d["relevance_score"] = None
                    items.append(d)
                return items, total

            if offset == 0:
                return [], 0

            total = int(
                conn.execute(f"SELECT COUNT(*) FROM analyses {where_sql}", params).fetchone()[0]
            )
            return [], total

    def search_history(
        self,
        *,
        limit: int = 20,
        offset: int = 0,
        analysis_type: Optional[str] = None,
        query: Optional[str] = None,
        min_score: Optional[int] = None,
        max_score: Optional[int] = None,
        topic: Optional[str] = None,
        sort: str = "newest",
    ) -> Tuple[List[Dict[str, Any]], int]:
        items, total, _engine, _took_ms = self.search_history_fast(
            limit=limit,
            offset=offset,
            analysis_type=analysis_type,
            query=query,
            min_score=min_score,
            max_score=max_score,
            topic=topic,
            sort=sort,
            include_snippets=False,
        )
        return items, total

    def suggest_search(self, query: str, *, limit: int = 8) -> Dict[str, Any]:
        """Ultra-fast autocomplete across FTS5 analyses, curated domains, and topics."""
        started = time.perf_counter()
        q = query.strip()
        q_lower = q.lower()
        limit = max(1, min(20, limit))

        items, total, engine, _ = self.search_history_fast(
            limit=limit,
            offset=0,
            query=q,
            sort="relevance" if q else "newest",
            include_snippets=True,
        )

        domains: List[Dict[str, str]] = []
        topics: List[str] = []
        if q_lower:
            for domain, (rating, status, category) in _SORTED_DOMAIN_REPUTATION:
                if q_lower in domain:
                    domains.append(
                        {
                            "domain": domain,
                            "credibility_rating": rating,
                            "verification_status": status,
                            "source_category": category,
                        }
                    )
                    if len(domains) >= 5:
                        break
            topics = [t for t in _KNOWN_TOPICS if q_lower in t.lower()][:4]

        took_ms = round((time.perf_counter() - started) * 1000, 3)
        return {
            "query": q,
            "analyses": items,
            "total_analyses": total,
            "domains": domains,
            "topics": topics,
            "engine": engine,
            "took_ms": took_ms,
        }

    def list_history(
        self, *, limit: int = 20, analysis_type: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        items, _ = self.search_history(limit=limit, analysis_type=analysis_type)
        return items

    def get_analysis(self, record_id: int) -> Optional[Dict[str, Any]]:
        with self.connect() as conn:
            row = conn.execute(
                "SELECT id, payload_json FROM analyses WHERE id = ?", (record_id,)
            ).fetchone()
        if not row:
            return None
        payload = json.loads(row["payload_json"])
        payload["id"] = int(row["id"])
        return payload

    def delete_analysis(self, record_id: int) -> bool:
        with self._lock, self.connect() as conn:
            cursor = conn.execute("DELETE FROM analyses WHERE id = ?", (record_id,))
            deleted = cursor.rowcount > 0
        if deleted:
            self._invalidate_read_caches()
        return deleted

    def export_rows(
        self, *, analysis_type: Optional[str] = None, limit: int = 500
    ) -> List[Dict[str, Any]]:
        limit = max(1, min(2000, limit))
        clauses, params = self._build_filter_clauses(analysis_type=analysis_type)
        where_sql = ("WHERE " + " AND ".join(clauses)) if clauses else ""
        with self.connect() as conn:
            rows = conn.execute(
                f"""
                SELECT id, analysis_type, title, input_preview, credibility_score,
                       credibility_label, data_mode, source_domain, created_at
                FROM analyses
                {where_sql}
                ORDER BY id DESC
                LIMIT ?
                """,
                [*params, limit],
            ).fetchall()
        return [dict(row) for row in rows]

    # ---------- Image Duplicate Detection ----------

    def find_similar_images(
        self, *, sha256: str, dhash: str, max_distance: int = 6, limit: int = 5
    ) -> List[Dict[str, Any]]:
        """Find exact SHA-256 (O(log N) indexed) or visually near-duplicate images (dHash)."""
        matches: List[Dict[str, Any]] = []
        seen_ids: set[int] = set()

        with self.connect() as conn:
            if sha256:
                exact_rows = conn.execute(
                    """
                    SELECT id, title, credibility_score, credibility_label, created_at
                    FROM analyses
                    WHERE analysis_type = 'image' AND sha256 = ?
                    ORDER BY id DESC
                    LIMIT ?
                    """,
                    (sha256, limit),
                ).fetchall()
                for row in exact_rows:
                    seen_ids.add(int(row["id"]))
                    matches.append(
                        {
                            "id": row["id"],
                            "title": row["title"],
                            "match_type": "exact",
                            "hamming_distance": 0,
                            "credibility_score": row["credibility_score"],
                            "credibility_label": row["credibility_label"],
                            "created_at": row["created_at"],
                        }
                    )

            if dhash and len(matches) < limit:
                dhash_rows = conn.execute(
                    """
                    SELECT id, title, credibility_score, credibility_label, created_at, dhash
                    FROM analyses
                    WHERE analysis_type = 'image' AND dhash IS NOT NULL
                    ORDER BY id DESC
                    LIMIT 250
                    """
                ).fetchall()
                for row in dhash_rows:
                    rid = int(row["id"])
                    if rid in seen_ids:
                        continue
                    dist = hamming_distance_hex(dhash, row["dhash"])
                    if dist <= max_distance:
                        matches.append(
                            {
                                "id": rid,
                                "title": row["title"],
                                "match_type": "near_duplicate",
                                "hamming_distance": dist,
                                "credibility_score": row["credibility_score"],
                                "credibility_label": row["credibility_label"],
                                "created_at": row["created_at"],
                            }
                        )

        matches.sort(
            key=lambda m: (0 if m["match_type"] == "exact" else 1, m["hamming_distance"], -m["id"])
        )
        return matches[:limit]

    # ---------- Feedback ----------

    def add_feedback(
        self, analysis_id: int, verdict: str, comment: Optional[str] = None
    ) -> Optional[Dict[str, Any]]:
        created_at = _utcnow_iso()
        with self._lock, self.connect() as conn:
            exists = conn.execute("SELECT 1 FROM analyses WHERE id = ?", (analysis_id,)).fetchone()
            if not exists:
                return None
            cursor = conn.execute(
                """
                INSERT INTO feedback (analysis_id, verdict, comment, created_at)
                VALUES (?, ?, ?, ?)
                """,
                (analysis_id, verdict, comment, created_at),
            )
            result = {
                "id": cursor.lastrowid,
                "analysis_id": analysis_id,
                "verdict": verdict,
                "comment": comment,
                "created_at": created_at,
            }
        self._invalidate_read_caches(clear_monitoring=True, clear_search=False)
        return result

    def list_feedback(self, analysis_id: int) -> List[Dict[str, Any]]:
        with self.connect() as conn:
            rows = conn.execute(
                """
                SELECT id, analysis_id, verdict, comment, created_at
                FROM feedback
                WHERE analysis_id = ?
                ORDER BY id DESC
                """,
                (analysis_id,),
            ).fetchall()
        return [dict(row) for row in rows]

    # ---------- Two-Tier Analysis TTL Cache (L1 RAM LRU + L2 SQLite) ----------

    def _l1_put(self, cache_key: str, expires_at: float, serialized: str) -> None:
        with self._cache_lock:
            if cache_key in self._l1_cache:
                self._l1_cache.move_to_end(cache_key)
            self._l1_cache[cache_key] = (expires_at, serialized)
            while len(self._l1_cache) > _L1_CACHE_MAX_SIZE:
                self._l1_cache.popitem(last=False)

    def get_cache(self, cache_key: str) -> Optional[Dict[str, Any]]:
        if settings.cache_ttl_seconds <= 0:
            return None
        now = time.time()

        # L1 fast path: zero disk I/O, zero SQLite write lock
        with self._cache_lock:
            l1_entry = self._l1_cache.get(cache_key)
            if l1_entry is not None:
                expires_at, serialized = l1_entry
                if expires_at > now:
                    self._l1_cache.move_to_end(cache_key)
                    self._l1_hits += 1
                    return json.loads(serialized)
                del self._l1_cache[cache_key]

        # L2 SQLite fallback
        with self._lock, self.connect() as conn:
            row = conn.execute(
                "SELECT payload_json, expires_at FROM analysis_cache WHERE cache_key = ?",
                (cache_key,),
            ).fetchone()
            if not row:
                with self._cache_lock:
                    self._cache_misses += 1
                return None
            expires_at = float(row["expires_at"])
            if expires_at <= now:
                conn.execute("DELETE FROM analysis_cache WHERE cache_key = ?", (cache_key,))
                with self._cache_lock:
                    self._cache_misses += 1
                return None
            conn.execute(
                "UPDATE analysis_cache SET hit_count = hit_count + 1 WHERE cache_key = ?",
                (cache_key,),
            )
            serialized = str(row["payload_json"])

        with self._cache_lock:
            self._l2_hits += 1
        self._l1_put(cache_key, expires_at, serialized)
        return json.loads(serialized)

    def set_cache(
        self, cache_key: str, analysis_type: str, payload: Dict[str, Any], ttl_seconds: Optional[int] = None
    ) -> None:
        ttl = settings.cache_ttl_seconds if ttl_seconds is None else ttl_seconds
        if ttl <= 0:
            return
        now = time.time()
        expires_at = now + ttl
        serialized = json.dumps(payload, separators=(",", ":"))
        with self._lock, self.connect() as conn:
            conn.execute("DELETE FROM analysis_cache WHERE expires_at <= ?", (now,))
            conn.execute(
                """
                INSERT OR REPLACE INTO analysis_cache (
                    cache_key, analysis_type, payload_json, created_at, expires_at, hit_count
                ) VALUES (?, ?, ?, ?, ?, 0)
                """,
                (cache_key, analysis_type, serialized, now, expires_at),
            )
        self._l1_put(cache_key, expires_at, serialized)
        self._invalidate_read_caches(clear_monitoring=True, clear_search=False)

    def clear_cache(self) -> int:
        with self._lock, self.connect() as conn:
            cursor = conn.execute("DELETE FROM analysis_cache")
            removed = cursor.rowcount
        with self._cache_lock:
            self._l1_cache.clear()
            self._l1_hits = 0
            self._l2_hits = 0
            self._cache_misses = 0
            self._monitoring_cache = None
        return removed

    def _query_cache_stats(self, conn: sqlite3.Connection) -> Dict[str, Any]:
        now = time.time()
        row = conn.execute(
            """
            SELECT
                COUNT(*) AS entries,
                COALESCE(SUM(CASE WHEN expires_at > ? THEN 1 ELSE 0 END), 0) AS active_entries,
                COALESCE(SUM(hit_count), 0) AS l2_db_hits
            FROM analysis_cache
            """,
            (now,),
        ).fetchone()
        with self._cache_lock:
            l1_entries = sum(1 for exp, _ in self._l1_cache.values() if exp > now)
            l1_hits = self._l1_hits
            l2_hits = self._l2_hits
            misses = self._cache_misses
        total_hits = max(int(row["l2_db_hits"]), l2_hits) + l1_hits
        total_lookups = total_hits + misses
        hit_rate = round((total_hits / total_lookups) * 100, 1) if total_lookups > 0 else 0.0
        return {
            "entries": int(row["entries"]),
            "active_entries": int(row["active_entries"]),
            "l1_entries": l1_entries,
            "l1_hits": l1_hits,
            "l2_hits": int(row["l2_db_hits"]),
            "misses": misses,
            "total_hits": total_hits,
            "hit_rate_pct": hit_rate,
            "ttl_seconds": settings.cache_ttl_seconds,
        }

    def get_cache_stats(self) -> Dict[str, Any]:
        with self.connect() as conn:
            return self._query_cache_stats(conn)

    # ---------- Monitoring & Analytics (Single-Connection, Single-Scan + TTL Cached) ----------

    def get_monitoring_summary(self) -> Dict[str, Any]:
        now_mono = time.monotonic()
        with self._cache_lock:
            cached = self._monitoring_cache
            if cached is not None and cached[0] > now_mono:
                return cached[1]

        with self.connect() as conn:
            # Combined single-scan aggregate for totals + 5-tier score distribution
            agg = conn.execute(
                """
                SELECT
                    COUNT(*) AS total,
                    COALESCE(SUM(CASE WHEN credibility_score >= 75 THEN 1 ELSE 0 END), 0) AS verified,
                    COALESCE(SUM(CASE WHEN credibility_score >= 50 AND credibility_score < 75 THEN 1 ELSE 0 END), 0) AS mixed,
                    COALESCE(SUM(CASE WHEN credibility_score < 50 THEN 1 ELSE 0 END), 0) AS flagged,
                    COALESCE(AVG(credibility_score), 0) AS avg_score,
                    COALESCE(SUM(CASE WHEN credibility_score >= 90 THEN 1 ELSE 0 END), 0) AS verified_true,
                    COALESCE(SUM(CASE WHEN credibility_score >= 75 AND credibility_score < 90 THEN 1 ELSE 0 END), 0) AS likely_true,
                    COALESCE(SUM(CASE WHEN credibility_score >= 25 AND credibility_score < 50 THEN 1 ELSE 0 END), 0) AS likely_false,
                    COALESCE(SUM(CASE WHEN credibility_score < 25 THEN 1 ELSE 0 END), 0) AS verified_false
                FROM analyses
                """
            ).fetchone()

            breakdown_rows = conn.execute(
                "SELECT analysis_type, COUNT(*) AS count FROM analyses GROUP BY analysis_type"
            ).fetchall()

            flagged_domains_rows = conn.execute(
                """
                SELECT source_domain, COUNT(*) AS count, ROUND(AVG(credibility_score), 1) AS avg_score
                FROM analyses
                WHERE source_domain IS NOT NULL AND credibility_score < 55
                GROUP BY source_domain
                ORDER BY count DESC, avg_score ASC
                LIMIT 5
                """
            ).fetchall()

            topic_rows = conn.execute(
                "SELECT topics_json FROM analyses WHERE topics_json IS NOT NULL ORDER BY id DESC LIMIT 500"
            ).fetchall()

            daily_rows = conn.execute(
                """
                SELECT SUBSTR(created_at, 1, 10) AS day, COUNT(*) AS count, ROUND(AVG(credibility_score), 1) AS avg_score
                FROM analyses
                GROUP BY day
                ORDER BY day DESC
                LIMIT 14
                """
            ).fetchall()

            feedback_rows = conn.execute(
                "SELECT verdict, COUNT(*) AS count FROM feedback GROUP BY verdict"
            ).fetchall()

            recent_rows = conn.execute(
                """
                SELECT id, analysis_type, title, input_preview, credibility_score,
                       credibility_label, css_class, data_mode, created_at, source_domain
                FROM analyses
                ORDER BY id DESC
                LIMIT 8
                """
            ).fetchall()

            cache_stats = self._query_cache_stats(conn)

        topic_counter: Counter[str] = Counter()
        for r in topic_rows:
            try:
                topics = json.loads(r["topics_json"])
                if isinstance(topics, list):
                    for t in topics:
                        if t:
                            topic_counter[str(t)] += 1
            except (json.JSONDecodeError, TypeError):
                continue

        daily_map = {
            row["day"]: {"date": row["day"], "count": int(row["count"]), "avg_score": float(row["avg_score"])}
            for row in daily_rows
        }
        today = datetime.now(timezone.utc).date()
        daily_activity = [
            daily_map.get(
                (today - timedelta(days=delta)).isoformat(),
                {"date": (today - timedelta(days=delta)).isoformat(), "count": 0, "avg_score": 0.0},
            )
            for delta in range(6, -1, -1)
        ]

        summary = {
            "total_analyses": int(agg["total"]),
            "verified_count": int(agg["verified"]),
            "mixed_count": int(agg["mixed"]),
            "flagged_count": int(agg["flagged"]),
            "average_score": round(float(agg["avg_score"]), 1),
            "source_count": len(TRUSTED_FACT_CHECKERS),
            "type_breakdown": {row["analysis_type"]: int(row["count"]) for row in breakdown_rows},
            "recent_alerts": [dict(r) for r in recent_rows],
            "score_distribution": {
                "verified_true": int(agg["verified_true"]),
                "likely_true": int(agg["likely_true"]),
                "mixed": int(agg["mixed"]),
                "likely_false": int(agg["likely_false"]),
                "verified_false": int(agg["verified_false"]),
            },
            "top_flagged_domains": [
                {
                    "domain": r["source_domain"],
                    "count": int(r["count"]),
                    "avg_score": float(r["avg_score"]),
                }
                for r in flagged_domains_rows
            ],
            "top_topics": [
                {"topic": topic, "count": count} for topic, count in topic_counter.most_common(6)
            ],
            "daily_activity": daily_activity,
            "feedback_summary": {r["verdict"]: int(r["count"]) for r in feedback_rows},
            "cache_stats": cache_stats,
        }

        with self._cache_lock:
            self._monitoring_cache = (time.monotonic() + _MONITORING_CACHE_TTL, summary)
        return summary


db = Database()
