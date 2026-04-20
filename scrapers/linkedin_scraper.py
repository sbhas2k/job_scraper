"""
scrapers/linkedin_scraper.py — LinkedIn Jobs scraper (India + UAE).

LinkedIn is heavily JS-driven. We use two approaches:
  1. Public job search URL (no login) — works for previews
  2. LinkedIn's internal voyager API — returns JSON directly

LinkedIn public search pattern:
  https://www.linkedin.com/jobs/search/?keywords=CIO+Banking&location=India&f_E=5&f_E=6

f_E=5 → Director | f_E=6 → Executive  (experience levels)
"""
from __future__ import annotations

import re
from typing import List
from urllib.parse import quote_plus, urlencode

from bs4 import BeautifulSoup

import config
from scrapers.base_scraper import BaseScraper, RawJob
from utils.logger import logger


class LinkedInScraper(BaseScraper):

    portal_name = "LinkedIn"
    portal_id   = "linkedin"
    base_url    = "https://www.linkedin.com"
    market      = "India"   # Overridden in UAE subclass

    _JOBS_URL = "https://www.linkedin.com/jobs-guest/jobs/api/seeMoreJobPostings/search"
    _JOB_DETAIL_URL = "https://www.linkedin.com/jobs-guest/jobs/api/jobPosting/{job_id}"

    _LOCATION = "India"

    _SEARCH_QUERIES = [
        "CIO Banking", "CTO Financial Services", "Head of IT Banking",
        "VP IT NBFC", "Director IT Fintech", "Chief Digital Officer Insurance",
        "Head Technology Banking", "Group CIO BFSI",
    ]

    async def scrape(self) -> List[RawJob]:
        if not self._is_enabled():
            logger.info(f"[{self.portal_id}] Disabled in config — skipping.")
            return []

        raw_jobs: List[RawJob] = []
        seen_ids: set = set()

        for query in self._SEARCH_QUERIES:
            if len(raw_jobs) >= config.MAX_JOBS_PER_PORTAL:
                break
            jobs = await self._search_query(query, seen_ids)
            raw_jobs.extend(jobs)

        logger.info(f"[{self.portal_id}] Total raw jobs: {len(raw_jobs)}")
        return raw_jobs[:config.MAX_JOBS_PER_PORTAL]

    async def _search_query(self, query: str, seen_ids: set) -> List[RawJob]:
        """Use LinkedIn guest API for job listings."""
        logger.info(f"[{self.portal_id}] Searching: '{query}' in {self._LOCATION}")
        params = {
            "keywords":    query,
            "location":    self._LOCATION,
            "f_E":         ["5", "6"],   # Director + Executive levels
            "f_TPR":       "r2592000",   # Last 30 days
            "start":       0,
            "count":       25,
        }

        extra_headers = {
            "Referer": "https://www.linkedin.com/jobs/search/",
            "X-Li-Lang": "en_US",
            "X-Requested-With": "XMLHttpRequest",
        }

        results: List[RawJob] = []
        for start in [0, 25]:
            params["start"] = start
            try:
                resp = await self._aget(self._JOBS_URL, params=params, extra_headers=extra_headers)
                soup = BeautifulSoup(resp.text, "lxml")
            except Exception as exc:
                logger.warning(f"[{self.portal_id}] Request failed at start={start}: {exc}")
                break

            job_cards = soup.select("li")
            if not job_cards:
                break

            for card in job_cards:
                try:
                    job = await self._parse_card(card, seen_ids)
                    if job:
                        results.append(job)
                except Exception as exc:
                    logger.debug(f"[{self.portal_id}] Card parse error: {exc}")

            if len(job_cards) < 25:
                break

        logger.info(f"[{self.portal_id}] '{query}' → {len(results)} jobs")
        return results

    async def _parse_card(self, card, seen_ids: set) -> RawJob | None:
        # Job ID from data-entity-urn or id attribute
        entity_urn = card.get("data-entity-urn", "")
        job_id = entity_urn.split(":")[-1] if entity_urn else ""
        if not job_id:
            link = card.select_one("a[href*='/jobs/view/']")
            if link:
                m = re.search(r"/jobs/view/(\d+)", link.get("href", ""))
                job_id = m.group(1) if m else ""

        if not job_id or job_id in seen_ids:
            return None
        seen_ids.add(job_id)

        # Basic fields from card
        title_el   = card.select_one("h3, .base-search-card__title, a.job-card-list__title")
        company_el = card.select_one("h4, .base-search-card__subtitle, a.job-card-container__company-name")
        loc_el     = card.select_one(".job-search-card__location, .base-search-card__metadata span")
        date_el    = card.select_one("time, .job-search-card__listdate")

        title    = title_el.get_text(strip=True) if title_el else "Unknown"
        company  = company_el.get_text(strip=True) if company_el else "Unknown"
        location = loc_el.get_text(strip=True) if loc_el else self._LOCATION
        date     = date_el.get("datetime", date_el.get_text(strip=True) if date_el else "")

        # Fetch job detail for description + experience
        detail_html = ""
        try:
            detail_url = self._JOB_DETAIL_URL.format(job_id=job_id)
            detail_resp = await self._aget(detail_url)
            detail_soup = BeautifulSoup(detail_resp.text, "lxml")
            desc_el = detail_soup.select_one(".show-more-less-html__markup, .description__text")
            detail_html = desc_el.get_text(separator="\n", strip=True)[:1000] if desc_el else ""
        except Exception:
            pass

        apply_url = f"https://www.linkedin.com/jobs/view/{job_id}"

        snippet = "\n".join([
            f"Title: {title}",
            f"Company: {company}",
            f"Location: {location}",
            f"Posted: {date}",
            f"Description:\n{detail_html}",
        ])

        return RawJob(
            portal       = self.portal_name,
            title        = title,
            company      = company,
            location     = location,
            url          = apply_url,
            html_snippet = snippet,
            posted_date  = date,
            description  = detail_html[:300],
            market       = self.market,
        )


class LinkedInUAEScraper(LinkedInScraper):
    """UAE-specific LinkedIn scraper."""
    portal_id   = "linkedin_ae"
    market      = "UAE"
    _LOCATION   = "United Arab Emirates"
    _SEARCH_QUERIES = [
        "CIO Banking Dubai", "CTO Financial Services UAE",
        "Head of IT Banking UAE", "VP IT Dubai",
        "Director IT UAE", "Chief Digital Officer UAE",
        "Head Technology BFSI UAE", "Group CIO UAE",
    ]
