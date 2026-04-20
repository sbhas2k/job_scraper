"""
scrapers/naukrigulf_scraper.py — NaukriGulf.com scraper (UAE/Gulf market).

NaukriGulf is the Gulf extension of Naukri.com.
Uses similar internal JSON API as Naukri India.

API: https://www.naukrigulf.com/njapi/v2/public/jobs/search
"""
from __future__ import annotations

from typing import List

import config
from scrapers.base_scraper import BaseScraper, RawJob
from utils.logger import logger


class NaukriGulfScraper(BaseScraper):

    portal_name = "NaukriGulf"
    portal_id   = "naukrigulf"
    base_url    = "https://www.naukrigulf.com"
    market      = "UAE"

    _SEARCH_API = "https://www.naukrigulf.com/njapi/v2/public/jobs/search"
    _SEARCH_TERMS = [
        "CIO Banking", "CTO Financial Services", "Head IT UAE",
        "VP IT Dubai", "Chief Digital Officer UAE", "Director IT Finance UAE",
        "Head Technology Banking UAE", "Group CIO UAE",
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
            jobs = await self._fetch_jobs(term, seen_ids)
            raw_jobs.extend(jobs)

        logger.info(f"[{self.portal_id}] Total raw jobs: {len(raw_jobs)}")
        return raw_jobs[:config.MAX_JOBS_PER_PORTAL]

    async def _fetch_jobs(self, term: str, seen_ids: set) -> List[RawJob]:
        params = {
            "keyword":     term,
            "location":    "UAE",
            "experienceMin": config.MIN_EXPERIENCE_YEARS,
            "noOfResults": 20,
            "pageNo":      1,
        }
        extra_headers = {
            "Referer":    "https://www.naukrigulf.com/",
            "appid":      "109",
            "systemid":   "NaukriGulf",
        }

        logger.info(f"[{self.portal_id}] Searching: '{term}'")
        try:
            resp = await self._aget(self._SEARCH_API, params=params, extra_headers=extra_headers)
            data = resp.json()
        except Exception as exc:
            logger.warning(f"[{self.portal_id}] Failed for '{term}': {exc}")
            return []

        job_list = (
            data.get("jobDetails") or
            data.get("jobs") or
            data.get("data", {}).get("jobs", [])
        )

        results: List[RawJob] = []
        for jd in job_list:
            jid = str(jd.get("jobId", jd.get("id", "")))
            if jid in seen_ids:
                continue
            seen_ids.add(jid)

            title   = jd.get("title", jd.get("jobTitle", "")).strip()
            company = jd.get("companyName", jd.get("company", "")).strip()
            loc     = jd.get("location", jd.get("jobLocation", "UAE")).strip()
            job_url = jd.get("jdURL", jd.get("applyUrl", ""))
            if not job_url.startswith("http"):
                job_url = self.base_url + job_url

            exp_text = jd.get("experienceText", f"{jd.get('experienceMin','')}–{jd.get('experienceMax','')} yrs")
            desc = jd.get("jobDescription", "")[:400]

            # Check for UAE national / Arabic-only restriction
            is_expat_ok = not any(
                kw.lower() in desc.lower() or kw.lower() in title.lower()
                for kw in config.UAE_EXCLUSION_KEYWORDS
            )

            snippet = "\n".join([
                f"Title: {title}",
                f"Company: {company}",
                f"Location: {loc}",
                f"Experience: {exp_text}",
                f"Salary: {jd.get('salary', 'Not disclosed')}",
                f"Description: {desc}",
                f"ExpetFriendly: {is_expat_ok}",
            ])

            results.append(RawJob(
                portal       = self.portal_name,
                title        = title,
                company      = company,
                location     = loc,
                url          = job_url,
                html_snippet = snippet,
                experience   = exp_text,
                salary       = str(jd.get("salary", "")),
                description  = desc,
                market       = self.market,
            ))

        logger.info(f"[{self.portal_id}] '{term}' → {len(results)} jobs")
        return results
