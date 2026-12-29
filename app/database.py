"""SQLite persistence for analysis history, caching, feedback, and monitoring analytics."""

from __future__ import annotations

import hashlib
import json
import sqlite3
import threading
import time
from collections import Counter
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, Iterator, List, Optional, Tuple
from urllib.parse import urlparse

from app.config import TRUSTED_FACT_CHECKERS, settings

SCHEMA_VERSION = 2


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


class Database:
    def __init__(self, db_path: Path | None = None, *, allow_seeding: bool | None = None) -> None:
        self.db_path = Path(db_path) if db_path else settings.db_path
        self.allow_seeding = settings.allow_seeding if allow_seeding is None else allow_seeding
        self._lock = threading.RLock()
        self.init_db()

    @contextmanager
    def connect(self) -> Iterator[sqlite3.Connection]:
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(self.db_path, timeout=15.0, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode = WAL")
        conn.execute("PRAGMA synchronous = NORMAL")
        conn.execute("PRAGMA foreign_keys = ON")
        conn.execute("PRAGMA busy_timeout = 5000")
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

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

            conn.execute(
                "INSERT OR IGNORE INTO schema_migrations (version, applied_at) VALUES (?, ?)",
                (SCHEMA_VERSION, _utcnow_iso()),
            )

            if self.allow_seeding:
                self._seed_examples_if_empty(conn)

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
            cursor = conn.execute(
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
            payload = item[6]
            payload["id"] = cursor.lastrowid
            conn.execute(
                "UPDATE analyses SET payload_json = ? WHERE id = ?",
                (json.dumps(payload), cursor.lastrowid),
            )

    # ---------- Analysis CRUD & Search ----------

    def save_analysis(
        self, payload: Dict[str, Any], *, content_hash: Optional[str] = None
    ) -> Dict[str, Any]:
        record_payload = dict(payload)
        created_at = record_payload.get("created_at") or _utcnow_iso()
        credibility = record_payload["credibility"]
        record_payload["created_at"] = created_at
        source_domain, dhash, sha256, topics_json = _extract_index_metadata(record_payload)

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
                    json.dumps(record_payload),
                    record_payload.get("data_mode", "live_backend"),
                    created_at,
                    content_hash,
                    source_domain,
                    dhash,
                    sha256,
                    topics_json,
                ),
            )
            record_id = cursor.lastrowid
            record_payload["id"] = record_id
            conn.execute(
                "UPDATE analyses SET payload_json = ? WHERE id = ?",
                (json.dumps(record_payload), record_id),
            )
        return record_payload

    def _build_history_where(
        self,
        *,
        analysis_type: Optional[str] = None,
        query: Optional[str] = None,
        min_score: Optional[int] = None,
        max_score: Optional[int] = None,
    ) -> Tuple[str, List[Any]]:
        clauses: List[str] = []
        params: List[Any] = []
        if analysis_type:
            clauses.append("analysis_type = ?")
            params.append(analysis_type)
        if query and query.strip():
            like = f"%{query.strip().lower()}%"
            clauses.append("(LOWER(title) LIKE ? OR LOWER(input_preview) LIKE ? OR LOWER(COALESCE(source_domain, '')) LIKE ?)")
            params.extend([like, like, like])
        if min_score is not None:
            clauses.append("credibility_score >= ?")
            params.append(int(min_score))
        if max_score is not None:
            clauses.append("credibility_score <= ?")
            params.append(int(max_score))
        where_sql = ("WHERE " + " AND ".join(clauses)) if clauses else ""
        return where_sql, params

    def search_history(
        self,
        *,
        limit: int = 20,
        offset: int = 0,
        analysis_type: Optional[str] = None,
        query: Optional[str] = None,
        min_score: Optional[int] = None,
        max_score: Optional[int] = None,
        sort: str = "newest",
    ) -> Tuple[List[Dict[str, Any]], int]:
        limit = max(1, min(100, limit))
        offset = max(0, offset)
        order_map = {
            "newest": "id DESC",
            "oldest": "id ASC",
            "score_asc": "credibility_score ASC, id DESC",
            "score_desc": "credibility_score DESC, id DESC",
        }
        order_sql = order_map.get(sort, "id DESC")
        where_sql, params = self._build_history_where(
            analysis_type=analysis_type,
            query=query,
            min_score=min_score,
            max_score=max_score,
        )

        with self.connect() as conn:
            total = int(
                conn.execute(f"SELECT COUNT(*) FROM analyses {where_sql}", params).fetchone()[0]
            )
            rows = conn.execute(
                f"""
                SELECT id, analysis_type, title, input_preview, credibility_score,
                       credibility_label, css_class, data_mode, created_at, source_domain
                FROM analyses
                {where_sql}
                ORDER BY {order_sql}
                LIMIT ? OFFSET ?
                """,
                [*params, limit, offset],
            ).fetchall()
        return [dict(row) for row in rows], total

    def list_history(
        self, *, limit: int = 20, analysis_type: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        items, _ = self.search_history(limit=limit, analysis_type=analysis_type)
        return items

    def get_analysis(self, record_id: int) -> Optional[Dict[str, Any]]:
        with self.connect() as conn:
            row = conn.execute(
                "SELECT payload_json FROM analyses WHERE id = ?", (record_id,)
            ).fetchone()
        if not row:
            return None
        return json.loads(row["payload_json"])

    def delete_analysis(self, record_id: int) -> bool:
        with self._lock, self.connect() as conn:
            cursor = conn.execute("DELETE FROM analyses WHERE id = ?", (record_id,))
            return cursor.rowcount > 0

    def export_rows(
        self, *, analysis_type: Optional[str] = None, limit: int = 500
    ) -> List[Dict[str, Any]]:
        limit = max(1, min(2000, limit))
        where_sql, params = self._build_history_where(analysis_type=analysis_type)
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
        """Find exact SHA-256 or visually near-duplicate images (via dHash Hamming distance)."""
        matches: List[Dict[str, Any]] = []
        with self.connect() as conn:
            rows = conn.execute(
                """
                SELECT id, title, credibility_score, credibility_label, created_at, sha256, dhash
                FROM analyses
                WHERE analysis_type = 'image' AND (sha256 IS NOT NULL OR dhash IS NOT NULL)
                ORDER BY id DESC
                LIMIT 250
                """
            ).fetchall()

        for row in rows:
            if sha256 and row["sha256"] == sha256:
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
            elif dhash and row["dhash"]:
                dist = hamming_distance_hex(dhash, row["dhash"])
                if dist <= max_distance:
                    matches.append(
                        {
                            "id": row["id"],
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
            return {
                "id": cursor.lastrowid,
                "analysis_id": analysis_id,
                "verdict": verdict,
                "comment": comment,
                "created_at": created_at,
            }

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

    # ---------- Analysis TTL Cache ----------

    def get_cache(self, cache_key: str) -> Optional[Dict[str, Any]]:
        if settings.cache_ttl_seconds <= 0:
            return None
        now = time.time()
        with self._lock, self.connect() as conn:
            row = conn.execute(
                "SELECT payload_json, expires_at FROM analysis_cache WHERE cache_key = ?",
                (cache_key,),
            ).fetchone()
            if not row:
                return None
            if float(row["expires_at"]) <= now:
                conn.execute("DELETE FROM analysis_cache WHERE cache_key = ?", (cache_key,))
                return None
            conn.execute(
                "UPDATE analysis_cache SET hit_count = hit_count + 1 WHERE cache_key = ?",
                (cache_key,),
            )
            return json.loads(row["payload_json"])

    def set_cache(
        self, cache_key: str, analysis_type: str, payload: Dict[str, Any], ttl_seconds: Optional[int] = None
    ) -> None:
        ttl = settings.cache_ttl_seconds if ttl_seconds is None else ttl_seconds
        if ttl <= 0:
            return
        now = time.time()
        with self._lock, self.connect() as conn:
            # Opportunistically purge expired rows
            conn.execute("DELETE FROM analysis_cache WHERE expires_at <= ?", (now,))
            conn.execute(
                """
                INSERT OR REPLACE INTO analysis_cache (
                    cache_key, analysis_type, payload_json, created_at, expires_at, hit_count
                ) VALUES (?, ?, ?, ?, ?, 0)
                """,
                (cache_key, analysis_type, json.dumps(payload), now, now + ttl),
            )

    def clear_cache(self) -> int:
        with self._lock, self.connect() as conn:
            cursor = conn.execute("DELETE FROM analysis_cache")
            return cursor.rowcount

    def get_cache_stats(self) -> Dict[str, Any]:
        now = time.time()
        with self.connect() as conn:
            row = conn.execute(
                """
                SELECT
                    COUNT(*) AS entries,
                    COALESCE(SUM(CASE WHEN expires_at > ? THEN 1 ELSE 0 END), 0) AS active_entries,
                    COALESCE(SUM(hit_count), 0) AS total_hits
                FROM analysis_cache
                """,
                (now,),
            ).fetchone()
        return {
            "entries": int(row["entries"]),
            "active_entries": int(row["active_entries"]),
            "total_hits": int(row["total_hits"]),
            "ttl_seconds": settings.cache_ttl_seconds,
        }

    # ---------- Monitoring & Analytics ----------

    def get_monitoring_summary(self) -> Dict[str, Any]:
        with self.connect() as conn:
            totals = conn.execute(
                """
                SELECT
                    COUNT(*) AS total,
                    COALESCE(SUM(CASE WHEN credibility_score >= 75 THEN 1 ELSE 0 END), 0) AS verified,
                    COALESCE(SUM(CASE WHEN credibility_score >= 50 AND credibility_score < 75 THEN 1 ELSE 0 END), 0) AS mixed,
                    COALESCE(SUM(CASE WHEN credibility_score < 50 THEN 1 ELSE 0 END), 0) AS flagged,
                    COALESCE(AVG(credibility_score), 0) AS avg_score
                FROM analyses
                """
            ).fetchone()

            dist_row = conn.execute(
                """
                SELECT
                    COALESCE(SUM(CASE WHEN credibility_score >= 90 THEN 1 ELSE 0 END), 0) AS verified_true,
                    COALESCE(SUM(CASE WHEN credibility_score >= 75 AND credibility_score < 90 THEN 1 ELSE 0 END), 0) AS likely_true,
                    COALESCE(SUM(CASE WHEN credibility_score >= 50 AND credibility_score < 75 THEN 1 ELSE 0 END), 0) AS mixed,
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

        # Ensure continuous last 7 days for chart friendliness when records exist
        daily_map = {row["day"]: {"date": row["day"], "count": int(row["count"]), "avg_score": float(row["avg_score"])} for row in daily_rows}
        today = datetime.now(timezone.utc).date()
        daily_activity = []
        for delta in range(6, -1, -1):
            d_str = (today - timedelta(days=delta)).isoformat()
            daily_activity.append(daily_map.get(d_str, {"date": d_str, "count": 0, "avg_score": 0.0}))

        breakdown = {row["analysis_type"]: int(row["count"]) for row in breakdown_rows}
        recent = self.list_history(limit=8)

        return {
            "total_analyses": int(totals["total"]),
            "verified_count": int(totals["verified"]),
            "mixed_count": int(totals["mixed"]),
            "flagged_count": int(totals["flagged"]),
            "average_score": round(float(totals["avg_score"]), 1),
            "source_count": len(TRUSTED_FACT_CHECKERS),
            "type_breakdown": breakdown,
            "recent_alerts": recent,
            "score_distribution": {
                "verified_true": int(dist_row["verified_true"]),
                "likely_true": int(dist_row["likely_true"]),
                "mixed": int(dist_row["mixed"]),
                "likely_false": int(dist_row["likely_false"]),
                "verified_false": int(dist_row["verified_false"]),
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
            "cache_stats": self.get_cache_stats(),
        }


db = Database()
