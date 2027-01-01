"""SQLite maintenance utility for Vero (status, backup, vacuum, cache cleanup)."""

from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.database import db  # noqa: E402


def cmd_status() -> int:
    info = {
        "db_path": str(db.db_path),
        "exists": db.db_path.exists(),
        "size_bytes": db.db_path.stat().st_size if db.db_path.exists() else 0,
        "schema_version": db.get_schema_version(),
        "healthy": db.ping(),
        "cache": db.get_cache_stats(),
        "summary": {
            k: v
            for k, v in db.get_monitoring_summary().items()
            if k in {"total_analyses", "verified_count", "mixed_count", "flagged_count", "average_score"}
        },
    }
    print(json.dumps(info, indent=2))
    return 0


def cmd_backup(dest: str) -> int:
    target = Path(dest)
    target.parent.mkdir(parents=True, exist_ok=True)
    with db.connect() as src:
        dst = sqlite3.connect(target)
        try:
            src.backup(dst)
        finally:
            dst.close()
    print(f"Backup written to {target} ({target.stat().st_size} bytes)")
    return 0


def cmd_vacuum() -> int:
    with db.connect() as conn:
        conn.execute("VACUUM")
        conn.execute("ANALYZE")
    print(f"Vacuumed and analyzed {db.db_path}")
    return 0


def cmd_clear_cache() -> int:
    removed = db.clear_cache()
    print(f"Cleared {removed} cache entr{'y' if removed == 1 else 'ies'}")
    return 0


def cmd_rebuild_search() -> int:
    ok = db.rebuild_search_index()
    print("Rebuilt and optimized FTS5 search index" if ok else "FTS5 search index is unavailable")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Vero SQLite maintenance tool")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("status", help="Show database health, size, schema version, and counts")
    p_bak = sub.add_parser("backup", help="Create a consistent online SQLite backup")
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    p_bak.add_argument("--output", default=str(ROOT / "data" / f"vero-backup-{stamp}.db"))
    sub.add_parser("vacuum", help="Run VACUUM and ANALYZE on the SQLite database")
    sub.add_parser("clear-cache", help="Clear cached analysis entries")
    sub.add_parser("rebuild-search", help="Rebuild and optimize the SQLite FTS5 search index")

    args = parser.parse_args()
    if args.command == "status":
        return cmd_status()
    if args.command == "backup":
        return cmd_backup(args.output)
    if args.command == "vacuum":
        return cmd_vacuum()
    if args.command == "clear-cache":
        return cmd_clear_cache()
    if args.command == "rebuild-search":
        return cmd_rebuild_search()
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
