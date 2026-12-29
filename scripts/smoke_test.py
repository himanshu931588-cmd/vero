"""Offline Python smoke test for all Vero analysis modules."""

from __future__ import annotations

import asyncio
import sys
import tempfile
import time
from pathlib import Path
from typing import Callable, List, Tuple

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.database import Database  # noqa: E402
from app.services.domain_intel import inspect_domain_structure  # noqa: E402
from app.services.factcheck import lookup_domain_reputation  # noqa: E402
from app.services.news import analyze_news  # noqa: E402
from app.services.readability import analyze_readability, extractive_summary  # noqa: E402
from app.services.reporting import render_html_report, render_markdown_report  # noqa: E402
from app.services.similarity import compare_texts  # noqa: E402
from app.services.social import analyze_social  # noqa: E402


def _run_check(name: str, fn: Callable[[], None]) -> Tuple[str, bool, float, str]:
    t0 = time.perf_counter()
    try:
        fn()
        return name, True, (time.perf_counter() - t0) * 1000, "ok"
    except Exception as exc:
        return name, False, (time.perf_counter() - t0) * 1000, str(exc)


def main() -> int:
    checks: List[Tuple[str, Callable[[], None]]] = [
        (
            "readability",
            lambda: (
                analyze_readability("Official data shows inflation fell to 4.2 percent this year."),
                extractive_summary("First sentence reports policy. Second sentence provides detail. Third sentence concludes."),
            ),
        ),
        (
            "similarity",
            lambda: assert_true(
                compare_texts(
                    "Forward this message to 10 groups or account gets deleted tonight",
                    "Share this message to 10 groups or account gets deleted tonight",
                )["combined_score"]
                > 0.5
            ),
        ),
        (
            "domain_intel",
            lambda: assert_true(inspect_domain_structure("pib.gov.in.free-claim-bonus.xyz")["structural_risk"] == "High"),
        ),
        (
            "domain_reputation",
            lambda: assert_true(lookup_domain_reputation("reutrs.com")["impersonated_domain"] == "reuters.com"),
        ),
        (
            "news_analyzer",
            lambda: assert_true(
                asyncio.run(
                    analyze_news(
                        "text",
                        "According to an official PIB press release, no new currency deadline was announced today.",
                    )
                )["credibility"]["score"]
                >= 60
            ),
        ),
        (
            "social_analyzer",
            lambda: assert_true(
                asyncio.run(
                    analyze_social(
                        "whatsapp",
                        "URGENT!! Share OTP and click https://bit.ly/free-kyc or bank account blocked!",
                    )
                )["details"]["chain_analysis"]["risk_level"]
                == "High"
            ),
        ),
        (
            "database_and_reports",
            _check_db_and_reports,
        ),
    ]

    failures = 0
    print(f"{'CHECK':<24} {'STATUS':<8} {'MS':>8}  DETAIL")
    print("-" * 64)
    for name, fn in checks:
        label, ok, ms, detail = _run_check(name, fn)
        status = "PASS" if ok else "FAIL"
        if not ok:
            failures += 1
        print(f"{label:<24} {status:<8} {ms:8.2f}  {detail}")

    return 1 if failures else 0


def assert_true(cond: bool) -> None:
    if not cond:
        raise AssertionError("Smoke assertion failed")


def _check_db_and_reports() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        test_db = Database(Path(tmp) / "smoke.db", allow_seeding=False)
        res = asyncio.run(
            analyze_news("text", "According to Reuters, central banks held interest rates steady this quarter.")
        )
        saved = test_db.save_analysis(res)
        md = render_markdown_report(saved)
        html_doc = render_html_report(saved)
        assert_true("# Vero Verification Report" in md and "<!DOCTYPE html>" in html_doc)


if __name__ == "__main__":
    raise SystemExit(main())
