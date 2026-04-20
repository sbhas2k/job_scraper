"""
scrapers/hirist_scraper.py — Hirist.tech scraper (India, senior IT roles).

Hirist.tech specialises in technology leadership roles in India.
Uses BS4 HTML parsing.

Search URL: https://www.hirist.tech/j/it-jobs-1.html?q=CIO&minExp=15
"""
from __future__ import annotations

from typing import List
from urllib.parse import quote_plus

import config
from scrapers.base_scraper import BaseScraper, RawJob
from utils.logger import logger


class HiristScraper(BaseScraper):

    portal_name = "Hirist"
    portal_id   = "hirist"
    base_url    = "https://www.hirist.tech"
    market      = "India"

    _SEARCH_URL = "https://www.hirist.tech/j/it-jobs-1.html"

    _SEARCH_TERMS = [
        "CIO Banking", "CTO Financial Services", "Head IT Banking",
        "VP IT", "Director IT Fintech", "Chief Digital Officer",
        "Head Technology", "Group CIO",
    ]

    async def scrape(self) -> List[RawJob]:
        if not self._is_enabled():
            logger.info(f"[{self.portal_id}] Disabled in config — skipping.")
            return []

        raw_jobs: List[RawJob] = []
        seen_urls: set = set()

        for term in self._SEARCH_TERMS:
            if len(raw_jobs) >= config.MAX_JOBS_PER_PORTAL:
                break
            jobs = await self._search(term, seen_urls)
            raw_jobs.extend(jobs)

        logger.info(f"[{self.portal_id}] Total raw jobs: {len(raw_jobs)}")
        return raw_jobs[:config.MAX_JOBS_PER_PORTAL]

    async def _search(self, term: str, seen_urls: set) -> List[RawJob]:
        params = {
            "q":      term,
            "minExp": str(config.MIN_EXPERIENCE_YEARS),
        }
        logger.info(f"[{self.portal_id}] Searching: '{term}'")

        try:
            soup = await self._page_soup(self._SEARCH_URL, params=params)
        except Exception as exc:
            logger.warning(f"[{self.portal_id}] Failed for '{term}': {exc}")
            return []

        cards = soup.select("li.job-card, div.job-card, article.job, div[class*='listing']")
        if not cards:
            cards = soup.select("a[href*='/j/']")

        results: List[RawJob] = []
        for card in cards[:20]:
            try:
                job = self._parse_card(card)
                if job and job.url not in seen_urls:
                    seen_urls.add(job.url)
                    results.append(job)
            except Exception as exc:
                logger.debug(f"[{self.portal_id}] Parse error: {exc}")

        logger.info(f"[{self.portal_id}] '{term}' → {len(results)} jobs")
        return results

    def _parse_card(self, card) -> RawJob | None:
        title_el = (
            card.select_one("h2 a, h3 a, .job-title, a.title, a[href*='/j/']") or
            (card if card.name == "a" else None)
        )
        if not title_el:
            return None

        title = title_el.get_text(strip=True)
        url   = title_el.get("href", "")
        if not url.startswith("http"):
            url = self.base_url + url

        comp_el = card.select_one(".company, .employer, .org-name")
        loc_el  = card.select_one(".location, .place, .loc")
        exp_el  = card.select_one(".experience, .exp")
        sal_el  = card.select_one(".salary, .comp")

        return RawJob(
            portal       = self.portal_name,
            title        = title,
            company      = comp_el.get_text(strip=True) if comp_el else "Unknown",
            location     = loc_el.get_text(strip=True) if loc_el else "India",
            url          = url,
            html_snippet = card.get_text(separator="\n", strip=True)[:1500],
            experience   = exp_el.get_text(strip=True) if exp_el else "",
            salary       = sal_el.get_text(strip=True) if sal_el else "",
            market       = self.market,
        )
