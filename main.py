"""
main.py — Job Scraper Orchestrator

Entry point for the senior IT leadership job scraper.
Coordinates all scrapers, Gemini AI processing, deduplication, and export.

Usage:
    python main.py                          # Full run (all portals)
    python main.py --market india           # India only
    python main.py --market uae             # UAE only
    python main.py --portals naukri,bayt    # Specific portals
    python main.py --no-gemini              # Skip AI parsing (raw only)
    python main.py --dry-run                # Show config, don't scrape
"""
from __future__ import annotations

import argparse
import asyncio
import sys
import time
from pathlib import Path
from typing import List, Type

from rich.console import Console
from rich.panel import Panel
from rich.progress import (
    BarColumn, MofNCompleteColumn, Progress,
    SpinnerColumn, TextColumn, TimeElapsedColumn,
)
from rich.table import Table
from rich import box

import config
from scrapers import ALL_SCRAPERS, INDIA_SCRAPERS, UAE_SCRAPERS
from scrapers.base_scraper import BaseScraper, RawJob
from processors.gemini_processor import GeminiProcessor, StructuredJob
from processors.deduplicator import Deduplicator
from exporters.report_exporter import ReportExporter
from utils.logger import logger

console = Console()


# ─────────────────────────────────────────────────────────────────────────────
# CLI
# ─────────────────────────────────────────────────────────────────────────────
def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Senior IT Leadership Job Scraper — India & UAE",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    parser.add_argument(
        "--market", choices=["india", "uae", "all"], default="all",
        help="Which market to scrape (default: all)",
    )
    parser.add_argument(
        "--portals", type=str, default="",
        help="Comma-separated portal IDs to run (e.g. naukri,bayt). Default: all enabled.",
    )
    parser.add_argument(
        "--no-gemini", action="store_true",
        help="Skip Gemini AI parsing; export raw job data only.",
    )
    parser.add_argument(
        "--dry-run", action="store_true",
        help="Print configuration and exit without scraping.",
    )
    parser.add_argument(
        "--concurrency", type=int, default=config.MAX_CONCURRENT_SCRAPERS,
        help=f"Max parallel scrapers (default: {config.MAX_CONCURRENT_SCRAPERS})",
    )
    return parser.parse_args()


# ─────────────────────────────────────────────────────────────────────────────
# DISPLAY HELPERS
# ─────────────────────────────────────────────────────────────────────────────
def print_banner() -> None:
    console.print(Panel.fit(
        "[bold cyan]Senior IT Leadership Job Scraper[/bold cyan]\n"
        "[dim]India & UAE | Banking / NBFC / FinTech | 15+ Years Experience[/dim]\n"
        "[dim]Powered by Gemini AI[/dim]",
        border_style="cyan",
    ))


def print_config() -> None:
    table = Table(title="Configuration", box=box.ROUNDED, border_style="blue")
    table.add_column("Setting", style="bold")
    table.add_column("Value")
    table.add_row("Min Experience",    f"{config.MIN_EXPERIENCE_YEARS}+ years")
    table.add_row("Target Roles",      "\n".join(config.TARGET_ROLES[:5]) + f"\n… +{len(config.TARGET_ROLES)-5} more")
    table.add_row("Target Sectors",    ", ".join(config.TARGET_SECTORS[:5]) + f"… +{len(config.TARGET_SECTORS)-5} more")
    table.add_row("Max Jobs/Portal",   str(config.MAX_JOBS_PER_PORTAL))
    table.add_row("Request Delay",     f"{config.MIN_DELAY_SECONDS}–{config.MAX_DELAY_SECONDS}s")
    table.add_row("Gemini Model",      config.GEMINI_MODEL)
    table.add_row("Output Dir",        str(config.OUTPUT_DIR))
    enabled = [pid for pid, en in config.PORTALS_ENABLED.items() if en]
    table.add_row("Enabled Portals",  ", ".join(enabled))
    console.print(table)


def print_results(jobs: List[StructuredJob]) -> None:
    if not jobs:
        console.print("[red]No jobs found.[/red]")
        return

    table = Table(
        title=f"[bold]Top Jobs ({len(jobs)} total)[/bold]",
        box=box.ROUNDED,
        border_style="green",
        show_lines=True,
    )
    table.add_column("#",          style="dim",   width=4)
    table.add_column("Title",      style="bold",  width=35)
    table.add_column("Company",    width=22)
    table.add_column("Location",   width=18)
    table.add_column("Market",     width=8)
    table.add_column("Sector",     width=18)
    table.add_column("Exp",        width=8)
    table.add_column("Score",      style="green", width=7)
    table.add_column("Portal",     width=12)

    for i, job in enumerate(jobs[:25], 1):
        exp = (
            f"{job.experience_min}+" if job.experience_min
            else job.raw_experience[:8] if job.raw_experience
            else "N/A"
        )
        score_color = (
            "green" if job.relevance_score >= 7
            else "yellow" if job.relevance_score >= 5
            else "red"
        )
        table.add_row(
            str(i), job.title[:35], job.company[:22],
            job.location[:18], job.market, job.sector[:18],
            exp, f"[{score_color}]{job.relevance_score}[/{score_color}]",
            job.portal[:12],
        )

    console.print(table)
    if len(jobs) > 25:
        console.print(f"[dim]… and {len(jobs) - 25} more. See exported files.[/dim]")


# ─────────────────────────────────────────────────────────────────────────────
# CORE LOGIC
# ─────────────────────────────────────────────────────────────────────────────
def select_scrapers(args: argparse.Namespace) -> List[Type[BaseScraper]]:
    """Filter scraper classes based on CLI args and config."""
    if args.market == "india":
        pool = INDIA_SCRAPERS
    elif args.market == "uae":
        pool = UAE_SCRAPERS
    else:
        pool = ALL_SCRAPERS

    if args.portals:
        wanted = {p.strip().lower() for p in args.portals.split(",")}
        pool   = [s for s in pool if s.portal_id in wanted]
        if not pool:
            console.print(f"[red]No matching portals found for: {args.portals}[/red]")
            sys.exit(1)

    # Apply enable/disable from config
    pool = [s for s in pool if config.PORTALS_ENABLED.get(s.portal_id, True)]
    return pool


async def run_scraper(
    scraper_cls: Type[BaseScraper],
    semaphore: asyncio.Semaphore,
    progress: Progress,
    task_id,
) -> List[RawJob]:
    """Run a single scraper within a semaphore guard."""
    async with semaphore:
        scraper = scraper_cls()
        portal  = scraper.portal_name
        logger.info(f"Starting scraper: {portal}")
        progress.update(task_id, description=f"[cyan]Scraping {portal}…[/cyan]")

        try:
            async with scraper:
                jobs = await scraper.scrape()
            logger.info(f"Scraper {portal} finished → {len(jobs)} raw jobs")
            progress.advance(task_id)
            return jobs
        except Exception as exc:
            logger.error(f"Scraper {portal} crashed: {exc}", exc_info=True)
            progress.advance(task_id)
            return []


async def orchestrate(args: argparse.Namespace) -> None:
    start_time = time.time()
    print_banner()
    print_config()

    if args.dry_run:
        console.print("\n[yellow]Dry run mode — exiting without scraping.[/yellow]")
        return

    scraper_classes = select_scrapers(args)
    console.print(
        f"\n[bold]Running {len(scraper_classes)} portal scrapers[/bold] "
        f"(concurrency: {args.concurrency})\n"
    )

    # ── Phase 1: Parallel scraping ─────────────────────────────────────────────
    all_raw: List[RawJob] = []
    semaphore = asyncio.Semaphore(args.concurrency)

    with Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        BarColumn(),
        MofNCompleteColumn(),
        TimeElapsedColumn(),
        console=console,
    ) as progress:
        task_id = progress.add_task(
            "[cyan]Scraping portals…[/cyan]", total=len(scraper_classes)
        )
        scrape_tasks = [
            run_scraper(cls, semaphore, progress, task_id)
            for cls in scraper_classes
        ]
        results = await asyncio.gather(*scrape_tasks)

    for job_list in results:
        all_raw.extend(job_list)

    console.print(
        f"\n[green]✓ Scraped {len(all_raw)} raw jobs "
        f"from {len(scraper_classes)} portals[/green]"
    )

    if not all_raw:
        console.print("[red]No raw jobs collected. Check your network / portal configs.[/red]")
        return

    # ── Phase 2: Gemini AI extraction ─────────────────────────────────────────
    structured_jobs: List[StructuredJob] = []

    if args.no_gemini:
        console.print("[yellow]⚠ --no-gemini flag: skipping AI extraction.[/yellow]")
        # Minimal conversion
        from processors.deduplicator import config_min_exp
        for rj in all_raw:
            structured_jobs.append(StructuredJob(
                title=rj.title, company=rj.company, location=rj.location,
                market=rj.market, portal=rj.portal, apply_url=rj.url,
                sector="Financial Services", description=rj.description,
                raw_experience=rj.experience, salary=rj.salary,
                posted_date=rj.posted_date,
            ))
    else:
        if not config.GEMINI_API_KEY:
            console.print(
                "[red]GEMINI_API_KEY not configured![/red]\n"
                "[dim]Add it to .env or use --no-gemini to skip AI parsing.[/dim]"
            )
            sys.exit(1)

        console.print("\n[bold]Phase 2:[/bold] Gemini AI structured extraction…")
        processor = GeminiProcessor()
        with console.status("[bold green]Calling Gemini API…[/bold green]"):
            structured_jobs = await processor.parse_raw_jobs(all_raw)
        console.print(f"[green]✓ Gemini extracted {len(structured_jobs)} structured jobs[/green]")

    # ── Phase 3: Deduplication ────────────────────────────────────────────────
    console.print("\n[bold]Phase 3:[/bold] Deduplication + experience filter…")
    deduplicator = Deduplicator()
    final_jobs   = deduplicator.deduplicate(structured_jobs)
    console.print(f"[green]✓ {len(final_jobs)} unique jobs after dedup[/green]")

    # ── Phase 4: AI Market Summary ────────────────────────────────────────────
    summary_md = ""
    if not args.no_gemini and final_jobs:
        console.print("\n[bold]Phase 4:[/bold] Generating AI executive briefing…")
        processor  = GeminiProcessor()
        with console.status("[bold green]Generating market summary…[/bold green]"):
            summary_md = await processor.generate_summary(final_jobs)
        console.print("[green]✓ Executive market briefing ready[/green]")

    # ── Phase 5: Export ───────────────────────────────────────────────────────
    console.print("\n[bold]Phase 5:[/bold] Exporting reports…")
    exporter = ReportExporter()
    paths    = exporter.export_all(final_jobs, summary_md)

    # ── Final summary ─────────────────────────────────────────────────────────
    elapsed = time.time() - start_time
    print_results(final_jobs)

    console.print("\n")
    console.print(Panel(
        "\n".join([
            f"[bold green]✅ Job scrape complete in {elapsed:.1f}s[/bold green]",
            f"",
            f"  Total unique jobs : [bold]{len(final_jobs)}[/bold]",
            f"  India             : [bold]{sum(1 for j in final_jobs if j.market == 'India')}[/bold]",
            f"  UAE               : [bold]{sum(1 for j in final_jobs if j.market == 'UAE')}[/bold]",
            f"",
            f"  Exported files:",
            *(f"    📄 {p}" for p in paths.values()),
        ]),
        title="[bold]Run Summary[/bold]",
        border_style="green",
    ))


# ─────────────────────────────────────────────────────────────────────────────
# ENTRY POINT
# ─────────────────────────────────────────────────────────────────────────────
if __name__ == "__main__":
    args = parse_args()
    try:
        asyncio.run(orchestrate(args))
    except KeyboardInterrupt:
        console.print("\n[yellow]Interrupted by user.[/yellow]")
        sys.exit(0)
    except Exception as exc:
        logger.critical(f"Fatal error: {exc}", exc_info=True)
        console.print(f"\n[red]Fatal error: {exc}[/red]")
        sys.exit(1)
