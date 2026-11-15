"""In-memory positional inverted index built from the papers stored in SQLite."""

import re
import threading
import time
from datetime import datetime, timezone
from typing import Dict, List, Optional, Tuple

from app import database
from app.preprocessing import normalize_text, remove_stop_words, stem_word, tokenize

FIELDS = ("all", "title", "author", "abstract")
FIELD_ALIASES = {"authors": "author"}
POSITION_GAP = 1000          # keeps phrases from matching across title/abstract/author boundaries
MAX_WILDCARD_TERMS = 1000


def normalize_field(name: Optional[str]) -> str:
    name = (name or "all").strip().lower()
    name = FIELD_ALIASES.get(name, name)
    if name not in FIELDS:
        raise ValueError(f"Unknown field '{name}'. Use one of: {', '.join(FIELDS)}.")
    return name


def _analyze_text(text: str) -> Tuple[List[str], List[str]]:
    """Return (surface_words, stems). Same steps as preprocessing.preprocess()."""
    surface = remove_stop_words(tokenize(normalize_text(text)))
    return surface, [stem_word(w) for w in surface]


def _wildcard_regex(pattern: str) -> "re.Pattern[str]":
    parts = []
    for ch in pattern:
        if ch == "*":
            parts.append(".*")
        elif ch == "?":
            parts.append(".")
        else:
            parts.append(re.escape(ch))
    return re.compile("".join(parts))


def paper_summary(paper: Dict, snippet_len: int = 300) -> Dict:
    """Compact paper dict for search result lists."""
    abstract = paper["abstract"]
    if len(abstract) > snippet_len:
        abstract = abstract[:snippet_len].rsplit(" ", 1)[0] + "..."
    return {
        "id": paper["id"],
        "arxiv_id": paper["arxiv_id"],
        "title": paper["title"],
        "authors": paper["authors"],
        "snippet": abstract,
        "primary_category": paper["primary_category"],
        "categories": paper["categories"],
        "published": paper["published"],
        "abs_url": paper["abs_url"],
        "pdf_url": paper["pdf_url"],
    }


class FieldIndex:
    """Positional inverted index for one field: term -> {doc_id: [positions]}."""

    def __init__(self, name: str) -> None:
        self.name = name
        self.postings: Dict[str, Dict[int, List[int]]] = {}
        self.doc_lengths: Dict[int, int] = {}

    def add_document(self, doc_id: int, segments: List[List[str]]) -> None:
        offset = 0
        length = 0
        for stems in segments:
            for i, term in enumerate(stems):
                self.postings.setdefault(term, {}).setdefault(doc_id, []).append(offset + i)
            offset += len(stems) + POSITION_GAP
            length += len(stems)
        self.doc_lengths[doc_id] = length

    def doc_ids(self, term: str) -> List[int]:
        return sorted(self.postings.get(term, {}))

    def df(self, term: str) -> int:
        return len(self.postings.get(term, {}))

    def cf(self, term: str) -> int:
        return sum(len(p) for p in self.postings.get(term, {}).values())

    def tf(self, term: str, doc_id: int) -> int:
        return len(self.postings.get(term, {}).get(doc_id, []))

    def total_tokens(self) -> int:
        return sum(self.doc_lengths.values())


class InvertedIndex:
    def __init__(self) -> None:
        self.fields: Dict[str, FieldIndex] = {name: FieldIndex(name) for name in FIELDS}
        self.docs: Dict[int, Dict] = {}
        self.all_doc_ids: List[int] = []
        self.surface_to_stem: Dict[str, str] = {}
        self.built_at: Optional[str] = None
        self.build_ms: float = 0.0

    # ---------- building ----------
    def _add_text(self, text: str) -> List[str]:
        surface, stems = _analyze_text(text)
        for word, stem in zip(surface, stems):
            self.surface_to_stem[word] = stem
        return stems

    def build(self, papers: List[Dict]) -> "InvertedIndex":
        start = time.perf_counter()
        for paper in papers:
            doc_id = paper["id"]
            self.docs[doc_id] = paper
            title_stems = self._add_text(paper["title"])
            abstract_stems = self._add_text(paper["abstract"])
            author_stems = [self._add_text(a) for a in paper["authors"]]

            self.fields["title"].add_document(doc_id, [title_stems])
            self.fields["abstract"].add_document(doc_id, [abstract_stems])
            self.fields["author"].add_document(doc_id, author_stems)
            self.fields["all"].add_document(doc_id, [title_stems, abstract_stems] + author_stems)

        self.all_doc_ids = sorted(self.docs)
        self.build_ms = round((time.perf_counter() - start) * 1000, 1)
        self.built_at = datetime.now(timezone.utc).isoformat()
        return self

    # ---------- access ----------
    def field(self, name: Optional[str]) -> FieldIndex:
        return self.fields[normalize_field(name)]

    def expand_wildcard(self, pattern: str, field: str = "all") -> List[str]:
        """Expand a wildcard (* and ?) into index terms (stems) of the given field."""
        pattern = pattern.strip().lower()
        if not re.search(r"[a-z0-9]", pattern):
            raise ValueError("A wildcard needs at least one letter or digit, e.g. retriev*")
        fi = self.field(field)
        regex = _wildcard_regex(pattern)

        stems = set()
        for surface, stem in self.surface_to_stem.items():     # match original words
            if regex.fullmatch(surface):
                stems.add(stem)
        if pattern.endswith("*") and not re.search(r"[*?]", pattern[:-1]):
            prefix = stem_word(pattern[:-1]) if pattern[:-1].isalnum() else pattern[:-1]
            for term in fi.postings:                            # match stemmed prefix
                if term.startswith(prefix):
                    stems.add(term)
        return sorted(s for s in stems if s in fi.postings)[:MAX_WILDCARD_TERMS]

    # ---------- index explorer ----------
    def stats(self) -> Dict:
        fi = self.fields["all"]
        total_docs = len(self.docs)
        total_tokens = fi.total_tokens()
        top = sorted(fi.postings.items(), key=lambda kv: (-len(kv[1]), kv[0]))[:10]
        return {
            "total_documents": total_docs,
            "unique_terms": len(fi.postings),
            "total_tokens": total_tokens,
            "avg_doc_length": round(total_tokens / total_docs, 2) if total_docs else 0,
            "postings_entries": sum(len(p) for p in fi.postings.values()),
            "unique_terms_by_field": {n: len(f.postings) for n, f in self.fields.items()},
            "built_at": self.built_at,
            "build_ms": self.build_ms,
            "top_terms_by_df": [{"term": t, "df": len(p)} for t, p in top],
        }

    def list_terms(
        self, field: str = "all", prefix: str = "", sort: str = "df", limit: int = 50, offset: int = 0
    ) -> Tuple[int, List[Dict]]:
        fi = self.field(field)
        prefix = prefix.strip().lower()
        items = [(t, len(p)) for t, p in fi.postings.items() if t.startswith(prefix)]
        if sort == "alpha":
            items.sort(key=lambda x: x[0])
        else:
            items.sort(key=lambda x: (-x[1], x[0]))
        page = items[offset : offset + limit]
        return len(items), [{"term": t, "df": df, "cf": fi.cf(t)} for t, df in page]

    def lookup_term(self, raw: str, field: str = "all", limit: int = 50) -> Dict:
        fi = self.field(field)
        tokens = tokenize(normalize_text(raw))
        if not tokens:
            raise ValueError("Enter a term to look up.")
        word = tokens[0]
        term = word if word in fi.postings else stem_word(word)
        postings = fi.postings.get(term, {})
        entries = []
        for doc_id in sorted(postings)[:limit]:
            paper = self.docs[doc_id]
            entries.append(
                {
                    "doc_id": doc_id,
                    "arxiv_id": paper["arxiv_id"],
                    "title": paper["title"],
                    "tf": len(postings[doc_id]),
                    "positions": postings[doc_id][:30],
                }
            )
        return {
            "queried": raw,
            "term": term,
            "field": fi.name,
            "found": bool(postings),
            "df": len(postings),
            "cf": sum(len(p) for p in postings.values()),
            "postings_shown": len(entries),
            "postings": entries,
        }


# ---------- shared index instance ----------
_index: Optional[InvertedIndex] = None
_lock = threading.Lock()


def rebuild_index() -> InvertedIndex:
    """Rebuild the index from SQLite (call after collecting new papers)."""
    global _index
    with _lock:
        database.init_db()
        _index = InvertedIndex().build(database.get_all_papers())
        return _index


def get_index() -> InvertedIndex:
    global _index
    if _index is None:
        with _lock:
            if _index is None:
                database.init_db()
                _index = InvertedIndex().build(database.get_all_papers())
    return _index


if __name__ == "__main__":
    index = get_index()
    info = index.stats()
    print(f"Documents indexed : {info['total_documents']}")
    print(f"Unique terms      : {info['unique_terms']}")
    print(f"Total tokens      : {info['total_tokens']}")
    print(f"Avg doc length    : {info['avg_doc_length']}")
    print(f"Build time        : {info['build_ms']} ms")
    print("Top 5 terms by document frequency:")
    for item in info["top_terms_by_df"][:5]:
        print(f"  {item['term']:<15} df={item['df']}")
    result = index.lookup_term("retrieval", "all", limit=3)
    print(f"\nTerm 'retrieval' -> index term '{result['term']}', df={result['df']}, cf={result['cf']}")
    for p in result["postings"]:
        print(f"  doc {p['doc_id']:<5} tf={p['tf']:<3} {p['title'][:60]}")