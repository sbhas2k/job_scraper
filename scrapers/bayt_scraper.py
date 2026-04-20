"""
scrapers/bayt_scraper.py — Bayt.com scraper (UAE & Middle East).

Bayt.com is the largest job portal in the Arab world.
Its search results are server-side rendered HTML, so BS4 is sufficient.

Search URL pattern:
  https://www.bayt.com/en/uae/jobs/cio-jobs/?filters[field_pay_period_id][0]=5
  &filters[field_experience_ids][0]=5  (15+ years experience filter ID)
"""
from __future__ import annotations

from typing import List
from urllib.parse import quote_plus

from bs4 import BeautifulSoup

import config
from scrapers.base_scraper import BaseScraper, RawJob
from utils.logger import logger


class BaytScraper(BaseScraper):

    portal_name = "Bayt"
    portal_id   = "bayt"
    base_url    = "https://www.bayt.com"
    market      = "UAE"

    # Bayt experience filter — 5 = 15+ years (confirmed from Bayt filter panel)
    _EXP_FILTER = "5"

    _SEARCH_TERMS = [
        ("cio", "UAE"),
        ("cto", "UAE"),
        ("head-of-it", "UAE"),
        ("vp-it", "UAE"),
        ("chief-digital-officer", "UAE"),
        ("head-of-technology", "UAE"),
        ("director-information-technology", "UAE"),
    ]

    _SECTOR_FILTERS = {
        "Banking":   "2",
        "Fintech":   "65",
        "Insurance": "14",
    }

    async def scrape(self) -> List[RawJob]:
        if not self._is_enabled():
            logger.info(f"[{self.portal_id}] Disabled in config — skipping.")
            return []

        raw_jobs: List[RawJob] = []
        seen_urls: set = set()

        for role_slug, country in self._SEARCH_TERMS:
            if len(raw_jobs) >= config.MAX_JOBS_PER_PORTAL:
                break
            jobs = await self._scrape_role(role_slug, country, seen_urls)
            raw_jobs.extend(jobs)

        logger.info(f"[{self.portal_id}] Total raw jobs: {len(raw_jobs)}")
        return raw_jobs[:config.MAX_JOBS_PER_PORTAL]

    async def _scrape_role(self, role_slug: str, country: str, seen_urls: set) -> List[RawJob]:
        url = f"{self.base_url}/en/uae/jobs/{role_slug}-jobs/"
        params = {
            "filters[field_experience_ids][0]": self._EXP_FILTER,
            "filters[field_industry_ids][0]":   "2",   # Banking
        }

        logger.info(f"[{self.portal_id}] Scraping: {url}")

        results: List[RawJob] = []
        for page in range(1, 4):
            page_url = url if page == 1 else f"{url}{page}/"
            try:
                soup = await self._page_soup(page_url, params=params if page == 1 else None)
            except Exception as exc:
                logger.warning(f"[{self.portal_id}] Failed to fetch {page_url}: {exc}")
                break

            cards = soup.select("li[data-js-job], article.has-pointer-d, div.intl-job-data")
            if not cards:
                cards = soup.select("li.list-item")
            if not cards:
                logger.debug(f"[{self.portal_id}] No job cards on page {page}")
                break

            for card in cards:
                try:
                    job = self._parse_card(card)
                    if job and job.url not in seen_urls:
                        seen_urls.add(job.url)
                        results.append(job)
                except Exception as exc:
                    logger.debug(f"[{self.portal_id}] Card parse error: {exc}")

            # Check for next page
            next_btn = soup.select_one("a.pager-next, a[rel='next']")
            if not next_btn:
                break

        logger.info(f"[{self.portal_id}] '{role_slug}' → {len(results)} jobs")
        return results

    def _parse_card(self, card) -> RawJob | None:
        # Title & URL
        title_el = (
            card.select_one("h2 a, h3 a, .jb-title a, a[data-js-job-title-link]") or
            card.select_one("a[href*='/job/']")
        )
        if not title_el:
            return None

        title = title_el.get_text(strip=True)
        url   = title_el.get("href", "")
        if not url.startswith("http"):
            url = self.base_url + url

        # Company
        comp_el = card.select_one(".jb-comp-name, .t-default, span[data-automation='job-item-company-name']")
        company = comp_el.get_text(strip=True) if comp_el else "Unknown"

        # Location
        loc_el = card.select_one(".jb-loc, span[data-automation='job-item-location'], .t-muted")
        location = loc_el.get_text(strip=True) if loc_el else "UAE"

        # Experience
        exp_el = card.select_one(".years-exp, span[data-automation='job-item-experience']")
        experience = exp_el.get_text(strip=True) if exp_el else ""

        # Date posted
        date_el = card.select_one("time, .t-hint")
        posted  = date_el.get("datetime", date_el.get_text(strip=True) if date_el else "")

        # Salary
        sal_el = card.select_one(".salary, .t-success")
        salary = sal_el.get_text(strip=True) if sal_el else ""

        html_snippet = card.get_text(separator="\n", strip=True)[:1500]

        return RawJob(
            portal       = self.portal_name,
            title        = title,
            company      = company,
            location     = location,
            url          = url,
            html_snippet = html_snippet,
            posted_date  = posted,
            salary       = salary,
            experience   = experience,
            market       = self.market,
        )
