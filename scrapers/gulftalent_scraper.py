"""
scrapers/gulftalent_scraper.py — GulfTalent.com scraper (UAE & Gulf).

GulfTalent is a senior-focused portal in the Gulf region.
Serves SSR HTML pages. BS4 parsing is sufficient.

Search URL: https://www.gulftalent.com/jobs/search?query=CIO&country=ae&years=15
"""
from __future__ import annotations

from typing import List

from bs4 import BeautifulSoup

import config
from scrapers.base_scraper import BaseScraper, RawJob
from utils.logger import logger


class GulfTalentScraper(BaseScraper):

    portal_name = "GulfTalent"
    portal_id   = "gulftalent"
    base_url    = "https://www.gulftalent.com"
    market      = "UAE"

    _SEARCH_URL = "https://www.gulftalent.com/jobs/search"

    _QUERIES = [
        "CIO Banking", "CTO Financial Services", "Head IT Banking",
        "Chief Digital Officer", "Director IT Finance", "VP IT",
        "Head Technology Fintech", "Group CIO",
    ]

    async def scrape(self) -> List[RawJob]:
        if not self._is_enabled():
            logger.info(f"[{self.portal_id}] Disabled in config — skipping.")
            return []

        raw_jobs: List[RawJob] = []
        seen_urls: set = set()

        for q in self._QUERIES:
            if len(raw_jobs) >= config.MAX_JOBS_PER_PORTAL:
                break
            jobs = await self._search(q, seen_urls)
            raw_jobs.extend(jobs)

        logger.info(f"[{self.portal_id}] Total raw jobs: {len(raw_jobs)}")
        return raw_jobs[:config.MAX_JOBS_PER_PORTAL]

    async def _search(self, query: str, seen_urls: set) -> List[RawJob]:
        params = {
            "query":   query,
            "country": "ae",
            "years":   str(config.MIN_EXPERIENCE_YEARS),
        }
        logger.info(f"[{self.portal_id}] Searching: '{query}'")

        try:
            soup = await self._page_soup(self._SEARCH_URL, params=params)
        except Exception as exc:
            logger.warning(f"[{self.portal_id}] Failed for '{query}': {exc}")
            return []

        # GulfTalent job cards: div.job-listing or article.job
        cards = soup.select("div.job-listing, article.job, li.job-item, div[class*='job-card']")
        if not cards:
            cards = soup.select("a[href*='/jobs/']")

        results: List[RawJob] = []
        for card in cards[:20]:
            try:
                job = self._parse_card(card)
                if job and job.url not in seen_urls:
                    seen_urls.add(job.url)
                    results.append(job)
            except Exception as exc:
                logger.debug(f"[{self.portal_id}] Parse error: {exc}")

        logger.info(f"[{self.portal_id}] '{query}' → {len(results)} jobs")
        return results

    def _parse_card(self, card) -> RawJob | None:
        title_el = (
            card.select_one("h2 a, h3 a, .job-title, a.title") or
            card if card.name == "a" else None
        )
        if not title_el:
            return None

        if title_el.name == "a":
            title = title_el.get_text(strip=True)
            url   = title_el.get("href", "")
        else:
            title = title_el.get_text(strip=True)
            url   = title_el.get("href", "")

        if not url.startswith("http"):
            url = self.base_url + url

        comp_el  = card.select_one(".company-name, .employer, span.company")
        loc_el   = card.select_one(".location, .country, span.location")
        exp_el   = card.select_one(".experience, .exp, span.exp")
        sal_el   = card.select_one(".salary, .compensation")
        date_el  = card.select_one("time, .date-posted, .posted")

        company  = comp_el.get_text(strip=True) if comp_el else "Unknown"
        location = loc_el.get_text(strip=True) if loc_el else "UAE"
        exp      = exp_el.get_text(strip=True) if exp_el else ""
        salary   = sal_el.get_text(strip=True) if sal_el else ""
        posted   = date_el.get("datetime", date_el.get_text(strip=True) if date_el else "")

        return RawJob(
            portal       = self.portal_name,
            title        = title,
            company      = company,
            location     = location,
            url          = url,
            html_snippet = card.get_text(separator="\n", strip=True)[:1500],
            posted_date  = posted,
            salary       = salary,
            experience   = exp,
            market       = self.market,
        )
