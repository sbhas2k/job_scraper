"""
scrapers/naukri_scraper.py — Naukri.com scraper (India).

Strategy
────────
Naukri serves its job cards via its internal REST API at:
  https://www.naukri.com/jobapi/v3/search

We replicate the XHR call the browser makes, which avoids heavy JS rendering.
The API returns JSON with job details directly — no HTML parsing needed.
We still pass the raw JSON blob to Gemini for structured extraction.
"""
from __future__ import annotations

import json
from typing import List
from urllib.parse import urlencode

import config
from scrapers.base_scraper import BaseScraper, RawJob
from utils.logger import logger


class NaukriScraper(BaseScraper):

    portal_name = "Naukri"
    portal_id   = "naukri"
    base_url    = "https://www.naukri.com"
    market      = "India"

    # Naukri internal search API (reverse-engineered from browser XHR)
    _SEARCH_API = "https://www.naukri.com/jobapi/v3/search"

    # Naukri uses numeric experience codes; we pass the range directly
    _MIN_EXP = config.MIN_EXPERIENCE_YEARS
    _MAX_EXP = 30  # Naukri filter ceiling

    async def scrape(self) -> List[RawJob]:
        if not self._is_enabled():
            logger.info(f"[{self.portal_id}] Disabled in config — skipping.")
            return []

        raw_jobs: List[RawJob] = []
        seen_ids: set = set()

        for role_kw, sector_kw in self._make_search_queries():
            if len(raw_jobs) >= config.MAX_JOBS_PER_PORTAL:
                break

            query = f"{role_kw} {sector_kw}"
            logger.info(f"[{self.portal_id}] Searching: '{query}'")

            # Fetch multiple pages
            for page in range(1, 4):   # pages 1-3
                jobs = await self._fetch_page(query, page, seen_ids)
                raw_jobs.extend(jobs)
                if len(raw_jobs) >= config.MAX_JOBS_PER_PORTAL or not jobs:
                    break

        logger.info(f"[{self.portal_id}] Total raw jobs collected: {len(raw_jobs)}")
        return raw_jobs[:config.MAX_JOBS_PER_PORTAL]

    async def _fetch_page(self, query: str, page: int, seen_ids: set) -> List[RawJob]:
        params = {
            "noOfResults": 20,
            "urlType":     "search_by_keyword",
            "searchType":  "adv",
            "keyword":     query,
            "pageNo":      page,
            "experienceMin": self._MIN_EXP,
            "experienceMax": self._MAX_EXP,
            "k":           query,
            "seoKey":      query.lower().replace(" ", "-"),
        }

        # Naukri API requires these specific headers
        extra_headers = {
            "Referer":         "https://www.naukri.com/",
            "appid":           "109",
            "systemid":        "Naukri",
            "x-requested-with":"XMLHttpRequest",
        }

        try:
            resp = await self._aget(self._SEARCH_API, params=params, extra_headers=extra_headers)
            data = resp.json()
        except Exception as exc:
            logger.warning(f"[{self.portal_id}] API request failed for '{query}' page {page}: {exc}")
            return []

        jobs_data = data.get("jobDetails", [])
        if not jobs_data:
            logger.debug(f"[{self.portal_id}] No results for '{query}' page {page}")
            return []

        results: List[RawJob] = []
        for jd in jobs_data:
            job_id = str(jd.get("jobId", ""))
            if job_id in seen_ids:
                continue
            seen_ids.add(job_id)

            title    = jd.get("title", "").strip()
            company  = jd.get("companyName", "").strip()
            location = ", ".join(jd.get("placeholders", [{}])[0].get("label", "").split(",")[:2])
            job_url  = jd.get("jdURL", "")
            if not job_url.startswith("http"):
                job_url = self.base_url + job_url

            # Build a rich text blob for Gemini
            snippet_parts = [
                f"Title: {title}",
                f"Company: {company}",
                f"Location: {location}",
                f"Experience: {jd.get('experienceText', '')}",
                f"Salary: {jd.get('placeholders', [{}])[-1].get('label', 'Not disclosed')}",
                f"Posted: {jd.get('footerPlaceholderLabel', '')}",
                f"Description: {jd.get('jobDescription', '')[:500]}",
                f"Tags: {', '.join(jd.get('tagsAndSkills', '').split(',')[:10])}",
            ]
            html_snippet = "\n".join(snippet_parts)

            results.append(RawJob(
                portal       = self.portal_name,
                title        = title,
                company      = company,
                location     = location,
                url          = job_url,
                html_snippet = html_snippet,
                posted_date  = jd.get("footerPlaceholderLabel", ""),
                salary       = str(jd.get("placeholders", [{}])[-1].get("label", "")),
                experience   = jd.get("experienceText", ""),
                description  = jd.get("jobDescription", "")[:300],
                market       = self.market,
            ))

        logger.info(f"[{self.portal_id}] '{query}' page {page} → {len(results)} jobs")
        return results
