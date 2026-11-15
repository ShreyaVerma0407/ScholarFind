"""SQLite access layer for ScholarFind."""

import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Dict, Iterator, List, Optional, Tuple

from app.config import DATA_DIR, DB_PATH

SCHEMA = """
CREATE TABLE IF NOT EXISTS papers (
    id                 INTEGER PRIMARY KEY AUTOINCREMENT,
    arxiv_id           TEXT NOT NULL UNIQUE,
    title              TEXT NOT NULL,
    authors            TEXT NOT NULL DEFAULT '',
    abstract           TEXT NOT NULL,
    primary_category   TEXT NOT NULL DEFAULT '',
    categories         TEXT NOT NULL DEFAULT '',
    published          TEXT NOT NULL DEFAULT '',
    updated            TEXT NOT NULL DEFAULT '',
    abs_url            TEXT NOT NULL DEFAULT '',
    pdf_url            TEXT NOT NULL DEFAULT '',
    collected_category TEXT NOT NULL DEFAULT '',
    fetched_at         TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_papers_collected_category ON papers(collected_category);
CREATE INDEX IF NOT EXISTS idx_papers_primary_category   ON papers(primary_category);

CREATE TABLE IF NOT EXISTS search_log (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    query        TEXT NOT NULL,
    algorithm    TEXT NOT NULL DEFAULT '',
    result_count INTEGER NOT NULL DEFAULT 0,
    response_ms  REAL NOT NULL DEFAULT 0,
    searched_at  TEXT NOT NULL
);
"""

# authors are stored as "Name One; Name Two; Name Three"
# categories are stored space-separated, e.g. "cs.AI cs.LG stat.ML"


@contextmanager
def get_connection() -> Iterator[sqlite3.Connection]:
    """Open a connection, commit on success, roll back on error, always close."""
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH, timeout=30)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db() -> None:
    """Create tables if they do not exist."""
    with get_connection() as conn:
        conn.executescript(SCHEMA)


def _row_to_paper(row: sqlite3.Row) -> Dict:
    """Convert a DB row into an API-friendly dict (authors/categories become lists)."""
    paper = dict(row)
    paper["authors"] = [a for a in paper["authors"].split("; ") if a]
    paper["categories"] = paper["categories"].split()
    return paper


# ---------------- inserting ----------------
def insert_papers(papers: List[Dict], collected_category: str) -> int:
    """Insert papers, ignoring duplicates. Returns how many NEW rows were added."""
    now = datetime.now(timezone.utc).isoformat()
    inserted = 0
    with get_connection() as conn:
        for p in papers:
            cursor = conn.execute(
                """
                INSERT OR IGNORE INTO papers
                    (arxiv_id, title, authors, abstract, primary_category, categories,
                     published, updated, abs_url, pdf_url, collected_category, fetched_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    p["arxiv_id"],
                    p["title"],
                    "; ".join(p.get("authors", [])),
                    p["abstract"],
                    p.get("primary_category", ""),
                    " ".join(p.get("categories", [])),
                    p.get("published", ""),
                    p.get("updated", ""),
                    p.get("abs_url", ""),
                    p.get("pdf_url", ""),
                    collected_category,
                    now,
                ),
            )
            if cursor.rowcount == 1:
                inserted += 1
    return inserted


# ---------------- counting ----------------
def count_papers() -> int:
    with get_connection() as conn:
        return conn.execute("SELECT COUNT(*) FROM papers").fetchone()[0]


def count_collected(category: str) -> int:
    """How many stored papers were collected under this category."""
    with get_connection() as conn:
        return conn.execute(
            "SELECT COUNT(*) FROM papers WHERE collected_category = ?", (category,)
        ).fetchone()[0]


def count_by_primary_category() -> Dict[str, int]:
    with get_connection() as conn:
        rows = conn.execute(
            """
            SELECT primary_category, COUNT(*) AS n
            FROM papers
            GROUP BY primary_category
            ORDER BY n DESC
            """
        ).fetchall()
    return {row["primary_category"]: row["n"] for row in rows}


# ---------------- reading ----------------
def get_sample_papers(limit: int = 3) -> List[Dict]:
    with get_connection() as conn:
        rows = conn.execute(
            "SELECT * FROM papers ORDER BY id DESC LIMIT ?", (limit,)
        ).fetchall()
    return [dict(row) for row in rows]


def get_paper_by_arxiv_id(arxiv_id: str) -> Optional[Dict]:
    with get_connection() as conn:
        row = conn.execute("SELECT * FROM papers WHERE arxiv_id = ?", (arxiv_id,)).fetchone()
    return _row_to_paper(row) if row else None


def get_all_papers() -> List[Dict]:
    """All papers in a stable order. Used by the indexer (Stage 5)."""
    with get_connection() as conn:
        rows = conn.execute("SELECT * FROM papers ORDER BY id").fetchall()
    return [_row_to_paper(row) for row in rows]


def list_papers(
    page: int = 1,
    page_size: int = 20,
    category: Optional[str] = None,
    q: Optional[str] = None,
) -> Tuple[List[Dict], int]:
    """Paginated paper listing with optional category filter and simple text filter.

    NOTE: the text filter is plain SQL LIKE for browsing only. The real search
    engine (inverted index + ranking) is built in later stages.
    """
    where: List[str] = []
    params: List = []
    if category:
        where.append("primary_category = ?")
        params.append(category)
    if q:
        like = f"%{q}%"
        where.append("(title LIKE ? OR abstract LIKE ? OR authors LIKE ?)")
        params.extend([like, like, like])
    where_sql = ("WHERE " + " AND ".join(where)) if where else ""

    with get_connection() as conn:
        total = conn.execute(f"SELECT COUNT(*) FROM papers {where_sql}", params).fetchone()[0]
        rows = conn.execute(
            f"SELECT * FROM papers {where_sql} ORDER BY published DESC, id DESC LIMIT ? OFFSET ?",
            params + [page_size, (page - 1) * page_size],
        ).fetchall()
    return [_row_to_paper(row) for row in rows], total


# ---------------- search log (used by analytics) ----------------
def log_search(query: str, algorithm: str, result_count: int, response_ms: float) -> None:
    with get_connection() as conn:
        conn.execute(
            """
            INSERT INTO search_log (query, algorithm, result_count, response_ms, searched_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (query, algorithm, result_count, response_ms, datetime.now(timezone.utc).isoformat()),
        )


def count_searches() -> int:
    with get_connection() as conn:
        return conn.execute("SELECT COUNT(*) FROM search_log").fetchone()[0]


def top_queries(limit: int = 10) -> List[Dict]:
    with get_connection() as conn:
        rows = conn.execute(
            """
            SELECT LOWER(query) AS query, COUNT(*) AS n
            FROM search_log
            GROUP BY LOWER(query)
            ORDER BY n DESC, query
            LIMIT ?
            """,
            (limit,),
        ).fetchall()
    return [{"query": row["query"], "count": row["n"]} for row in rows]



# ---------------- analytics helpers ----------------
def algorithm_performance() -> List[Dict]:
    with get_connection() as conn:
        rows = conn.execute(
            """
            SELECT algorithm, COUNT(*) AS searches, AVG(response_ms) AS avg_ms,
                   MIN(response_ms) AS min_ms, MAX(response_ms) AS max_ms,
                   AVG(result_count) AS avg_results
            FROM search_log
            WHERE algorithm != ''
            GROUP BY algorithm
            ORDER BY searches DESC
            """
        ).fetchall()
    return [
        {
            "algorithm": r["algorithm"],
            "searches": r["searches"],
            "avg_ms": round(r["avg_ms"], 3),
            "min_ms": round(r["min_ms"], 3),
            "max_ms": round(r["max_ms"], 3),
            "avg_results": round(r["avg_results"], 1),
        }
        for r in rows
    ]


def recent_searches(limit: int = 30) -> List[Dict]:
    with get_connection() as conn:
        rows = conn.execute(
            """
            SELECT query, algorithm, result_count, response_ms, searched_at
            FROM search_log ORDER BY id DESC LIMIT ?
            """,
            (limit,),
        ).fetchall()
    return [dict(r) for r in rows]