"""
scrapers/__init__.py — Auto-registry of all portal scrapers.

Import ALL_SCRAPERS to get a flat list of every scraper class.
The orchestrator in main.py uses this to instantiate and run them.
"""
from scrapers.base_scraper import BaseScraper, RawJob

from scrapers.naukri_scraper    import NaukriScraper
from scrapers.iimjobs_scraper   import IIMJobsScraper
from scrapers.foundit_scraper   import FounditScraper
from scrapers.hirist_scraper    import HiristScraper
from scrapers.linkedin_scraper  import LinkedInScraper, LinkedInUAEScraper
from scrapers.indeed_scraper    import IndeedIndiaScraper, IndeedUAEScraper
from scrapers.bayt_scraper      import BaytScraper
from scrapers.gulftalent_scraper import GulfTalentScraper
from scrapers.naukrigulf_scraper import NaukriGulfScraper
from scrapers.dubizzle_scraper  import DubizzleScraper

# ── India portals ──────────────────────────────────────────────────────────────
INDIA_SCRAPERS = [
    NaukriScraper,
    IIMJobsScraper,
    FounditScraper,
    HiristScraper,
    LinkedInScraper,
    IndeedIndiaScraper,
]

# ── UAE portals ────────────────────────────────────────────────────────────────
UAE_SCRAPERS = [
    NaukriGulfScraper,
    BaytScraper,
    GulfTalentScraper,
    LinkedInUAEScraper,
    IndeedUAEScraper,
    DubizzleScraper,
]

ALL_SCRAPERS = INDIA_SCRAPERS + UAE_SCRAPERS

__all__ = [
    "BaseScraper", "RawJob",
    "ALL_SCRAPERS", "INDIA_SCRAPERS", "UAE_SCRAPERS",
    "NaukriScraper", "IIMJobsScraper", "FounditScraper", "HiristScraper",
    "LinkedInScraper", "LinkedInUAEScraper",
    "IndeedIndiaScraper", "IndeedUAEScraper",
    "BaytScraper", "GulfTalentScraper", "NaukriGulfScraper", "DubizzleScraper",
]
