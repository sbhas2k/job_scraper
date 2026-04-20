"""
scrapers/foundit_scraper.py — Foundit.in (formerly Monster India) scraper.

Foundit exposes a JSON search endpoint used by its own React frontend.
We replicate that XHR call for efficient, structured data retrieval.

API endpoint: https://www.foundit.in/middleware/jobsearch/search
"""
from __future__ import annotations

import json
from typing import List

import config
from scrapers.base_scraper import BaseScraper, RawJob
from utils.logger import logger


class FounditScraper(BaseScraper):

    portal_name = "Foundit"
    portal_id   = "foundit"
    base_url    = "https://www.foundit.in"
    market      = "India"

    _SEARCH_URL = "https://www.foundit.in/middleware/jobsearch/search"

    _SEARCH_TERMS = [
        "CIO Banking", "CTO Financial Services", "Head IT NBFC",
        "VP IT Fintech", "Director IT Insurance", "Chief Digital Officer",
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
            jobs = await self._fetch_jobs(term, seen_ids)
            raw_jobs.extend(jobs)

        logger.info(f"[{self.portal_id}] Total raw jobs: {len(raw_jobs)}")
        return raw_jobs[:config.MAX_JOBS_PER_PORTAL]

    async def _fetch_jobs(self, term: str, seen_ids: set) -> List[RawJob]:
        payload = {
            "query":       term,
            "experienceMin": config.MIN_EXPERIENCE_YEARS,
            "experienceMax": 30,
            "start":       0,
            "rows":        20,
            "sort":        "2",   # 2 = relevance
        }

        extra_headers = {
            "Referer":      "https://www.foundit.in/",
            "Content-Type": "application/json",
            "Origin":       "https://www.foundit.in",
        }

        logger.info(f"[{self.portal_id}] Searching: '{term}'")
        try:
            from utils.rate_limiter import rate_limiter, build_headers
            import asyncio
            await rate_limiter.wait("www.foundit.in")
            headers = build_headers(extra_headers)
            resp = await self._async_client.post(
                self._SEARCH_URL, json=payload, headers=headers
            )
            resp.raise_for_status()
            data = resp.json()
        except Exception as exc:
            logger.warning(f"[{self.portal_id}] Request failed for '{term}': {exc}")
            return []

        job_list = data.get("data", {}).get("jobSearchResponse", {}).get("data", [])
        if not job_list:
            # Try alternate response shapes
            job_list = data.get("jobDetails", data.get("jobs", []))

        results: List[RawJob] = []
        for jd in job_list:
            jid = str(jd.get("id", jd.get("jobId", "")))
            if jid in seen_ids:
                continue
            seen_ids.add(jid)

            title   = jd.get("title", jd.get("jobTitle", "")).strip()
            company = jd.get("company", jd.get("companyName", "")).strip()
            loc     = jd.get("location", jd.get("jobLocation", "India")).strip()
            job_url = jd.get("jobDetailUrl", jd.get("applyUrl", ""))
            if job_url and not job_url.startswith("http"):
                job_url = self.base_url + job_url

            exp_text = (
                jd.get("expRange", "") or
                jd.get("experienceRange", "") or
                f"{jd.get('experienceMin','')} - {jd.get('experienceMax','')} yrs"
            )

            snippet = "\n".join([
                f"Title: {title}",
                f"Company: {company}",
                f"Location: {loc}",
                f"Experience: {exp_text}",
                f"Salary: {jd.get('salary', jd.get('salaryRange', 'Not disclosed'))}",
                f"Skills: {', '.join(jd.get('keySkills', [])[:10])}",
                f"Description: {jd.get('jobDescription', '')[:400]}",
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
                description  = jd.get("jobDescription", "")[:300],
                market       = self.market,
            ))

        logger.info(f"[{self.portal_id}] '{term}' → {len(results)} jobs")
        return results
