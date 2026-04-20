"""
processors/gemini_processor.py — Gemini AI-powered job data extraction.

Two responsibilities:
  1. parse_raw_jobs()  — Takes RawJob blobs, sends to Gemini, returns
                         list of structured StructuredJob dicts.
  2. generate_summary() — Takes structured jobs, asks Gemini to write
                          an executive market briefing in Markdown.

Gemini Flash is used for extraction (fast + cheap).
Gemini Pro can be configured for the summary (higher quality narrative).
"""
from __future__ import annotations

import asyncio
import json
import re
from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Optional

import google.generativeai as genai

import config
from scrapers.base_scraper import RawJob
from utils.logger import logger


# ─────────────────────────────────────────────────────────────────────────────
# STRUCTURED OUTPUT MODEL
# ─────────────────────────────────────────────────────────────────────────────
@dataclass
class StructuredJob:
    title:            str
    company:          str
    location:         str
    market:           str              # "India" | "UAE"
    portal:           str
    apply_url:        str
    sector:           str
    description:      str
    experience_min:   Optional[int]   = None
    experience_max:   Optional[int]   = None
    raw_experience:   str             = ""
    salary:           str             = ""
    posted_date:      str             = ""
    is_expat_friendly: bool           = True
    relevance_score:  float           = 0.0   # 0–10, computed post-extraction
    skills_keywords:  List[str]       = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


# ─────────────────────────────────────────────────────────────────────────────
# GEMINI PROCESSOR
# ─────────────────────────────────────────────────────────────────────────────
class GeminiProcessor:

    def __init__(self) -> None:
        if not config.GEMINI_API_KEY:
            raise ValueError(
                "GEMINI_API_KEY is not set. "
                "Add it to your .env file: GEMINI_API_KEY=your_key_here"
            )
        genai.configure(api_key=config.GEMINI_API_KEY)

        # Use Flash for fast batch extraction; can switch to Pro for summary
        self._model = genai.GenerativeModel(config.GEMINI_MODEL)

        # Gemini safety settings — permissive for job content
        self._safety = [
            {"category": "HARM_CATEGORY_HARASSMENT",       "threshold": "BLOCK_NONE"},
            {"category": "HARM_CATEGORY_HATE_SPEECH",      "threshold": "BLOCK_NONE"},
            {"category": "HARM_CATEGORY_SEXUALLY_EXPLICIT","threshold": "BLOCK_NONE"},
            {"category": "HARM_CATEGORY_DANGEROUS_CONTENT","threshold": "BLOCK_NONE"},
        ]

        # Batch size: how many RawJobs to pack into a single Gemini call
        self._batch_size = 10

    # ── Public API ────────────────────────────────────────────────────────────
    async def parse_raw_jobs(self, raw_jobs: List[RawJob]) -> List[StructuredJob]:
        """
        Send RawJob blobs to Gemini in batches.
        Returns de-duplicated list of StructuredJob objects.
        """
        if not raw_jobs:
            logger.warning("GeminiProcessor: No raw jobs to process.")
            return []

        logger.info(f"GeminiProcessor: Processing {len(raw_jobs)} raw jobs "
                    f"in batches of {self._batch_size}…")

        batches = [
            raw_jobs[i:i + self._batch_size]
            for i in range(0, len(raw_jobs), self._batch_size)
        ]

        all_structured: List[StructuredJob] = []
        for idx, batch in enumerate(batches, 1):
            logger.info(f"GeminiProcessor: Batch {idx}/{len(batches)} "
                        f"({len(batch)} jobs)…")
            structured = await self._process_batch(batch)
            all_structured.extend(structured)
            # Respect Gemini rate limits (free tier: 15 RPM)
            if idx < len(batches):
                await asyncio.sleep(4)

        # Score relevance
        all_structured = [self._score_relevance(j) for j in all_structured]

        logger.info(f"GeminiProcessor: Extracted {len(all_structured)} structured jobs.")
        return all_structured

    async def generate_summary(self, jobs: List[StructuredJob]) -> str:
        """
        Ask Gemini to write an executive market briefing in Markdown.
        Returns the full Markdown string.
        """
        if not jobs:
            return "# No jobs found matching your criteria.\n"

        logger.info("GeminiProcessor: Generating executive market summary…")

        # Trim payload to avoid token limits — top 30 jobs by relevance
        top_jobs = sorted(jobs, key=lambda j: j.relevance_score, reverse=True)[:30]
        job_data_json = json.dumps([j.to_dict() for j in top_jobs], indent=2)

        prompt = config.GEMINI_SUMMARY_PROMPT.format(job_data_json=job_data_json)

        try:
            response = await asyncio.to_thread(
                self._model.generate_content,
                prompt,
                safety_settings=self._safety,
                generation_config=genai.types.GenerationConfig(
                    temperature=0.4,
                    max_output_tokens=2048,
                ),
            )
            summary = response.text.strip()
            logger.info("GeminiProcessor: Summary generated successfully.")
            return summary
        except Exception as exc:
            logger.error(f"GeminiProcessor: Summary generation failed: {exc}")
            return f"# Summary Generation Failed\n\nError: {exc}\n"

    # ── Private helpers ───────────────────────────────────────────────────────
    async def _process_batch(self, batch: List[RawJob]) -> List[StructuredJob]:
        """Call Gemini once for a batch of raw jobs, parse JSON response."""
        combined_content = self._build_batch_content(batch)
        prompt = config.GEMINI_EXTRACTION_PROMPT.format(
            roles=", ".join(config.TARGET_ROLES),
            sectors=", ".join(config.TARGET_SECTORS),
            min_exp=config.MIN_EXPERIENCE_YEARS,
            uae_exclusions=", ".join(config.UAE_EXCLUSION_KEYWORDS),
            raw_content=combined_content,
        )

        try:
            response = await asyncio.to_thread(
                self._model.generate_content,
                prompt,
                safety_settings=self._safety,
                generation_config=genai.types.GenerationConfig(
                    temperature=0.1,          # low temp for structured extraction
                    max_output_tokens=4096,
                ),
            )
            raw_text = response.text.strip()
        except Exception as exc:
            logger.error(f"GeminiProcessor: Gemini API call failed: {exc}")
            return self._fallback_parse(batch)

        return self._parse_gemini_response(raw_text, batch)

    def _build_batch_content(self, batch: List[RawJob]) -> str:
        """Concatenate RawJob snippets with separators for a single prompt."""
        parts = []
        for i, job in enumerate(batch, 1):
            parts.append(
                f"--- JOB #{i} | Portal: {job.portal} | Market: {job.market} ---\n"
                f"URL: {job.url}\n"
                f"{job.html_snippet}\n"
            )
        return "\n\n".join(parts)

    def _parse_gemini_response(
        self, raw_text: str, batch: List[RawJob]
    ) -> List[StructuredJob]:
        """Parse Gemini's JSON array response into StructuredJob objects."""
        # Strip markdown fences if present
        cleaned = re.sub(r"```(?:json)?", "", raw_text).strip().rstrip("```").strip()

        # Find JSON array
        match = re.search(r"\[.*\]", cleaned, re.DOTALL)
        if not match:
            logger.warning("GeminiProcessor: No JSON array found in response. Using fallback.")
            logger.debug(f"Raw Gemini response:\n{raw_text[:500]}")
            return self._fallback_parse(batch)

        try:
            job_dicts = json.loads(match.group())
        except json.JSONDecodeError as exc:
            logger.warning(f"GeminiProcessor: JSON parse error: {exc}. Using fallback.")
            return self._fallback_parse(batch)

        results: List[StructuredJob] = []
        for jd in job_dicts:
            if not isinstance(jd, dict):
                continue
            try:
                sj = StructuredJob(
                    title           = str(jd.get("title", "")).strip(),
                    company         = str(jd.get("company", "")).strip(),
                    location        = str(jd.get("location", "")).strip(),
                    market          = str(jd.get("market", self._infer_market(jd))),
                    portal          = str(jd.get("portal", "")).strip(),
                    apply_url       = str(jd.get("apply_url", "")).strip(),
                    sector          = str(jd.get("sector", "")).strip(),
                    description     = str(jd.get("description", "")).strip()[:500],
                    experience_min  = self._safe_int(jd.get("experience_min")),
                    experience_max  = self._safe_int(jd.get("experience_max")),
                    raw_experience  = str(jd.get("raw_experience", "")).strip(),
                    salary          = str(jd.get("salary", "")).strip(),
                    posted_date     = str(jd.get("posted_date", "")).strip(),
                    is_expat_friendly = bool(jd.get("is_expat_friendly", True)),
                )
                if sj.title:  # Only include if title was extracted
                    results.append(sj)
            except Exception as exc:
                logger.debug(f"GeminiProcessor: StructuredJob construction error: {exc}")

        logger.debug(f"GeminiProcessor: Parsed {len(results)} structured jobs from batch.")
        return results

    def _fallback_parse(self, batch: List[RawJob]) -> List[StructuredJob]:
        """
        When Gemini fails, convert RawJob directly to StructuredJob
        with minimal parsing. These will have lower relevance scores.
        """
        results = []
        for job in batch:
            exp_min = self._parse_exp_min(job.experience)
            results.append(StructuredJob(
                title         = job.title,
                company       = job.company,
                location      = job.location,
                market        = job.market,
                portal        = job.portal,
                apply_url     = job.url,
                sector        = self._infer_sector(job.title + " " + job.description),
                description   = job.description,
                experience_min= exp_min,
                raw_experience= job.experience,
                salary        = job.salary,
                posted_date   = job.posted_date,
                is_expat_friendly = not any(
                    kw.lower() in job.html_snippet.lower()
                    for kw in config.UAE_EXCLUSION_KEYWORDS
                ),
            ))
        return results

    def _score_relevance(self, job: StructuredJob) -> StructuredJob:
        """
        Compute a 0–10 relevance score based on title, sector, experience.
        Higher = better match for a 17-yr IT leader in Banking/Fintech.
        """
        score = 0.0
        text  = (job.title + " " + job.sector + " " + job.description).lower()

        # Title match
        for role in config.TARGET_ROLES:
            if role.lower() in text:
                score += 3.0
                break

        # Sector match
        for sector in config.TARGET_SECTORS:
            if sector.lower() in text:
                score += 2.0
                break

        # Experience suitability
        exp_min = job.experience_min
        if exp_min is not None:
            if 15 <= exp_min <= 20:
                score += 3.0
            elif 12 <= exp_min < 15:
                score += 1.5
            elif exp_min > 20:
                score += 1.0
        else:
            score += 1.0   # Unspecified — give benefit of doubt

        # Expat-friendly bonus (UAE)
        if job.market == "UAE" and job.is_expat_friendly:
            score += 1.0

        # Salary disclosed bonus
        if job.salary and job.salary.lower() not in ("not disclosed", ""):
            score += 0.5

        job.relevance_score = min(round(score, 1), 10.0)
        return job

    # ── Utility methods ───────────────────────────────────────────────────────
    @staticmethod
    def _safe_int(value) -> Optional[int]:
        try:
            return int(value) if value is not None else None
        except (ValueError, TypeError):
            return None

    @staticmethod
    def _parse_exp_min(exp_text: str) -> Optional[int]:
        """Extract minimum years from strings like '15-20 yrs', '15+ years'."""
        if not exp_text:
            return None
        m = re.search(r"(\d+)", exp_text)
        return int(m.group(1)) if m else None

    @staticmethod
    def _infer_market(jd: dict) -> str:
        loc = (jd.get("location", "") + " " + jd.get("portal", "")).lower()
        if any(kw in loc for kw in ["uae", "dubai", "abu dhabi", "gulf", "bayt", "naukrigulf"]):
            return "UAE"
        return "India"

    @staticmethod
    def _infer_sector(text: str) -> str:
        text_lower = text.lower()
        for sector in config.TARGET_SECTORS:
            if sector.lower() in text_lower:
                return sector
        return "Financial Services"
