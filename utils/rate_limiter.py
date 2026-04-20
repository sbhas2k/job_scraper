"""
utils/rate_limiter.py — Async rate limiter with random jitter + UA rotation.
"""
from __future__ import annotations

import asyncio
import random
from typing import Dict

import config
from utils.logger import logger


class RateLimiter:
    """
    Per-domain async rate limiter.
    Ensures MIN_DELAY_SECONDS ≤ inter-request gap ≤ MAX_DELAY_SECONDS
    with added random jitter to mimic human browsing patterns.
    """

    def __init__(
        self,
        min_delay: float = config.MIN_DELAY_SECONDS,
        max_delay: float = config.MAX_DELAY_SECONDS,
    ) -> None:
        self._min = min_delay
        self._max = max_delay
        self._locks: Dict[str, asyncio.Lock] = {}
        self._last_request: Dict[str, float] = {}

    def _lock_for(self, domain: str) -> asyncio.Lock:
        if domain not in self._locks:
            self._locks[domain] = asyncio.Lock()
        return self._locks[domain]

    async def wait(self, domain: str = "default") -> None:
        """Acquire domain slot and sleep the required delay."""
        async with self._lock_for(domain):
            now = asyncio.get_event_loop().time()
            last = self._last_request.get(domain, 0.0)
            elapsed = now - last
            delay = random.uniform(self._min, self._max)
            if elapsed < delay:
                sleep_time = delay - elapsed
                logger.debug(f"RateLimiter: sleeping {sleep_time:.2f}s for domain={domain}")
                await asyncio.sleep(sleep_time)
            self._last_request[domain] = asyncio.get_event_loop().time()


def random_user_agent() -> str:
    """Return a random User-Agent string from the configured pool."""
    return random.choice(config.USER_AGENTS)


def build_headers(extra: Dict[str, str] | None = None) -> Dict[str, str]:
    """
    Build a realistic HTTP headers dict with a random UA.
    Optionally merge extra headers (e.g. Referer, Cookie).
    """
    headers = {**config.BASE_HEADERS, "User-Agent": random_user_agent()}
    if extra:
        headers.update(extra)
    return headers


# Module-level singleton — share across all scrapers
rate_limiter = RateLimiter()

__all__ = ["RateLimiter", "rate_limiter", "random_user_agent", "build_headers"]
