"""Collects papers from arXiv into SQLite, category by category."""

from typing import Callable, Dict, List, Optional

from app import database
from app.arxiv_client import ArxivError, fetch_page
from app.config import PAGE_SIZE, SUPPORTED_CATEGORIES


def collect_category(
    category: str,
    target_count: int = 200,
    primary_only: bool = True,
    max_scan: Optional[int] = None,
    log: Callable[[str], None] = print,
) -> Dict:
    """Collect papers until the DB holds `target_count` papers for this category.

    primary_only=True keeps only papers whose PRIMARY category equals `category`,
    which gives clean class labels for classification later.
    """
    if category not in SUPPORTED_CATEGORIES:
        raise ValueError(f"Unsupported category: {category}")

    database.init_db()
    if max_scan is None:
        max_scan = target_count * 8          # safety cap on how many entries we scan

    start = 0
    scanned = 0
    added = 0
    skipped_non_primary = 0
    skipped_duplicate = 0
    error = None

    log(f"[{category}] already stored: {database.count_collected(category)}, target: {target_count}")

    while database.count_collected(category) < target_count and scanned < max_scan:
        try:
            papers, raw_count = fetch_page(category, start, PAGE_SIZE)
        except ArxivError as exc:
            error = str(exc)
            log(f"[{category}] ERROR: {error}")
            break

        if raw_count == 0:
            log(f"[{category}] no more results from arXiv.")
            break

        scanned += raw_count
        start += raw_count

        needed = target_count - database.count_collected(category)
        keep = []
        for paper in papers:
            if primary_only and paper["primary_category"] != category:
                skipped_non_primary += 1
                continue
            keep.append(paper)
        keep = keep[:needed]

        inserted = database.insert_papers(keep, category)
        added += inserted
        skipped_duplicate += len(keep) - inserted

        log(
            f"[{category}] scanned {scanned} | new {added} | "
            f"stored now {database.count_collected(category)}/{target_count}"
        )

        if raw_count < PAGE_SIZE:            # last page reached
            break

    return {
        "category": category,
        "target": target_count,
        "stored_total": database.count_collected(category),
        "added_this_run": added,
        "skipped_duplicates": skipped_duplicate,
        "skipped_non_primary": skipped_non_primary,
        "scanned": scanned,
        "error": error,
    }


def collect_all(
    categories: List[str],
    target_count: int = 200,
    primary_only: bool = True,
    log: Callable[[str], None] = print,
) -> List[Dict]:
    results = []
    for category in categories:
        results.append(collect_category(category, target_count, primary_only, log=log))
    return results