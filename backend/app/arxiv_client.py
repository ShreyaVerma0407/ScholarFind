"""Client for the official arXiv API (Atom/XML). No API key needed."""

import re
import time
import xml.etree.ElementTree as ET
from typing import Dict, List, Optional, Tuple

import requests

from app.config import (
    ARXIV_API_URL,
    ARXIV_DELAY_SECONDS,
    MAX_RETRIES,
    PAGE_SIZE,
    REQUEST_TIMEOUT,
    USER_AGENT,
)

NS = {
    "atom": "http://www.w3.org/2005/Atom",
    "opensearch": "http://a9.com/-/spec/opensearch/1.1/",
    "arxiv": "http://arxiv.org/schemas/atom",
}

RETRY_STATUS = {429, 500, 502, 503, 504}

_last_request_time = 0.0


class ArxivError(Exception):
    """Raised when the arXiv API cannot be used or returns an error."""


def _clean(text: Optional[str]) -> str:
    """Collapse all whitespace/newlines into single spaces."""
    return re.sub(r"\s+", " ", text or "").strip()


def _respect_rate_limit() -> None:
    """Make sure at least ARXIV_DELAY_SECONDS pass between two requests."""
    global _last_request_time
    if _last_request_time:
        elapsed = time.monotonic() - _last_request_time
        if elapsed < ARXIV_DELAY_SECONDS:
            time.sleep(ARXIV_DELAY_SECONDS - elapsed)
    _last_request_time = time.monotonic()


def parse_entry(entry: ET.Element) -> Optional[Dict]:
    """Convert one <entry> element into a paper dict. Returns None if unusable."""
    id_url = _clean(entry.findtext("atom:id", default="", namespaces=NS))

    # arXiv reports API errors as a feed containing a single special entry
    if "/api/errors" in id_url:
        summary = _clean(entry.findtext("atom:summary", default="", namespaces=NS))
        raise ArxivError(f"arXiv API error: {summary or id_url}")

    if "/abs/" not in id_url:
        return None

    raw_id = id_url.split("/abs/", 1)[1]            # e.g. 2301.00001v2 or cs/0101001v1
    arxiv_id = re.sub(r"v\d+$", "", raw_id)         # drop the version suffix

    title = _clean(entry.findtext("atom:title", default="", namespaces=NS))
    abstract = _clean(entry.findtext("atom:summary", default="", namespaces=NS))
    if not arxiv_id or not title or not abstract:
        return None                                  # malformed record

    authors = [
        _clean(a.findtext("atom:name", default="", namespaces=NS))
        for a in entry.findall("atom:author", NS)
    ]
    authors = [a for a in authors if a]

    categories = [c.get("term") for c in entry.findall("atom:category", NS) if c.get("term")]
    primary_el = entry.find("arxiv:primary_category", NS)
    if primary_el is not None and primary_el.get("term"):
        primary_category = primary_el.get("term")
    else:
        primary_category = categories[0] if categories else ""

    abs_url = f"https://arxiv.org/abs/{arxiv_id}"
    pdf_url = f"https://arxiv.org/pdf/{arxiv_id}"
    for link in entry.findall("atom:link", NS):
        href = link.get("href", "")
        if link.get("title") == "pdf" and href:
            pdf_url = href.replace("http://", "https://", 1)
        elif link.get("rel") == "alternate" and href:
            abs_url = href.replace("http://", "https://", 1)

    return {
        "arxiv_id": arxiv_id,
        "title": title,
        "authors": authors,
        "abstract": abstract,
        "primary_category": primary_category,
        "categories": categories,
        "published": _clean(entry.findtext("atom:published", default="", namespaces=NS)),
        "updated": _clean(entry.findtext("atom:updated", default="", namespaces=NS)),
        "abs_url": abs_url,
        "pdf_url": pdf_url,
    }


def _get_with_retries(params: Dict) -> requests.Response:
    last_error = "unknown error"
    for attempt in range(1, MAX_RETRIES + 1):
        _respect_rate_limit()
        try:
            response = requests.get(
                ARXIV_API_URL,
                params=params,
                headers={"User-Agent": USER_AGENT},
                timeout=REQUEST_TIMEOUT,
            )
        except requests.RequestException as exc:
            last_error = str(exc)
            print(f"   network error (attempt {attempt}/{MAX_RETRIES}): {exc}", flush=True)
            time.sleep(5 * attempt)
            continue

        if response.status_code == 200:
            return response

        last_error = f"HTTP {response.status_code}"
        if response.status_code in RETRY_STATUS:
            print(f"   {last_error} (attempt {attempt}/{MAX_RETRIES}), waiting...", flush=True)
            time.sleep(10 * attempt)
            continue
        break  # other status codes are not worth retrying

    raise ArxivError(f"arXiv request failed: {last_error}")


def fetch_page(
    category: str, start: int = 0, max_results: int = PAGE_SIZE
) -> Tuple[List[Dict], int]:
    """Fetch one page of papers for a category.

    Returns (valid_papers, raw_entry_count). raw_entry_count is how many entries
    arXiv returned (including unusable ones), which is what 'start' must advance by.
    """
    params = {
        "search_query": f"cat:{category}",
        "start": start,
        "max_results": max_results,
        "sortBy": "submittedDate",
        "sortOrder": "descending",
    }
    response = _get_with_retries(params)

    try:
        root = ET.fromstring(response.content)
    except ET.ParseError as exc:
        raise ArxivError(f"Could not parse arXiv response: {exc}") from exc

    entries = root.findall("atom:entry", NS)
    papers: List[Dict] = []
    for entry in entries:
        paper = parse_entry(entry)
        if paper is not None:
            papers.append(paper)
    return papers, len(entries)