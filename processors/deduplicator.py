"""
processors/deduplicator.py — Remove duplicate job listings.

Duplicates arise because:
  • Multiple portals post the same opening (e.g., same job on LinkedIn + Naukri)
  • Paginated searches return overlapping results
  • Same company posts similar (but not identical) ads

Strategy
────────
1. Exact-URL dedup  — trivial, catches same-portal repeats
2. Title+Company fuzzy dedup — catches cross-portal duplicates
   Uses token-set ratio (Levenshtein variant) for similarity.
   Threshold: 85% similarity → duplicate.
3. Prefer the entry with more data (longer description, salary disclosed, etc.)
"""
from __future__ import annotations

import re
from typing import List, Tuple

from processors.gemini_processor import StructuredJob
from utils.logger import logger


# ─────────────────────────────────────────────────────────────────────────────
# SIMPLE TOKEN-SET RATIO (avoids adding thefuzz as hard dependency)
# ─────────────────────────────────────────────────────────────────────────────
def _normalise(text: str) -> str:
    """Lowercase, strip punctuation, collapse whitespace."""
    text = text.lower()
    text = re.sub(r"[^a-z0-9 ]", " ", text)
    return " ".join(text.split())


def _token_set_ratio(a: str, b: str) -> float:
    """
    Token set ratio: treats both strings as bags of words,
    computes Jaccard similarity of word sets.
    Fast O(n) approximation — good enough for dedup purposes.
    """
    set_a = set(_normalise(a).split())
    set_b = set(_normalise(b).split())
    if not set_a or not set_b:
        return 0.0
    intersection = len(set_a & set_b)
    union = len(set_a | set_b)
    return intersection / union if union else 0.0


def _completeness_score(job: StructuredJob) -> int:
    """Higher = more complete record. Used to pick the 'winner' duplicate."""
    score = 0
    if job.salary and job.salary.lower() not in ("not disclosed", "", "none"):
        score += 3
    if job.experience_min is not None:
        score += 2
    if len(job.description) > 100:
        score += 2
    if job.posted_date:
        score += 1
    if job.apply_url and job.apply_url.startswith("http"):
        score += 1
    return score


# ─────────────────────────────────────────────────────────────────────────────
# DEDUPLICATOR
# ─────────────────────────────────────────────────────────────────────────────
class Deduplicator:

    SIMILARITY_THRESHOLD = 0.75    # Jaccard threshold for "same job"

    def deduplicate(self, jobs: List[StructuredJob]) -> List[StructuredJob]:
        """
        Remove duplicate jobs from the combined list.
        Returns a deduplicated list sorted by relevance_score descending.
        """
        if not jobs:
            return []

        original_count = len(jobs)
        logger.info(f"Deduplicator: Starting with {original_count} jobs…")

        # ── Pass 1: exact URL dedup ────────────────────────────────────────────
        seen_urls: dict[str, int] = {}   # url → index in `unique`
        unique: List[StructuredJob] = []

        for job in jobs:
            url = job.apply_url.strip().rstrip("/")
            if url and url in seen_urls:
                # Keep whichever is more complete
                existing_idx = seen_urls[url]
                if _completeness_score(job) > _completeness_score(unique[existing_idx]):
                    unique[existing_idx] = job
            else:
                seen_urls[url] = len(unique)
                unique.append(job)

        logger.debug(f"Deduplicator: After URL dedup: {len(unique)} jobs")

        # ── Pass 2: fuzzy title+company dedup ─────────────────────────────────
        final: List[StructuredJob] = []
        used: List[bool] = [False] * len(unique)

        for i, job_i in enumerate(unique):
            if used[i]:
                continue
            cluster = [job_i]
            cluster_indices = [i]

            for j, job_j in enumerate(unique[i + 1:], start=i + 1):
                if used[j]:
                    continue
                sim = self._similarity(job_i, job_j)
                if sim >= self.SIMILARITY_THRESHOLD:
                    cluster.append(job_j)
                    cluster_indices.append(j)

            # Pick the most complete from the cluster
            best = max(cluster, key=_completeness_score)

            # Merge portals list for transparency
            all_portals = ", ".join(sorted({j.portal for j in cluster}))
            if len(cluster) > 1:
                best.portal = all_portals
                logger.debug(
                    f"Deduplicator: Merged {len(cluster)} duplicates → '{best.title}' @ {best.company}"
                )

            final.append(best)
            for idx in cluster_indices:
                used[idx] = True

        # ── Filter: only keep 15+ yrs experience (or unspecified) ─────────────
        filtered = [
            j for j in final
            if j.experience_min is None or j.experience_min >= config_min_exp()
        ]

        removed_by_filter = len(final) - len(filtered)
        if removed_by_filter:
            logger.info(
                f"Deduplicator: Filtered out {removed_by_filter} jobs "
                f"with <{config_min_exp()} years experience."
            )

        # Sort by relevance descending
        filtered.sort(key=lambda j: j.relevance_score, reverse=True)

        logger.info(
            f"Deduplicator: {original_count} → {len(filtered)} jobs "
            f"after dedup + experience filter."
        )
        return filtered

    def _similarity(self, a: StructuredJob, b: StructuredJob) -> float:
        """Combined title + company similarity."""
        title_sim   = _token_set_ratio(a.title, b.title)
        company_sim = _token_set_ratio(a.company, b.company)
        # Weighted: title matters more
        return 0.7 * title_sim + 0.3 * company_sim


def config_min_exp() -> int:
    """Lazy import to avoid circular import."""
    import config
    return config.MIN_EXPERIENCE_YEARS
