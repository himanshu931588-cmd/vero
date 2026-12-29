# 🔍 Vero — Misinformation Detection & Fact-Checking Platform

**Vero v2.0** is a full-stack misinformation detection and fact-checking platform built by **Team Uncapped Coder** (first-year B.Tech students). It pairs a **Python FastAPI backend** with a responsive, security-hardened web interface to analyze YouTube videos, news articles, images/memes, and WhatsApp forwards — with transparent 5-tier credibility scoring and saved SQLite history.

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
│   ├── main.py              # FastAPI routes, CORS, static serving
│   ├── config.py            # Environment settings, trusted sources, team data
│   ├── database.py          # SQLite persistence & monitoring summary
│   ├── schemas.py           # Pydantic request/response models
│   └── services/
│       ├── scoring.py       # 5-tier credibility scoring system
│       ├── security.py      # URL validation & SSRF-safe HTTP fetcher
│       ├── text_nlp.py      # Deterministic NLP, sentiment, claims & bias cues
│       ├── factcheck.py     # Trusted fact-checker links & optional Google FC API
│       ├── news.py          # Article scraping & source credibility checks
│       ├── youtube.py       # YouTube Data API v3 + public oEmbed fallback
│       ├── image.py         # Pillow forensics, ELA, dHash, EXIF & optional OCR
│       └── social.py        # WhatsApp forward & social media detector
├── static/
│   ├── index.html
│   ├── style.css
│   └── app.js
├── tests/
│   └── test_api.py          # Automated pytest suite
├── docs/
│   └── Vero_Presentation.pdf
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
   Open **http://127.0.0.1:8000** in your browser.
   Interactive API docs (Swagger UI) are available at **http://127.0.0.1:8000/docs**.

---

## 🧪 Running Tests

```bash
pytest -v
```

---

## 🔌 Main API Endpoints

| Method | Endpoint | Description |
| --- | --- | --- |
| `GET` | `/api/health` | Backend status & active capability flags |
| `GET` | `/api/config` | Trusted sources, team info, and capabilities |
| `POST` | `/api/analyze/video` | Analyze a YouTube video URL |
| `POST` | `/api/analyze/news` | Analyze a news article URL or pasted text |
| `POST` | `/api/analyze/image/upload` | Upload an image for forensic analysis & OCR |
| `POST` | `/api/analyze/image/url` | Fetch & analyze a public image URL |
| `POST` | `/api/analyze/social` | Verify a WhatsApp forward or social post |
| `GET` | `/api/history` | List saved checks (supports `?type=` and `?limit=`) |
| `GET` | `/api/history/{id}` | Retrieve full analysis report by ID |
| `DELETE` | `/api/history/{id}` | Delete a saved analysis record |
| `GET` | `/api/monitoring` | Live aggregate metrics & recent checks |

---

## 👥 Team Uncapped Coder

- **Himanshu Mishra** — Co-Founder & Team Leader
- **Faisal Akhtar Khan** — Co-Founder & Backend Lead
- **Aditya Kumar** — Database & Operations Lead

> **Important Security Note**: The original repository contained a hardcoded YouTube API key inside client-side JavaScript. It has been removed from this codebase, but the repository owner should **revoke and rotate that key** in Google Cloud Console because it remains in older Git history.
