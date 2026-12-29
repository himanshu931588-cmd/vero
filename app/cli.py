"""Command-line interface for running Vero analyses directly from Python."""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from pathlib import Path
from typing import Any, List, Optional

from app.database import db
from app.services.domain_intel import inspect_domain_structure
from app.services.factcheck import lookup_domain_reputation
from app.services.image import analyze_image_bytes
from app.services.news import analyze_news
from app.services.readability import analyze_readability, extractive_summary
from app.services.reporting import render_html_report, render_markdown_report, render_text_report
from app.services.similarity import compare_texts
from app.services.social import analyze_social
from app.services.youtube import analyze_youtube_video


def _print_output(data: Any, *, as_json: bool) -> None:
    if as_json:
        print(json.dumps(data, indent=2, ensure_ascii=False))
        return
    if isinstance(data, dict) and "credibility" in data:
        print(render_text_report(data))
        return
    print(json.dumps(data, indent=2, ensure_ascii=False))


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="vero",
        description="Vero — Python Misinformation Detection & Fact-Checking CLI",
    )
    parser.add_argument("--json", action="store_true", help="Output structured JSON")
    sub = parser.add_subparsers(dest="command", required=True)

    p_news = sub.add_parser("check-news", help="Analyze news text or article URL")
    p_news.add_argument("content", help="News article text or HTTP(S) URL")
    p_news.add_argument("--url", action="store_true", help="Treat content as a URL to fetch")
    p_news.add_argument("--save", action="store_true", help="Save result to SQLite history")

    p_social = sub.add_parser("check-social", help="Analyze a WhatsApp forward or social post")
    p_social.add_argument("content", help="Message or post text")
    p_social.add_argument("--type", choices=["whatsapp", "social"], default="whatsapp")
    p_social.add_argument("--save", action="store_true", help="Save result to SQLite history")

    p_domain = sub.add_parser("check-domain", help="Inspect domain reputation and entropy")
    p_domain.add_argument("target", help="Domain or URL")

    p_compare = sub.add_parser("compare", help="Detect similarity/recycled forwards between two texts")
    p_compare.add_argument("text_a", help="First text")
    p_compare.add_argument("text_b", help="Second text")

    p_read = sub.add_parser("readability", help="Compute readability metrics and extractive summary")
    p_read.add_argument("text", help="Input text")

    p_img = sub.add_parser("check-image", help="Run forensic checks on a local image file")
    p_img.add_argument("path", help="Path to image file")
    p_img.add_argument("--caption", default=None, help="Optional caption/overlay text")
    p_img.add_argument("--save", action="store_true", help="Save result to SQLite history")

    p_vid = sub.add_parser("check-video", help="Analyze a YouTube video URL")
    p_vid.add_argument("url", help="YouTube video URL")
    p_vid.add_argument("--save", action="store_true", help="Save result to SQLite history")

    sub.add_parser("stats", help="Display SQLite monitoring statistics")

    p_report = sub.add_parser("report", help="Render a saved analysis record")
    p_report.add_argument("record_id", type=int, help="Analysis record ID")
    p_report.add_argument("--format", choices=["md", "txt", "html", "json"], default="md")

    return parser


def main(argv: Optional[List[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command == "check-news":
        result = asyncio.run(analyze_news("url" if args.url else "text", args.content))
        if args.save:
            result = db.save_analysis(result)
        _print_output(result, as_json=args.json)
        return 0

    if args.command == "check-social":
        result = asyncio.run(analyze_social(args.type, args.content))
        if args.save:
            result = db.save_analysis(result)
        _print_output(result, as_json=args.json)
        return 0

    if args.command == "check-domain":
        rep = lookup_domain_reputation(args.target)
        rep["structure"] = inspect_domain_structure(args.target)
        _print_output(rep, as_json=True)
        return 0

    if args.command == "compare":
        _print_output(compare_texts(args.text_a, args.text_b), as_json=True)
        return 0

    if args.command == "readability":
        out = analyze_readability(args.text)
        out["extractive_summary"] = extractive_summary(args.text, max_sentences=2)
        _print_output(out, as_json=True)
        return 0

    if args.command == "check-image":
        img_path = Path(args.path)
        if not img_path.is_file():
            print(f"Error: file not found: {img_path}", file=sys.stderr)
            return 2
        result = asyncio.run(
            analyze_image_bytes(
                img_path.read_bytes(),
                filename=img_path.name,
                source_type="CLI Upload",
                caption=args.caption,
            )
        )
        if args.save:
            result = db.save_analysis(result)
        _print_output(result, as_json=args.json)
        return 0

    if args.command == "check-video":
        result = asyncio.run(analyze_youtube_video(args.url))
        if args.save:
            result = db.save_analysis(result)
        _print_output(result, as_json=args.json)
        return 0

    if args.command == "stats":
        _print_output(db.get_monitoring_summary(), as_json=True)
        return 0

    if args.command == "report":
        record = db.get_analysis(args.record_id)
        if not record:
            print(f"Error: record #{args.record_id} not found.", file=sys.stderr)
            return 1
        if args.format == "md":
            print(render_markdown_report(record))
        elif args.format == "html":
            print(render_html_report(record))
        elif args.format == "json":
            print(json.dumps(record, indent=2, ensure_ascii=False))
        else:
            print(render_text_report(record))
        return 0

    return 1


if __name__ == "__main__":
    raise SystemExit(main())
