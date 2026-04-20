"""
scrapers/dubizzle_scraper.py — Dubizzle Jobs / OLX UAE scraper.

Dubizzle (now part of OLX group) has a jobs section popular in UAE.
Search URL: https://uae.dubizzle.com/jobs/information-technology/?keywords=CIO+Banking
"""
from __future__ import annotations

from typing import List
from urllib.parse import quote_plus

from bs4 import BeautifulSoup

import config
from scrapers.base_scraper import BaseScraper, RawJob
from utils.logger import logger


class DubizzleScraper(BaseScraper):

    portal_name = "Dubizzle"
    portal_id   = "dubizzle"
    base_url    = "https://uae.dubizzle.com"
    market      = "UAE"

    _SEARCH_URL = "https://uae.dubizzle.com/jobs/information-technology/"

    _SEARCH_TERMS = [
        "CIO Banking", "CTO Financial Services",
        "Head of IT", "Chief Digital Officer", "Director IT",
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
        params = {"keywords": term}
        logger.info(f"[{self.portal_id}] Searching: '{term}'")

        try:
            soup = await self._page_soup(self._SEARCH_URL, params=params)
        except Exception as exc:
            logger.warning(f"[{self.portal_id}] HTTP failed for '{term}': {exc}. Trying browser…")
            try:
                url = f"{self._SEARCH_URL}?keywords={quote_plus(term)}"
                html = await self._browser_page(url)
                soup = BeautifulSoup(html, "lxml")
            except Exception as exc2:
                logger.error(f"[{self.portal_id}] Browser failed: {exc2}")
                return []

        cards = soup.select("article, li[class*='listing'], div[class*='listing-item'], div[data-testid*='listing']")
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

        logger.info(f"[{self.portal_id}] '{term}' → {len(results)} jobs")
        return results

    def _parse_card(self, card) -> RawJob | None:
        title_el = (
            card.select_one("h2 a, h3 a, span[data-testid='listing-title'], a.title") or
            (card if card.name == "a" else None)
        )
        if not title_el:
            return None

        title = title_el.get_text(strip=True)
        url   = title_el.get("href", "")
        if not url.startswith("http"):
            url = self.base_url + url

        comp_el = card.select_one(".seller, .company, [data-testid='company-name']")
        loc_el  = card.select_one(".location, [data-testid='listing-location']")
        date_el = card.select_one("time, [data-testid='listing-date']")
        sal_el  = card.select_one(".price, .salary, [data-testid='listing-price']")

        return RawJob(
            portal       = self.portal_name,
            title        = title,
            company      = comp_el.get_text(strip=True) if comp_el else "Unknown",
            location     = loc_el.get_text(strip=True) if loc_el else "UAE",
            url          = url,
            html_snippet = card.get_text(separator="\n", strip=True)[:1500],
            posted_date  = date_el.get("datetime", date_el.get_text(strip=True) if date_el else ""),
            salary       = sal_el.get_text(strip=True) if sal_el else "",
            market       = self.market,
        )
