# Senior IT Leadership Job Scraper 🚀

> A production-grade Python job scraper for **CIO / CTO / Head of IT / VP IT / Director IT**
> roles in **Banking, NBFC, FinTech, Insurance** across **India 🇮🇳 and UAE 🇦🇪**
>
> Powered by **Google Gemini AI** for intelligent data extraction and market analysis.

---

## Features

| Feature | Details |
|---|---|
| **12 Job Portals** | Naukri, IIMJobs, Foundit, Hirist, LinkedIn, Indeed (India) + NaukriGulf, Bayt, GulfTalent, LinkedIn UAE, Indeed UAE, Dubizzle (UAE) |
| **AI-Powered Extraction** | Gemini Flash parses raw HTML/JSON → structured fields |
| **Smart Deduplication** | URL-exact + fuzzy title+company matching across portals |
| **Experience Filter** | Only roles requiring 15+ years (configurable) |
| **UAE Expat Filter** | Flags/excludes "UAE nationals only" / "Arabic mandatory" posts |
| **3 Export Formats** | Markdown report, Excel workbook (4 sheets), JSON |
| **Executive AI Briefing** | Gemini writes a market overview + top 5 roles + skill trends |
| **Async + Rate-Limited** | Configurable concurrency, jitter delays, rotating User-Agents |
| **Fully Configurable** | `.env` + `config.py` — no hardcoding |

---

## Project Structure

```
job_scraper/
├── main.py                     # Entry point / orchestrator
├── config.py                   # ALL configuration (single source of truth)
├── .env.example                # Environment template (copy to .env; .env is git-ignored)
├── requirements.txt
│
├── scrapers/
│   ├── base_scraper.py         # Abstract base class (async HTTP + Playwright)
│   ├── naukri_scraper.py       # Naukri.com — internal JSON API
│   ├── iimjobs_scraper.py      # IIMJobs.com — HTML parsing
│   ├── foundit_scraper.py      # Foundit.in — internal JSON API
│   ├── hirist_scraper.py       # Hirist.tech — HTML parsing
│   ├── linkedin_scraper.py     # LinkedIn (India + UAE) — guest API
│   ├── indeed_scraper.py       # Indeed (India + UAE) — HTML parsing
│   ├── bayt_scraper.py         # Bayt.com — HTML parsing
│   ├── gulftalent_scraper.py   # GulfTalent.com — HTML parsing
│   ├── naukrigulf_scraper.py   # NaukriGulf.com — internal JSON API
│   └── dubizzle_scraper.py     # Dubizzle UAE — HTML parsing
│
├── processors/
│   ├── gemini_processor.py     # Gemini AI extraction + report generation
│   └── deduplicator.py        # Fuzzy dedup + experience filter
│
├── exporters/
│   └── report_exporter.py     # Markdown / Excel / JSON export
│
├── utils/
│   ├── logger.py              # Loguru: coloured console + rotating file
│   └── rate_limiter.py        # Async rate limiter with jitter + UA rotation
│
├── output/                    # Generated reports (auto-created)
└── logs/                      # Log files (auto-created)
```

---

## Quick Start

### 1. Clone & Install

```bash
git clone <your-repo>
cd job_scraper

# Create virtual environment
python -m venv .venv
source .venv/bin/activate      # Linux/Mac
.venv\Scripts\activate         # Windows

# Install dependencies
pip install -r requirements.txt

# Install Playwright browsers (for JS-heavy portals)
playwright install chromium
```

### 2. Configure

```bash
# Copy the env template (.env is git-ignored, so your key stays local)
cp .env.example .env

# Set your Gemini API key
# Get one free at: https://aistudio.google.com/app/apikey
```

Edit `.env`:
```env
GEMINI_API_KEY=AIza...your_key_here
GEMINI_MODEL=gemini-1.5-flash    # or gemini-1.5-pro
MIN_EXPERIENCE_YEARS=15
MAX_JOBS_PER_PORTAL=50
```

### 3. Run

```bash
# Full run — all portals, India + UAE
python main.py

# India only
python main.py --market india

# UAE only
python main.py --market uae

# Specific portals
python main.py --portals naukri,bayt,gulftalent

# Skip AI (useful for testing scraper connectivity)
python main.py --no-gemini

# Show config without running
python main.py --dry-run

# Increase parallelism (be cautious — more likely to get blocked)
python main.py --concurrency 5
```

---

## Output Files

All output saved in `output/` with timestamp:

```
output/
├── jobs_2025-01-15_143022.md     ← Human-readable Markdown report
├── jobs_2025-01-15_143022.xlsx   ← Excel: All Jobs | India | UAE | Summary sheets
└── jobs_2025-01-15_143022.json   ← Structured JSON (for downstream tools)
```

### Excel Workbook Sheets

| Sheet | Contents |
|---|---|
| **All Jobs** | Full dataset, sorted by AI relevance score |
| **India 🇮🇳** | India-only roles |
| **UAE 🇦🇪** | UAE-only roles, expat-friendly flagged |
| **Summary & Stats** | Portal breakdown, sector breakdown, AI briefing |

### Markdown Report Sections

1. Header with run stats
2. 🤖 AI Executive Market Briefing (Gemini-generated)
3. 🇮🇳 India Opportunities — grouped by sector with job cards
4. 🇦🇪 UAE Opportunities — grouped by sector with expat flags
5. 📊 Full summary table

---

## Configuration Reference

### `config.py` — Key Settings

| Variable | Default | Description |
|---|---|---|
| `MIN_EXPERIENCE_YEARS` | `15` | Filter: only show 15+ year roles |
| `TARGET_ROLES` | 18 role variants | CIO, CTO, Head of IT, etc. |
| `TARGET_SECTORS` | 12 sectors | Banking, NBFC, Fintech, etc. |
| `MAX_JOBS_PER_PORTAL` | `50` | Soft cap per portal per run |
| `MIN_DELAY_SECONDS` | `2.0` | Min wait between requests |
| `MAX_DELAY_SECONDS` | `6.0` | Max wait (random jitter added) |
| `PORTALS_ENABLED` | All `True` | Enable/disable any portal |
| `UAE_EXCLUSION_KEYWORDS` | 6 terms | Flags "nationals only" UAE posts |
| `GEMINI_MODEL` | `gemini-1.5-flash` | Swap to `pro` for better accuracy |

### Enabling/Disabling Portals

In `config.py`:
```python
PORTALS_ENABLED = {
    "naukri":     True,
    "iimjobs":    True,
    "foundit":    True,
    "hirist":     True,
    "linkedin":   True,
    "indeed_in":  True,
    "naukrigulf": True,
    "bayt":       True,
    "gulftalent": True,
    "linkedin_ae":True,
    "indeed_ae":  False,   # ← Disable a specific portal
    "dubizzle":   True,
}
```

---

## How It Works

```
main.py
  │
  ├─ Phase 1: Parallel Scraping (async + semaphore)
  │   ├─ Each scraper runs concurrently (configurable)
  │   ├─ Rate-limited per domain (jitter delays)
  │   ├─ Rotating User-Agents
  │   └─ Returns list of RawJob objects
  │
  ├─ Phase 2: Gemini AI Extraction
  │   ├─ Batches RawJobs (10 per API call)
  │   ├─ Prompt instructs Gemini to extract structured JSON
  │   ├─ Falls back to direct field mapping if Gemini fails
  │   └─ Scores each job 0–10 for relevance
  │
  ├─ Phase 3: Deduplication
  │   ├─ Exact URL match
  │   ├─ Fuzzy title+company match (Jaccard similarity ≥ 75%)
  │   ├─ Experience filter (< 15 yrs removed)
  │   └─ Keeps most-complete record from each duplicate cluster
  │
  ├─ Phase 4: AI Market Summary
  │   └─ Gemini writes executive briefing (top 30 jobs as context)
  │
  └─ Phase 5: Export
      ├─ JSON — raw structured data
      ├─ Markdown — formatted report
      └─ Excel — 4-sheet workbook with styling
```

---

## Gemini AI Extraction

The scraper sends raw HTML/text to Gemini with a structured prompt:

```
You are an expert job-data extraction engine. Given raw HTML...
Extract ALL visible job postings matching:
  ROLES: CIO, CTO, Head of IT...
  SECTORS: Banking, NBFC, Fintech...
  MINIMUM EXPERIENCE: 15 years

Return a JSON array with: title, company, location, experience_min,
experience_max, salary, posted_date, apply_url, description, sector,
portal, is_expat_friendly, raw_experience
```

Gemini handles messy HTML, inconsistent formats, and missing fields gracefully.

---

## Anti-Detection Measures

- **Jitter delays**: Random 2–6s between requests per domain
- **User-Agent rotation**: 5 real browser UA strings, rotated per request
- **Domain-level rate limiting**: Each portal has its own rate limiter
- **Playwright fallback**: For portals requiring JavaScript execution
- **Retry with backoff**: Up to 3 retries with exponential backoff
- **Proxy support**: Configure `HTTP_PROXY` / `HTTPS_PROXY` in `.env`

> ⚠️ **Ethical Scraping**: This tool respects `robots.txt` intent and uses
> human-like request rates. Use responsibly. For high-volume use, consider
> official APIs where available (LinkedIn Talent Solutions, etc.)

---

## Troubleshooting

### "No jobs found" from a portal
- The portal may have changed its HTML structure → update CSS selectors in the scraper
- Your IP may be rate-limited → add a proxy in `.env` or reduce concurrency
- Try `--no-gemini` first to verify scraper connectivity

### Gemini API errors
- Verify `GEMINI_API_KEY` is set correctly in `.env`
- Free tier: 15 RPM limit (processor auto-waits 4s between batches)
- For faster runs, upgrade to Gemini Pro API

### Playwright errors
```bash
playwright install chromium   # Must run once after pip install
```

### Excel file not opening
```bash
pip install openpyxl --upgrade
```

---

## Extending — Adding a New Portal

1. Create `scrapers/your_portal_scraper.py` extending `BaseScraper`
2. Implement `portal_name`, `portal_id`, `base_url`, `market`
3. Implement `async def scrape() -> List[RawJob]`
4. Add to `scrapers/__init__.py` and the `PORTALS_ENABLED` dict in `config.py`

```python
class MyPortalScraper(BaseScraper):
    portal_name = "MyPortal"
    portal_id   = "myportal"
    base_url    = "https://www.myportal.com"
    market      = "India"

    async def scrape(self) -> List[RawJob]:
        async with self:
            soup = await self._page_soup("https://www.myportal.com/jobs?q=CIO")
            # ... parse cards ...
            return [RawJob(portal=self.portal_name, ...)]
```

---

## Requirements

- Python 3.10+
- Google Gemini API key (free tier available)
- Internet connection
- Optional: Playwright (`playwright install chromium`) for JS-heavy portals
- Optional: Proxy service for high-volume scraping
