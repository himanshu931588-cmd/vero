"""Pure-Python report exporter generating Markdown, plain-text, and safe HTML reports."""

from __future__ import annotations

import html
from typing import Any, Dict, List


def render_markdown_report(record: Dict[str, Any]) -> str:
    """Render an analysis record as a clean GitHub-Flavored Markdown report."""
    cred = record.get("credibility") or {}
    factors: List[Dict[str, Any]] = cred.get("factors") or []
    recs: List[str] = record.get("recommendations") or []
    tips: List[str] = record.get("educational_tips") or []
    fc_links: List[Dict[str, Any]] = record.get("fact_check_links") or []
    fc_matches: List[Dict[str, Any]] = record.get("fact_check_matches") or []

    lines = [
        f"# Vero Verification Report #{record.get('id', 'N/A')}",
        "",
        f"**Title:** {record.get('title', 'Untitled')}",
        f"**Type:** `{record.get('analysis_type', 'unknown')}`",
        f"**Credibility Score:** **{cred.get('score', 0)}/100** — {cred.get('label', 'Unknown')}",
        f"**Summary:** {cred.get('summary', '')}",
        f"**Mode:** `{record.get('data_mode', 'live_backend')}`",
        f"**Created At:** {record.get('created_at', 'N/A')}",
        "",
        "## Input Preview",
        "",
        f"> {str(record.get('input_preview', '')).replace(chr(10), ' ')}",
        "",
        "## Scoring Factors",
        "",
        "| Factor | Status | Impact | Description |",
        "| --- | --- | ---: | --- |",
    ]
    for f in factors:
        impact = int(f.get("impact", 0))
        sign = f"+{impact}" if impact > 0 else str(impact)
        lines.append(
            f"| {f.get('name', '')} | {f.get('status', '')} | {sign} | {f.get('description', '')} |"
        )
    if not factors:
        lines.append("| None | neutral | 0 | No factors recorded. |")

    if fc_matches:
        lines.extend(["", "## External Fact-Check Matches", ""])
        for m in fc_matches:
            lines.append(
                f"- **{m.get('publisher') or 'Fact-Checker'}** — *{m.get('rating') or 'Unrated'}*: "
                f"{m.get('text', '')} ({m.get('url') or 'no URL'})"
            )

    if recs:
        lines.extend(["", "## Recommendations", ""])
        for r in recs:
            lines.append(f"- {r}")

    if tips:
        lines.extend(["", "## Verification Tips", ""])
        for t in tips:
            lines.append(f"- {t}")

    if fc_links:
        lines.extend(["", "## Trusted Fact-Check Search Links", ""])
        for link in fc_links:
            lines.append(f"- [{link.get('name')}]({link.get('search_url')}) ({link.get('type')})")

    return "\n".join(lines) + "\n"


def render_text_report(record: Dict[str, Any]) -> str:
    """Render an analysis record as a readable plain-text report."""
    cred = record.get("credibility") or {}
    lines = [
        "=" * 64,
        f"VERO VERIFICATION REPORT #{record.get('id', 'N/A')}",
        "=" * 64,
        f"Title   : {record.get('title', 'Untitled')}",
        f"Type    : {record.get('analysis_type', 'unknown')}",
        f"Score   : {cred.get('score', 0)}/100 ({cred.get('label', 'Unknown')})",
        f"Summary : {cred.get('summary', '')}",
        f"Date    : {record.get('created_at', 'N/A')}",
        "",
        "SCORING FACTORS:",
    ]
    for f in cred.get("factors") or []:
        impact = int(f.get("impact", 0))
        sign = f"+{impact}" if impact > 0 else str(impact)
        lines.append(f"  [{sign:>4}] {f.get('name', '')}: {f.get('description', '')}")

    recs = record.get("recommendations") or []
    if recs:
        lines.append("\nRECOMMENDATIONS:")
        for r in recs:
            lines.append(f"  - {r}")
    return "\n".join(lines) + "\n"


def render_html_report(record: Dict[str, Any]) -> str:
    """Render a self-contained, XSS-safe HTML verification report."""
    e = html.escape
    cred = record.get("credibility") or {}
    score = int(cred.get("score", 0))
    color = "#16a34a" if score >= 75 else "#d97706" if score >= 50 else "#dc2626"

    factor_rows = "\n".join(
        f"<tr><td>{e(str(f.get('name', '')))}</td>"
        f"<td>{e(str(f.get('status', '')))}</td>"
        f"<td style='text-align:right'>{'+' if int(f.get('impact', 0)) > 0 else ''}{int(f.get('impact', 0))}</td>"
        f"<td>{e(str(f.get('description', '')))}</td></tr>"
        for f in (cred.get("factors") or [])
    )
    rec_items = "\n".join(f"<li>{e(str(r))}</li>" for r in (record.get("recommendations") or []))

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>Vero Report #{e(str(record.get('id', 'N/A')))}</title>
<style>
  body {{ font-family: system-ui, -apple-system, sans-serif; max-width: 820px; margin: 2rem auto; padding: 0 1rem; color: #2a2c30; background: #f6f2ea; }}
  .card {{ background: #fffdf8; border: 1px solid #d9d4cb; border-radius: 12px; padding: 1.5rem; margin-bottom: 1rem; }}
  .score {{ font-size: 2rem; font-weight: 700; color: {color}; }}
  table {{ width: 100%; border-collapse: collapse; margin-top: 0.5rem; }}
  th, td {{ border-bottom: 1px solid #e5e0d7; padding: 0.5rem; text-align: left; font-size: 0.92rem; }}
  blockquote {{ border-left: 4px solid #b8b0a1; margin: 0.5rem 0; padding-left: 1rem; color: #5f636a; }}
</style>
</head>
<body>
  <div class="card">
    <h1>Vero Verification Report #{e(str(record.get('id', 'N/A')))}</h1>
    <p><strong>{e(str(record.get('title', 'Untitled')))}</strong></p>
    <p class="score">{score}/100 — {e(str(cred.get('label', 'Unknown')))}</p>
    <p>{e(str(cred.get('summary', '')))}</p>
    <p><small>Type: {e(str(record.get('analysis_type', 'unknown')))} · Mode: {e(str(record.get('data_mode', '')))} · {e(str(record.get('created_at', '')))}</small></p>
  </div>
  <div class="card">
    <h2>Input Preview</h2>
    <blockquote>{e(str(record.get('input_preview', '')))}</blockquote>
  </div>
  <div class="card">
    <h2>Scoring Factors</h2>
    <table>
      <thead><tr><th>Factor</th><th>Status</th><th>Impact</th><th>Description</th></tr></thead>
      <tbody>{factor_rows}</tbody>
    </table>
  </div>
  <div class="card">
    <h2>Recommendations</h2>
    <ul>{rec_items}</ul>
  </div>
</body>
</html>
"""
