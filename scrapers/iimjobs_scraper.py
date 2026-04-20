"""
scrapers/iimjobs_scraper.py — IIMJobs.com scraper (India).

IIMJobs is a premium portal focused on management & leadership roles.
It serves paginated HTML listings. We parse the job cards with BS4,
then hand each card's text blob to Gemini for structured extraction.

IIMJobs URL pattern:
  https://www.iimjobs.com/j/information-technology-it-infrastructure-jobs-2-15-20.html?search=CIO+Banking&exp=15

Note: IIMJobs may require browser rendering for some sections.
We try plain HTTP first; fall back to Playwright if JS gating detected.
"""
from __future__ import annotations

from typing import List
from urllib.parse import quote_plus

import config
from scrapers.base_scraper import BaseScraper, RawJob
from utils.logger import logger


class IIMJobsScraper(BaseScraper):

    portal_name = "IIMJobs"
    portal_id   = "iimjobs"
    base_url    = "https://www.iimjobs.com"
    market      = "India"

    _SEARCH_URL = "https://www.iimjobs.com/j/information-technology-it-infrastructure-jobs-2-15-20.html"

    async def scrape(self) -> List[RawJob]:
        if not self._is_enabled():
            logger.info(f"[{self.portal_id}] Disabled in config — skipping.")
            return []

        raw_jobs: List[RawJob] = []
        seen_urls: set = set()

        search_terms = [
            "CIO Banking", "CTO Financial Services", "Head of IT Banking",
            "VP IT NBFC", "Director IT Fintech", "Chief Digital Officer Banking",
            "Head Technology Insurance", "Group CIO",
        ]

        for term in search_terms:
            if len(raw_jobs) >= config.MAX_JOBS_PER_PORTAL:
                break
            jobs = await self._search(term, seen_urls)
            raw_jobs.extend(jobs)

        logger.info(f"[{self.portal_id}] Total raw jobs collected: {len(raw_jobs)}")
        return raw_jobs[:config.MAX_JOBS_PER_PORTAL]

    async def _search(self, term: str, seen_urls: set) -> List[RawJob]:
        params = {"search": term, "exp": str(config.MIN_EXPERIENCE_YEARS)}
        logger.info(f"[{self.portal_id}] Searching: '{term}'")

        try:
            soup = await self._page_soup(self._SEARCH_URL, params=params)
        except Exception as exc:
            logger.warning(f"[{self.portal_id}] HTTP fetch failed for '{term}': {exc}. Trying browser…")
            try:
                url = f"{self._SEARCH_URL}?search={quote_plus(term)}&exp={config.MIN_EXPERIENCE_YEARS}"
                html = await self._browser_page(url)
                from bs4 import BeautifulSoup
                soup = BeautifulSoup(html, "lxml")
            except Exception as exc2:
                logger.error(f"[{self.portal_id}] Browser also failed for '{term}': {exc2}")
                return []

        # IIMJobs job cards: <li class="job-bx">
        cards = soup.select("li.job-bx, div.job-article, article.job-listing")
        if not cards:
            # Fallback: try generic job link extraction
            cards = soup.select("a[href*='/j/']")
            logger.debug(f"[{self.portal_id}] Fallback link selector found {len(cards)} items")

        results: List[RawJob] = []
        for card in cards[:20]:
            try:
                job = self._parse_card(card)
                if job and job.url not in seen_urls:
                    seen_urls.add(job.url)
                    results.append(job)
            except Exception as exc:
                logger.debug(f"[{self.portal_id}] Card parse error: {exc}")

        logger.info(f"[{self.portal_id}] '{term}' → {len(results)} jobs")
        return results

    def _parse_card(self, card) -> RawJob | None:
        # Title
        title_el = (
            card.select_one("h2 a, h3 a, .job-title a, a.job-title") or
            card.select_one("a[href*='/j/']")
        )
        if not title_el:
            return None
        title = title_el.get_text(strip=True)
        url   = title_el.get("href", "")
        if not url.startswith("http"):
            url = self.base_url + url

        # Company
        company_el = card.select_one(".company, .comp-name, span.company-name, .job-company")
        company = company_el.get_text(strip=True) if company_el else "Unknown"

        # Location
        loc_el = card.select_one(".location, .loc, span.loc, .job-location")
        location = loc_el.get_text(strip=True) if loc_el else "India"

        # Experience
        exp_el = card.select_one(".exp, .experience, span.exp")
        experience = exp_el.get_text(strip=True) if exp_el else ""

        # Salary
        sal_el = card.select_one(".salary, .sal, .comp")
        salary = sal_el.get_text(strip=True) if sal_el else ""

        # Full card text for Gemini
        html_snippet = card.get_text(separator="\n", strip=True)[:1500]

        return RawJob(
            portal       = self.portal_name,
            title        = title,
            company      = company,
            location     = location,
            url          = url,
            html_snippet = html_snippet,
            experience   = experience,
            salary       = salary,
            market       = self.market,
        )
