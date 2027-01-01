# 🔍 Vero — Misinformation Detection & Fact-Checking Platform

**Vero v2.2** is a Python-first misinformation detection and fact-checking platform built by **Team Uncapped Coder** (2nd-year B.Tech students). It pairs a hardened **Python FastAPI backend** and **Python CLI / maintenance toolkit** with a responsive, security-hardened web interface to analyze YouTube videos, news articles, images/memes, and WhatsApp forwards — with transparent 5-tier credibility scoring and saved SQLite history.

---

## ✨ What Was Fixed & Upgraded

- **Clean Repository Structure**: Replaced duplicate uploaded files (`index (3).html`, `style (3).css`, `app (3).js`, and redundant `.zip.zip` archive) with an organized `app/`, `static/`, `tests/`, `docs/` layout.
- **Real Python FastAPI Backend** (`app/`):
  - **YouTube Analysis** (`/api/analyze/video`): Uses server-side `YOUTUBE_API_KEY` (YouTube Data API v3) when configured, with automatic public **oEmbed fallback** when no key is set. Supports `watch`, `youtu.be`, `shorts`, `live`, and `embed` URLs.
  - **News Article Analysis** (`/api/analyze/news`): Safely scrapes live article URLs (BeautifulSoup + JSON-LD + OpenGraph metadata), evaluates domain reputation against a curated Indian & international list, detects claims, bias framing, sensationalism, and attribution cues.
  - **Image & Meme Forensics** (`/api/analyze/image/upload`, `/api/analyze/image/url`): Real Pillow inspection (format, dimensions, SHA-256, perceptual `dHash`), EXIF / PNG metadata extraction (camera vs. editing/AI software flags), Error Level Analysis (ELA) compression variance check, reverse image search links, and real Tesseract OCR when installed on the server.
  - **Social & WhatsApp Analysis** (`/api/analyze/social`): Chain-message pattern detector, urgency/hoax cues (English + Hinglish), and embedded link safety scanning.
  - **Live Monitoring & History** (`/api/monitoring`, `/api/history`): Persisted in SQLite so every check can be filtered, reopened, exported to JSON, or deleted.
- **Security Fixes**:
  - Removed the **hardcoded YouTube API key** from client-side JavaScript *(please revoke/rotate the previously exposed key in Google Cloud Console)*.
  - Eliminated XSS vulnerabilities by escaping all dynamic HTML and validating URLs (`http:` / `https:` only).
  - Added **SSRF protection** on backend URL fetches (blocks localhost, private/loopback/reserved IPs, enforces redirect checks, timeouts, and size limits).
- **Frontend Bug Fixes & Polish**:
  - Removed the broken global `document.addEventListener('click', e => e.preventDefault())` bug that blocked links, inputs, and file selection.
  - Removed duplicate event listeners and strict-mode reserved parameter names (`interface`).
  - Fixed mobile navbar positioning, `formatNumber`/`formatDate`/`formatDuration` edge cases, and image URL validation for CDN query strings.
  - Added light/dark theme toggle, toast notifications, SVG credibility gauge, score factor breakdown, sample quick-load buttons, image upload preview, and JSON/print report export.

---

## 📁 Project Structure

```text
vero/
├── app/
│   ├── main.py              # FastAPI routes, security headers, rate limiter, caching
│   ├── cli.py               # Python CLI (`python cli.py ...` or `vero ...`)
│   ├── config.py            # Environment settings, trusted sources, team data
│   ├── database.py          # SQLite WAL, migrations, search, cache, feedback, analytics
│   ├── schemas.py           # Pydantic request/response models
│   └── services/
│       ├── scoring.py       # 5-tier credibility scoring system
│       ├── security.py      # URL validation, SSRF protection, magic-byte sniffing
│       ├── rate_limit.py    # Thread-safe sliding-window rate limiter
│       ├── text_nlp.py      # Precompiled NLP, sentiment, tactics, claims & bias cues
│       ├── readability.py   # Flesch, FK Grade, Gunning Fog & extractive summary
│       ├── similarity.py    # TF-IDF cosine, Jaccard 3-grams & 64-bit SimHash
│       ├── domain_intel.py  # Domain entropy/DGA & structural phishing risk
│       ├── factcheck.py     # Trusted links, lookalike detector & Google FC API cache
│       ├── reporting.py     # Markdown, plain-text & XSS-safe HTML report exporters
│       ├── news.py          # Charset-aware scraping, citations & headline-gap checks
│       ├── youtube.py       # Parallel YouTube Data API v3 + public oEmbed fallback
│       ├── image.py         # Block-grid ELA, C2PA scan, dHash, EXIF & async OCR
│       └── social.py        # WhatsApp forward, KYC/OTP scam & phishing link detector
├── scripts/
│   ├── db_tool.py           # SQLite status, online backup, vacuum & cache cleanup
│   └── smoke_test.py        # Fast offline Python module smoke test
├── static/
│   ├── index.html
│   ├── style.css
│   └── app.js
├── tests/
│   ├── test_api.py          # API integration, security & migration tests
│   └── test_python_modules.py # Readability, similarity, domain intel, reports & CLI
├── docs/
│   └── Vero_Presentation.pdf
├── cli.py                   # CLI launcher
├── pyproject.toml           # Python packaging & tool configuration
├── .env.example
├── .gitignore
├── requirements.txt
└── run.py
```

---

## 🚀 Quick Start

1. **Install dependencies** (Python 3.10+ recommended):
   ```bash
   pip install -r requirements.txt
   ```

2. **(Optional) Configure API keys**:
   ```bash
   copy .env.example .env
   ```
   Edit `.env` to add:
   - `YOUTUBE_API_KEY` — enables full YouTube view/like stats, subscriber count, and comment sentiment analysis.
   - `GOOGLE_FACTCHECK_API_KEY` — enables live Google Fact Check Tools claim-review lookups.

   *(Vero works out of the box even without API keys!)*

3. **(Optional) Enable OCR for images**:
   Install [Tesseract OCR](https://github.com/tesseract-ocr/tesseract) and make sure `tesseract` is on your `PATH`. Without it, Vero still runs full EXIF, AI-metadata, ELA, and perceptual hash forensics honestly without faking OCR output.

4. **Start the server**:
   ```bash
   python run.py
   ```
   Or on Windows, double-click **`start.bat`**. With Docker:
   ```bash
   docker compose up --build
   ```
   Open **http://127.0.0.1:8000** in your browser.
   Interactive API docs (Swagger UI) are available at **http://127.0.0.1:8000/docs**.

---

## 🧪 Running Tests & Python CLI

```bash
pytest -v
python scripts/smoke_test.py
python cli.py check-domain reutrs.com
python cli.py compare "Forward to 10 groups tonight" "Share to 10 groups tonight"
python cli.py readability "Official data shows inflation eased this quarter."
python scripts/db_tool.py status
```

---

## 🔌 Main API Endpoints

| Method | Endpoint | Description |
| --- | --- | --- |
| `GET` | `/api/health` | Backend status, uptime, cache & capability flags |
| `GET` | `/api/ready` | Readiness probe verifying SQLite connectivity |
| `GET` | `/api/config` | Trusted sources, team info, and runtime limits |
| `GET` | `/api/domains/check?url=...` | Domain reputation, entropy & lookalike check |
| `POST` | `/api/analyze/video` | Analyze a YouTube video URL |
| `POST` | `/api/analyze/news` | Analyze a news article URL or pasted text |
| `POST` | `/api/analyze/image/upload` | Upload an image for forensic analysis & OCR |
| `POST` | `/api/analyze/image/url` | Fetch & analyze a public image URL |
| `POST` | `/api/analyze/social` | Verify a WhatsApp forward or social post |
| `POST` | `/api/analyze/claim` | Quick single-claim verification check |
| `POST` | `/api/analyze/batch` | Analyze up to 10 text/social items concurrently |
| `POST` | `/api/analyze/similarity` | Compare two texts (TF-IDF, Jaccard, SimHash) |
| `POST` | `/api/analyze/readability` | Readability scores & extractive summary |
| `GET` | `/api/history` | List saved checks (`type`, `q`, `min_score`, `max_score`, `sort`) |
| `GET` | `/api/history/search` | Paginated search response (`items`, `total`, `has_more`) |
| `GET` | `/api/history/{id}` | Retrieve full analysis record by ID |
| `DELETE` | `/api/history/{id}` | Delete a saved analysis record |
| `POST` / `GET` | `/api/history/{id}/feedback` | Submit or list reviewer feedback |
| `GET` | `/api/history/{id}/report` | Export formatted report (`?format=md\|txt\|html`) |
| `GET` | `/api/history/{id}/export` | Export single record as JSON |
| `GET` | `/api/export` | Bulk export history (`?format=csv\|json`) |
| `GET` | `/api/monitoring` | Live analytics, distributions, topics & cache stats |
| `POST` | `/api/cache/clear` | Clear TTL analysis cache (`X-Admin-Key` if configured) |

---

## 👥 Team Uncapped Coder

- **Himanshu Mishra** — Co-Founder & Team Leader
- **Faisal Akhtar Khan** — Co-Founder & Backend Lead
- **Aditya Kumar** — Database & Operations Lead

> **Important Security Note**: The original repository contained a hardcoded YouTube API key inside client-side JavaScript. It has been removed from this codebase, but the repository owner should **revoke and rotate that key** in Google Cloud Console because it remains in older Git history.
