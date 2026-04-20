"""
scrapers/base_scraper.py — Abstract base class that every portal scraper extends.

Contract
────────
Each subclass MUST implement:
  • portal_name : str             — human-readable name ("Naukri", "Bayt", …)
  • portal_id   : str             — slug used in config ("naukri", "bayt", …)
  • base_url    : str             — root URL of the portal
  • scrape()    : async → list[RawJob]

The base class provides:
  • _get()  — rate-limited HTTP GET (requests-based, sync wrapped in executor)
  • _aget() — async HTTP GET via httpx
  • _page_soup() — GET → BeautifulSoup
  • _browser_page() — Playwright page for JS-heavy portals
  • Retry logic via tenacity
"""
from __future__ import annotations

import asyncio
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import List, Optional
from urllib.parse import urlparse

import httpx
import requests
from bs4 import BeautifulSoup
from tenacity import (
    retry,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential,
)

import config
from utils.logger import logger
from utils.rate_limiter import rate_limiter, build_headers


# ─────────────────────────────────────────────────────────────────────────────
# DATA MODEL
# ─────────────────────────────────────────────────────────────────────────────
@dataclass
class RawJob:
    """Minimally structured job data returned by scrapers before AI parsing."""
    portal:      str
    title:       str
    company:     str
    location:    str
    url:         str
    html_snippet: str         # Raw HTML or text blob handed to Gemini
    posted_date:  str  = ""
    salary:       str  = ""
    experience:   str  = ""   # Raw text e.g. "15-20 yrs"
    description:  str  = ""
    market:       str  = ""   # "India" | "UAE"


# ─────────────────────────────────────────────────────────────────────────────
# BASE CLASS
# ─────────────────────────────────────────────────────────────────────────────
class BaseScraper(ABC):

    portal_name: str = "Base"
    portal_id:   str = "base"
    base_url:    str = ""
    market:      str = ""   # "India" or "UAE"

    def __init__(self) -> None:
        self._session: Optional[requests.Session] = None
        self._async_client: Optional[httpx.AsyncClient] = None

    # ── Lifecycle ─────────────────────────────────────────────────────────────
    async def __aenter__(self):
        self._async_client = httpx.AsyncClient(
            timeout=config.REQUEST_TIMEOUT_SECONDS,
            follow_redirects=True,
            proxies=config.PROXIES or None,
        )
        return self

    async def __aexit__(self, *_):
        if self._async_client:
            await self._async_client.aclose()

    # ── Helpers ───────────────────────────────────────────────────────────────
    def _domain(self, url: str = "") -> str:
        u = url or self.base_url
        return urlparse(u).netloc or self.portal_id

    async def _aget(self, url: str, params=None, extra_headers=None) -> httpx.Response:
        """Async GET with rate-limiting and retry."""
        domain = self._domain(url)
        await rate_limiter.wait(domain)
        headers = build_headers(extra_headers)
        for attempt in range(1, config.MAX_RETRIES + 1):
            try:
                resp = await self._async_client.get(url, params=params, headers=headers)
                resp.raise_for_status()
                logger.debug(f"[{self.portal_id}] GET {url} → {resp.status_code}")
                return resp
            except (httpx.HTTPStatusError, httpx.RequestError) as exc:
                wait = 2 ** attempt
                logger.warning(
                    f"[{self.portal_id}] Attempt {attempt}/{config.MAX_RETRIES} "
                    f"failed for {url}: {exc}. Retrying in {wait}s…"
                )
                await asyncio.sleep(wait)
        raise RuntimeError(f"[{self.portal_id}] All retries exhausted for {url}")

    async def _page_soup(self, url: str, params=None, parser="lxml") -> BeautifulSoup:
        resp = await self._aget(url, params=params)
        return BeautifulSoup(resp.text, parser)

    async def _browser_page(self, url: str) -> str:
        """
        Fetch a JS-rendered page via Playwright.
        Returns the full page HTML after JS execution.
        Requires: `playwright install chromium`
        """
        try:
            from playwright.async_api import async_playwright
        except ImportError:
            raise ImportError(
                "Playwright not installed. Run: pip install playwright && playwright install chromium"
            )

        domain = self._domain(url)
        await rate_limiter.wait(domain)
        async with async_playwright() as pw:
            browser = await pw.chromium.launch(headless=True)
            ctx = await browser.new_context(
                user_agent=build_headers()["User-Agent"],
                locale="en-US",
            )
            page = await ctx.new_page()
            await page.goto(url, wait_until="domcontentloaded", timeout=config.REQUEST_TIMEOUT_SECONDS * 1000)
            await page.wait_for_timeout(3000)   # let JS settle
            html = await page.content()
            await browser.close()
            logger.debug(f"[{self.portal_id}] Browser-fetched {url} ({len(html)} chars)")
            return html

    # ── Abstract interface ────────────────────────────────────────────────────
    @abstractmethod
    async def scrape(self) -> List[RawJob]:
        """
        Fetch and parse job listings from the portal.
        Returns a list of RawJob objects.
        Must be called inside an `async with scraper:` block.
        """
        ...

    # ── Utilities shared across scrapers ──────────────────────────────────────
    def _is_enabled(self) -> bool:
        return config.PORTALS_ENABLED.get(self.portal_id, True)

    def _make_search_queries(self) -> List[tuple[str, str]]:
        """
        Cartesian product of role keywords × sector keywords
        used to build search URLs.
        Returns list of (role_kw, sector_kw) tuples.
        """
        combos = []
        for role in config.ROLE_KEYWORDS:
            for sector in config.SECTOR_KEYWORDS:
                combos.append((role, sector))
        return combos

    def __repr__(self) -> str:
        return f"<{self.__class__.__name__} portal={self.portal_id} market={self.market}>"
