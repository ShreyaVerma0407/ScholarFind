"""Command-line collector.

Examples (run from the backend folder):
    python collect_papers.py --category cs.IR --count 20
    python collect_papers.py --all --count 200
    python collect_papers.py --stats
"""

import argparse

from app import database
from app.collector import collect_all, collect_category
from app.config import SUPPORTED_CATEGORIES


def show_stats() -> None:
    database.init_db()
    print("=" * 50)
    print(f"Total papers in database: {database.count_papers()}")
    print("By primary category:")
    for category, count in database.count_by_primary_category().items():
        print(f"  {category:<12} {count}")
    print("-" * 50)
    print("Latest 3 stored papers:")
    for paper in database.get_sample_papers(3):
        print(f"  [{paper['arxiv_id']}] {paper['title'][:80]}")
        print(f"      authors : {paper['authors'][:80]}")
        print(f"      category: {paper['primary_category']}  published: {paper['published']}")
    print("=" * 50)


def print_summary(results) -> None:
    print("\nSummary of this run")
    print("-" * 50)
    for r in results:
        print(
            f"{r['category']:<8} stored={r['stored_total']:<5} new={r['added_this_run']:<5} "
            f"dup={r['skipped_duplicates']:<4} non-primary-skipped={r['skipped_non_primary']:<5} "
            f"scanned={r['scanned']}" + (f"  ERROR: {r['error']}" if r["error"] else "")
        )


def main() -> None:
    parser = argparse.ArgumentParser(description="Collect arXiv papers into SQLite.")
    parser.add_argument("--category", choices=sorted(SUPPORTED_CATEGORIES), help="one category")
    parser.add_argument("--all", action="store_true", help="collect all 5 categories")
    parser.add_argument("--count", type=int, default=200, help="target papers PER category")
    parser.add_argument(
        "--include-cross-lists",
        action="store_true",
        help="also keep papers whose primary category is different",
    )
    parser.add_argument("--stats", action="store_true", help="show database statistics only")
    args = parser.parse_args()

    if args.stats:
        show_stats()
        return

    primary_only = not args.include_cross_lists

    if args.all:
        results = collect_all(list(SUPPORTED_CATEGORIES), args.count, primary_only)
    elif args.category:
        results = [collect_category(args.category, args.count, primary_only)]
    else:
        parser.print_help()
        return

    print_summary(results)
    show_stats()


if __name__ == "__main__":
    main()