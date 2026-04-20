"""
config.py — Single source of truth for all scraper configuration.
All values can be overridden via environment variables in .env
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import List, Dict

from dotenv import load_dotenv

load_dotenv()

# ─────────────────────────────────────────────────────────────────────────────
# PATHS
# ─────────────────────────────────────────────────────────────────────────────
BASE_DIR   = Path(__file__).parent
OUTPUT_DIR = BASE_DIR / os.getenv("OUTPUT_DIR", "output")
LOG_DIR    = BASE_DIR / os.getenv("LOG_DIR", "logs")

OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
LOG_DIR.mkdir(parents=True, exist_ok=True)

# ─────────────────────────────────────────────────────────────────────────────
# GEMINI AI
# ─────────────────────────────────────────────────────────────────────────────
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
GEMINI_MODEL   = os.getenv("GEMINI_MODEL", "gemini-1.5-flash")

# ─────────────────────────────────────────────────────────────────────────────
# SCRAPING BEHAVIOUR
# ─────────────────────────────────────────────────────────────────────────────
MIN_DELAY_SECONDS       = float(os.getenv("MIN_DELAY_SECONDS", "2.0"))
MAX_DELAY_SECONDS       = float(os.getenv("MAX_DELAY_SECONDS", "6.0"))
REQUEST_TIMEOUT_SECONDS = int(os.getenv("REQUEST_TIMEOUT_SECONDS", "30"))
MAX_RETRIES             = int(os.getenv("MAX_RETRIES", "3"))
MAX_CONCURRENT_SCRAPERS = int(os.getenv("MAX_CONCURRENT_SCRAPERS", "3"))
MAX_JOBS_PER_PORTAL     = int(os.getenv("MAX_JOBS_PER_PORTAL", "50"))

HTTP_PROXY  = os.getenv("HTTP_PROXY", "") or None
HTTPS_PROXY = os.getenv("HTTPS_PROXY", "") or None
PROXIES: Dict[str, str] = {}
if HTTP_PROXY:
    PROXIES["http"] = HTTP_PROXY
if HTTPS_PROXY:
    PROXIES["https"] = HTTPS_PROXY

# ─────────────────────────────────────────────────────────────────────────────
# LOGGING
# ─────────────────────────────────────────────────────────────────────────────
LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO")

# ─────────────────────────────────────────────────────────────────────────────
# JOB SEARCH CRITERIA
# ─────────────────────────────────────────────────────────────────────────────
MIN_EXPERIENCE_YEARS = int(os.getenv("MIN_EXPERIENCE_YEARS", "15"))

TARGET_ROLES: List[str] = [
    "CIO",
    "CTO",
    "Head of IT",
    "IT Head",
    "VP IT",
    "VP of IT",
    "VP Technology",
    "Director IT",
    "Director of IT",
    "Director Technology",
    "Group CIO",
    "Group CTO",
    "Chief Digital Officer",
    "CDO",
    "Head of Technology",
    "Head of Digital",
    "Chief Information Officer",
    "Chief Technology Officer",
    "Chief Digital Officer",
]

TARGET_SECTORS: List[str] = [
    "Banking",
    "NBFC",
    "Non-Banking Financial",
    "Financial Services",
    "Fintech",
    "FinTech",
    "Insurance",
    "Investment Banking",
    "Asset Management",
    "Wealth Management",
    "Microfinance",
    "Payments",
    "Digital Banking",
    "Capital Markets",
]

TARGET_LOCATIONS_INDIA: List[str] = [
    "Mumbai",
    "Delhi",
    "Bangalore",
    "Hyderabad",
    "Chennai",
    "Pune",
    "Gurugram",
    "Noida",
    "India",
]

TARGET_LOCATIONS_UAE: List[str] = [
    "Dubai",
    "Abu Dhabi",
    "Sharjah",
    "UAE",
    "United Arab Emirates",
]

# Roles that strongly imply "UAE nationals only" — used to filter out incompatible posts
UAE_EXCLUSION_KEYWORDS: List[str] = [
    "UAE National",
    "Emirati",
    "Nationals Only",
    "Arabic mandatory",
    "Arabic required",
    "Must speak Arabic",
    "Native Arabic",
]

# ─────────────────────────────────────────────────────────────────────────────
# SEARCH QUERY BUILDING HELPERS
# ─────────────────────────────────────────────────────────────────────────────
# Short keyword variants used inside portal search boxes
ROLE_KEYWORDS: List[str] = [
    "CIO", "CTO", "Head of IT", "VP IT", "Director IT",
    "Chief Digital Officer", "Head of Technology",
]

SECTOR_KEYWORDS: List[str] = [
    "Banking", "NBFC", "Financial Services", "Fintech", "Insurance",
]

# ─────────────────────────────────────────────────────────────────────────────
# PORTAL ENABLE / DISABLE SWITCHES
# (Set False to skip a portal without editing code)
# ─────────────────────────────────────────────────────────────────────────────
PORTALS_ENABLED: Dict[str, bool] = {
    # India
    "naukri":     True,
    "iimjobs":    True,
    "foundit":    True,
    "linkedin":   True,
    "indeed_in":  True,
    "hirist":     True,
    # UAE
    "naukrigulf": True,
    "bayt":       True,
    "gulftalent": True,
    "linkedin_ae":True,
    "indeed_ae":  True,
    "dubizzle":   True,
}

# ─────────────────────────────────────────────────────────────────────────────
# HTTP HEADERS (rotate User-Agent via utils/rate_limiter.py)
# ─────────────────────────────────────────────────────────────────────────────
USER_AGENTS: List[str] = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/123.0.0.0 Safari/537.36",
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:125.0) Gecko/20100101 Firefox/125.0",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 14_4) AppleWebKit/605.1.15 "
    "(KHTML, like Gecko) Version/17.4.1 Safari/605.1.15",
]

BASE_HEADERS: Dict[str, str] = {
    "Accept":          "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9",
    "Accept-Encoding": "gzip, deflate, br",
    "Connection":      "keep-alive",
    "DNT":             "1",
    "Upgrade-Insecure-Requests": "1",
}

# ─────────────────────────────────────────────────────────────────────────────
# GEMINI PROMPT TEMPLATES
# ─────────────────────────────────────────────────────────────────────────────
GEMINI_EXTRACTION_PROMPT = """
You are an expert job-data extraction engine. Given raw HTML or text from a job listing page, 
extract ALL visible job postings that match these criteria:

ROLES (any of): {roles}
SECTORS (any of): {sectors}
MINIMUM EXPERIENCE: {min_exp} years

For each matching job, return a JSON array with objects having these exact keys:
  - title          : string  — exact job title as shown
  - company        : string  — company name
  - location       : string  — city/country
  - experience_min : integer — minimum years required (null if not found)
  - experience_max : integer — maximum years (null if not found)
  - salary         : string  — salary/package as shown (null if not found)
  - posted_date    : string  — posting date as shown (null if not found)
  - apply_url      : string  — direct application URL (null if not found)
  - description    : string  — brief job description (max 300 chars)
  - sector         : string  — identified sector (Banking/NBFC/Fintech etc.)
  - portal         : string  — source portal name
  - is_expat_friendly : boolean — true if no Arabic mandatory / no nationals-only requirement
  - raw_experience : string  — experience field exactly as shown on the page

RULES:
- Return ONLY a valid JSON array. No markdown fences, no commentary.
- If no matching jobs found, return an empty array: []
- Only include jobs where experience_min >= {min_exp} OR experience is unspecified
- For UAE roles, set is_expat_friendly=false if you detect: {uae_exclusions}

RAW CONTENT:
{raw_content}
"""

GEMINI_SUMMARY_PROMPT = """
You are a senior executive career advisor specialising in CIO/CTO roles in Banking & FinTech.

Given the following list of job opportunities as JSON, write a concise executive briefing 
in Markdown format with:
1. **Market Overview** — key trends observed across postings (3-4 sentences)
2. **Top Opportunities** — top 5 roles ranked by relevance, each with a 2-line summary
3. **Skills in Demand** — bullet list of tech skills/keywords appearing most frequently
4. **Geographic Breakdown** — India vs UAE split and notable hiring hubs
5. **Action Recommendations** — 3 specific tailored tips for a 17-year IT leader

Keep the tone professional and concise. Use tables where helpful.

JOB DATA:
{job_data_json}
"""
