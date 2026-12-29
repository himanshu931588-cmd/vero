"""SQLite persistence for analysis history and live monitoring."""

from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterator, List, Optional

from app.config import TRUSTED_FACT_CHECKERS, settings


def _utcnow_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class Database:
    def __init__(self, db_path: Path | None = None) -> None:
        self.db_path = Path(db_path) if db_path else settings.db_path
        self.init_db()

    @contextmanager
    def connect(self) -> Iterator[sqlite3.Connection]:
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def init_db(self) -> None:
        with self.connect() as conn:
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
                    created_at TEXT NOT NULL
                )
                """
            )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_analyses_created_at ON analyses (created_at DESC)"
            )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_analyses_type ON analyses (analysis_type)"
            )
            self._seed_examples_if_empty(conn)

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
            ),
        ]

        for item in examples:
            cursor = conn.execute(
                """
                INSERT INTO analyses (
                    analysis_type, title, input_preview, credibility_score,
                    credibility_label, css_class, payload_json, data_mode, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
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
                ),
            )
            payload = item[6]
            payload["id"] = cursor.lastrowid
            conn.execute(
                "UPDATE analyses SET payload_json = ? WHERE id = ?",
                (json.dumps(payload), cursor.lastrowid),
            )

    def save_analysis(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        created_at = payload.get("created_at") or _utcnow_iso()
        credibility = payload["credibility"]
        payload["created_at"] = created_at

        with self.connect() as conn:
            cursor = conn.execute(
                """
                INSERT INTO analyses (
                    analysis_type, title, input_preview, credibility_score,
                    credibility_label, css_class, payload_json, data_mode, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    payload["analysis_type"],
                    payload["title"],
                    payload["input_preview"],
                    credibility["score"],
                    credibility["label"],
                    credibility["css_class"],
                    json.dumps(payload),
                    payload.get("data_mode", "live_backend"),
                    created_at,
                ),
            )
            record_id = cursor.lastrowid
            payload["id"] = record_id
            conn.execute(
                "UPDATE analyses SET payload_json = ? WHERE id = ?",
                (json.dumps(payload), record_id),
            )
        return payload

    def list_history(
        self, *, limit: int = 20, analysis_type: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        limit = max(1, min(100, limit))
        with self.connect() as conn:
            if analysis_type:
                rows = conn.execute(
                    """
                    SELECT id, analysis_type, title, input_preview, credibility_score,
                           credibility_label, css_class, data_mode, created_at
                    FROM analyses
                    WHERE analysis_type = ?
                    ORDER BY id DESC
                    LIMIT ?
                    """,
                    (analysis_type, limit),
                ).fetchall()
            else:
                rows = conn.execute(
                    """
                    SELECT id, analysis_type, title, input_preview, credibility_score,
                           credibility_label, css_class, data_mode, created_at
                    FROM analyses
                    ORDER BY id DESC
                    LIMIT ?
                    """,
                    (limit,),
                ).fetchall()
        return [dict(row) for row in rows]

    def get_analysis(self, record_id: int) -> Optional[Dict[str, Any]]:
        with self.connect() as conn:
            row = conn.execute(
                "SELECT payload_json FROM analyses WHERE id = ?", (record_id,)
            ).fetchone()
        if not row:
            return None
        return json.loads(row["payload_json"])

    def delete_analysis(self, record_id: int) -> bool:
        with self.connect() as conn:
            cursor = conn.execute("DELETE FROM analyses WHERE id = ?", (record_id,))
            return cursor.rowcount > 0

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
            breakdown_rows = conn.execute(
                "SELECT analysis_type, COUNT(*) AS count FROM analyses GROUP BY analysis_type"
            ).fetchall()

        breakdown = {row["analysis_type"]: row["count"] for row in breakdown_rows}
        recent = self.list_history(limit=8)

        return {
            "total_analyses": totals["total"],
            "verified_count": totals["verified"],
            "mixed_count": totals["mixed"],
            "flagged_count": totals["flagged"],
            "average_score": round(float(totals["avg_score"]), 1),
            "source_count": len(TRUSTED_FACT_CHECKERS),
            "type_breakdown": breakdown,
            "recent_alerts": recent,
        }


db = Database()
