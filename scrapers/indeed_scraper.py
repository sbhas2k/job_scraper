"""
scrapers/indeed_scraper.py — Indeed scraper for India and UAE.

Indeed serves an accessible HTML search page.
Search URL pattern:
  India: https://in.indeed.com/jobs?q=CIO+Banking&l=India&explvl=senior_level&fromage=30
  UAE:   https://ae.indeed.com/jobs?q=CIO+Banking&l=Dubai&explvl=senior_level&fromage=30
"""
from __future__ import annotations

from typing import List
from urllib.parse import quote_plus

from bs4 import BeautifulSoup

import config
from scrapers.base_scraper import BaseScraper, RawJob
from utils.logger import logger


class IndeedIndiaScraper(BaseScraper):

    portal_name = "Indeed India"
    portal_id   = "indeed_in"
    base_url    = "https://in.indeed.com"
    market      = "India"

    _LOCATION = "India"

    _SEARCH_TERMS = [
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

        for term in self._SEARCH_TERMS:
            if len(raw_jobs) >= config.MAX_JOBS_PER_PORTAL:
                break
            jobs = await self._search(term, seen_ids)
            raw_jobs.extend(jobs)

        logger.info(f"[{self.portal_id}] Total raw jobs: {len(raw_jobs)}")
        return raw_jobs[:config.MAX_JOBS_PER_PORTAL]

    async def _search(self, term: str, seen_ids: set) -> List[RawJob]:
        search_url = f"{self.base_url}/jobs"
        params = {
            "q":       term,
            "l":       self._LOCATION,
            "explvl":  "senior_level",
            "fromage": "30",   # last 30 days
            "limit":   "25",
        }
        logger.info(f"[{self.portal_id}] Searching: '{term}' in {self._LOCATION}")

        try:
            resp = await self._aget(
                search_url, params=params,
                extra_headers={"Referer": self.base_url + "/"}
            )
            soup = BeautifulSoup(resp.text, "lxml")
        except Exception as exc:
            logger.warning(f"[{self.portal_id}] Failed for '{term}': {exc}. Trying browser…")
            try:
                from urllib.parse import urlencode
                url = f"{search_url}?{urlencode(params)}"
                html = await self._browser_page(url)
                soup = BeautifulSoup(html, "lxml")
            except Exception as exc2:
                logger.error(f"[{self.portal_id}] Browser also failed: {exc2}")
                return []

        # Indeed job cards use data-jk attribute as job key
        cards = soup.select("div.job_seen_beacon, div[data-jk], li.css-5lfssm")
        if not cards:
            cards = soup.select("a[data-jk]")

        results: List[RawJob] = []
        for card in cards:
            try:
                job = self._parse_card(card, seen_ids)
                if job:
                    results.append(job)
            except Exception as exc:
                logger.debug(f"[{self.portal_id}] Parse error: {exc}")

        logger.info(f"[{self.portal_id}] '{term}' → {len(results)} jobs")
        return results

    def _parse_card(self, card, seen_ids: set) -> RawJob | None:
        # Job key (unique ID)
        jk = card.get("data-jk", "")
        if not jk:
            link = card.select_one("a[data-jk]")
            jk   = link.get("data-jk", "") if link else ""

        if not jk or jk in seen_ids:
            return None
        seen_ids.add(jk)

        # Title
        title_el = card.select_one(
            "h2.jobTitle span[title], h2.jobTitle a, span.jcs-JobTitle, a.jcs-JobTitle"
        )
        title = title_el.get("title", title_el.get_text(strip=True)) if title_el else "Unknown"

        # Company
        comp_el = card.select_one("span.companyName, a.companyName, [data-testid='company-name']")
        company = comp_el.get_text(strip=True) if comp_el else "Unknown"

        # Location
        loc_el = card.select_one("div.companyLocation, [data-testid='text-location']")
        location = loc_el.get_text(strip=True) if loc_el else self._LOCATION

        # Salary snippet
        sal_el = card.select_one(".salary-snippet, div.salaryOnly, [data-testid='attribute_snippet_testid']")
        salary = sal_el.get_text(strip=True) if sal_el else ""

        # Date
        date_el = card.select_one("span.date")
        posted = date_el.get_text(strip=True) if date_el else ""

        apply_url = f"{self.base_url}/viewjob?jk={jk}"
        html_snippet = card.get_text(separator="\n", strip=True)[:1500]

        return RawJob(
            portal       = self.portal_name,
            title        = title,
            company      = company,
            location     = location,
            url          = apply_url,
            html_snippet = html_snippet,
            posted_date  = posted,
            salary       = salary,
            market       = self.market,
        )


class IndeedUAEScraper(IndeedIndiaScraper):
    """UAE-specific Indeed scraper."""
    portal_id   = "indeed_ae"
    portal_name = "Indeed UAE"
    base_url    = "https://ae.indeed.com"
    market      = "UAE"
    _LOCATION   = "Dubai"
    _SEARCH_TERMS = [
        "CIO Banking UAE", "CTO Financial Services Dubai",
        "Head of IT Banking UAE", "VP IT Dubai",
        "Director IT UAE", "Chief Digital Officer UAE",
        "Head Technology BFSI UAE",
    ]
