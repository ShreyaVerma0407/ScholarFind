"""Ranked retrieval: TF-IDF, cosine similarity and BM25 over the positional inverted index."""

import itertools
import math
import re
import time
from collections import Counter
from typing import Dict, List, Optional, Set

from app.indexer import FieldIndex, InvertedIndex, normalize_field, paper_summary
from app.preprocessing import preprocess
from app.query_processor import evaluate_query

ALGORITHMS = ("tfidf", "cosine", "bm25")
BM25_K1 = 1.5
BM25_B = 0.75

# A query is "structured" if it uses Boolean operators, quotes, parentheses, wildcards or field: prefixes.
_STRUCTURED_RE = re.compile(
    r'\b(?:AND|OR|NOT)\b|["()*]|\w\?\w|(?i:\b(?:all|title|author|authors|abstract):)'
)


# ======================================================================
# Scoring functions: each returns {doc_id: score} for documents sharing >= 1 query term
# ======================================================================
def _score_tfidf(fi: FieldIndex, terms: Counter, n_docs: int) -> Dict[int, float]:
    scores: Dict[int, float] = {}
    for term, qtf in terms.items():
        postings = fi.postings.get(term)
        if not postings:
            continue
        idf = math.log10(n_docs / len(postings))
        query_weight = 1 + math.log10(qtf)
        for doc_id, positions in postings.items():
            doc_weight = (1 + math.log10(len(positions))) * idf
            scores[doc_id] = scores.get(doc_id, 0.0) + query_weight * doc_weight
    return scores


def _doc_norms(fi: FieldIndex, n_docs: int) -> Dict[int, float]:
    """Euclidean norm of every document's TF-IDF vector (cached on the FieldIndex object)."""
    cached = getattr(fi, "_tfidf_norms", None)
    if cached is not None:
        return cached
    squares: Dict[int, float] = {}
    for postings in fi.postings.values():
        idf = math.log10(n_docs / len(postings))
        for doc_id, positions in postings.items():
            weight = (1 + math.log10(len(positions))) * idf
            squares[doc_id] = squares.get(doc_id, 0.0) + weight * weight
    norms = {doc_id: math.sqrt(value) for doc_id, value in squares.items()}
    fi._tfidf_norms = norms          # a rebuilt index creates new FieldIndex objects, so no stale cache
    return norms


def _score_cosine(fi: FieldIndex, terms: Counter, n_docs: int) -> Dict[int, float]:
    norms = _doc_norms(fi, n_docs)
    dots: Dict[int, float] = {}
    query_sq = 0.0
    for term, qtf in terms.items():
        postings = fi.postings.get(term)
        if not postings:
            continue                  # terms outside the vocabulary have no idf and are ignored
        idf = math.log10(n_docs / len(postings))
        query_weight = (1 + math.log10(qtf)) * idf
        query_sq += query_weight * query_weight
        for doc_id, positions in postings.items():
            doc_weight = (1 + math.log10(len(positions))) * idf
            dots[doc_id] = dots.get(doc_id, 0.0) + query_weight * doc_weight
    query_norm = math.sqrt(query_sq)
    scores: Dict[int, float] = {}
    for doc_id, dot in dots.items():
        denominator = query_norm * norms.get(doc_id, 0.0)
        scores[doc_id] = dot / denominator if denominator > 0 else 0.0
    return scores


def _score_bm25(fi: FieldIndex, terms: Counter, n_docs: int) -> Dict[int, float]:
    avg_len = fi.total_tokens() / n_docs if n_docs else 0.0
    scores: Dict[int, float] = {}
    for term in terms:
        postings = fi.postings.get(term)
        if not postings:
            continue
        df = len(postings)
        idf = math.log(1 + (n_docs - df + 0.5) / (df + 0.5))
        for doc_id, positions in postings.items():
            tf = len(positions)
            norm = 1 - BM25_B + BM25_B * fi.doc_lengths[doc_id] / avg_len
            scores[doc_id] = scores.get(doc_id, 0.0) + idf * tf * (BM25_K1 + 1) / (tf + BM25_K1 * norm)
    return scores


_SCORERS = {"tfidf": _score_tfidf, "cosine": _score_cosine, "bm25": _score_bm25}


# ======================================================================
# Query preparation and ranked search
# ======================================================================
def _prepare(query: str, index: InvertedIndex, field: str) -> Dict:
    if _STRUCTURED_RE.search(query):
        parsed = evaluate_query(query, index, field)
        return {
            "mode": "structured",
            "terms": Counter(parsed["ranking_terms"]),
            "candidates": set(parsed["doc_ids"]),
            "parsed": parsed["parsed"],
            "ignored": parsed["ignored_terms"],
        }
    terms = Counter(preprocess(query))
    tokens = re.findall(r"[A-Za-z0-9]+", query)
    return {
        "mode": "plain",
        "terms": terms,
        "candidates": None,
        "parsed": " OR ".join(terms) if terms else "",
        "ignored": [t for t in tokens if not preprocess(t)],
    }


def search_ranked(
    query: str, index: InvertedIndex, algorithm: str = "bm25", field: str = "all"
) -> Dict:
    """Rank documents for a query. Returns ALL matches as a sorted [(doc_id, score)] list."""
    algorithm = (algorithm or "bm25").lower()
    if algorithm not in ALGORITHMS:
        raise ValueError(f"Unknown algorithm '{algorithm}'. Use one of: {', '.join(ALGORITHMS)}.")
    field = normalize_field(field)

    prep = _prepare(query, index, field)
    fi = index.field(field)
    n_docs = len(fi.doc_lengths)
    if algorithm == "cosine" and n_docs:
        _doc_norms(fi, n_docs)        # index-time work: excluded from the ranking time

    start = time.perf_counter()
    scores = _SCORERS[algorithm](fi, prep["terms"], n_docs) if n_docs else {}
    if prep["candidates"] is not None:
        scores = {doc_id: scores.get(doc_id, 0.0) for doc_id in prep["candidates"]}
    ranked = sorted(scores.items(), key=lambda item: (-item[1], item[0]))
    rank_ms = round((time.perf_counter() - start) * 1000, 3)

    return {
        "query": query,
        "mode": prep["mode"],
        "parsed": prep["parsed"],
        "algorithm": algorithm,
        "field": field,
        "query_terms": list(prep["terms"]),
        "ignored_terms": prep["ignored"],
        "ranked": ranked,
        "rank_ms": rank_ms,
    }


# ======================================================================
# Evaluation helpers and algorithm comparison
# ======================================================================
def average_precision(ranked_ids: List[int], relevant: Set[int]) -> float:
    if not relevant:
        return 0.0
    hits = 0
    total = 0.0
    for position, doc_id in enumerate(ranked_ids, 1):
        if doc_id in relevant:
            hits += 1
            total += hits / position
    return total / len(relevant)


def compare_algorithms(
    query: str,
    index: InvertedIndex,
    field: str = "all",
    top_k: int = 10,
    relevant_arxiv_ids: Optional[List[str]] = None,
) -> Dict:
    field = normalize_field(field)
    arxiv_to_doc = {paper["arxiv_id"]: doc_id for doc_id, paper in index.docs.items()}
    relevant: Set[int] = set()
    unknown: List[str] = []
    for arxiv_id in relevant_arxiv_ids or []:
        if arxiv_id in arxiv_to_doc:
            relevant.add(arxiv_to_doc[arxiv_id])
        else:
            unknown.append(arxiv_id)

    runs = {algo: search_ranked(query, index, algo, field) for algo in ALGORITHMS}
    full_rank = {
        algo: {doc_id: pos for pos, (doc_id, _) in enumerate(run["ranked"], 1)}
        for algo, run in runs.items()
    }

    algorithms_out: Dict[str, Dict] = {}
    top_sets: Dict[str, Set[int]] = {}
    for algo, run in runs.items():
        ranked = run["ranked"]
        top = ranked[:top_k]
        top_sets[algo] = {doc_id for doc_id, _ in top}
        results = []
        for pos, (doc_id, score) in enumerate(top, 1):
            item = paper_summary(index.docs[doc_id])
            item["rank"] = pos
            item["score"] = round(score, 6)
            results.append(item)
        metrics = None
        if relevant:
            hits = sum(1 for doc_id, _ in top if doc_id in relevant)
            metrics = {
                "precision_at_k": round(hits / len(top), 4) if top else 0.0,
                "recall_at_k": round(hits / len(relevant), 4),
                "average_precision": round(average_precision([d for d, _ in ranked], relevant), 4),
                "relevant_retrieved_in_top_k": hits,
            }
        algorithms_out[algo] = {
            "total_matches": len(ranked),
            "rank_ms": run["rank_ms"],
            "results": results,
            "metrics": metrics,
        }

    union_docs: Set[int] = set().union(*top_sets.values()) if top_sets else set()
    rank_table = []
    for doc_id in union_docs:
        ranks = {algo: full_rank[algo].get(doc_id) for algo in ALGORITHMS}
        rank_table.append(
            {
                "arxiv_id": index.docs[doc_id]["arxiv_id"],
                "title": index.docs[doc_id]["title"],
                "ranks": ranks,
                "best_rank": min(r for r in ranks.values() if r is not None),
            }
        )
    rank_table.sort(key=lambda row: (row["best_rank"], row["title"]))

    overlap: Dict[str, Optional[float]] = {}
    for a, b in itertools.combinations(ALGORITHMS, 2):
        union = top_sets[a] | top_sets[b]
        overlap[f"{a}_vs_{b}"] = round(len(top_sets[a] & top_sets[b]) / len(union), 4) if union else None

    base = runs["bm25"]
    return {
        "query": query,
        "mode": base["mode"],
        "parsed": base["parsed"],
        "field": field,
        "top_k": top_k,
        "query_terms": base["query_terms"],
        "ignored_terms": base["ignored_terms"],
        "algorithms": algorithms_out,
        "rank_table": rank_table,
        "top_k_overlap_jaccard": overlap,
        "judgments": {
            "provided": bool(relevant_arxiv_ids),
            "relevant_in_collection": len(relevant),
            "unknown_ids": unknown,
            "note": (
                "Metrics computed from the relevance judgments you supplied."
                if relevant
                else "No usable relevance judgments supplied, so precision/recall are not computed."
            ),
        },
    }


# ======================================================================
# Self-test (hand-checkable corpus) + demo on the real index
# ======================================================================
def _self_test() -> None:
    papers = [
        {"id": 1, "title": "", "abstract": "alpha alpha beta", "authors": []},
        {"id": 2, "title": "", "abstract": "beta gamma", "authors": []},
        {"id": 3, "title": "", "abstract": "alpha gamma gamma delta", "authors": []},
    ]
    idx = InvertedIndex().build(papers)
    # N=3, df(alpha)=2, tf(alpha, doc1)=2, tf(alpha, doc3)=1, doc lengths 3/2/4, avgdl=3
    idf2 = math.log10(3 / 2)
    w_a1 = (1 + math.log10(2)) * idf2

    r = search_ranked("alpha", idx, "tfidf")
    assert [d for d, _ in r["ranked"]] == [1, 3]
    assert math.isclose(r["ranked"][0][1], w_a1, rel_tol=1e-9)
    assert math.isclose(r["ranked"][1][1], idf2, rel_tol=1e-9)

    r = search_ranked("alpha", idx, "cosine")
    norm1 = math.sqrt(w_a1 ** 2 + idf2 ** 2)          # doc 1 contains alpha and beta
    assert math.isclose(r["ranked"][0][1], w_a1 / norm1, rel_tol=1e-9)
    assert all(0 <= s <= 1.0000001 for _, s in r["ranked"])

    r = search_ranked("alpha", idx, "bm25")
    idf_bm = math.log(1 + (3 - 2 + 0.5) / (2 + 0.5))
    expected = idf_bm * (2 * (BM25_K1 + 1)) / (2 + BM25_K1 * (1 - BM25_B + BM25_B * 3 / 3))
    assert math.isclose(r["ranked"][0][1], expected, rel_tol=1e-9)

    r = search_ranked("alpha gamma", idx, "bm25")
    assert r["ranked"][0][0] == 3                      # only doc 3 has both terms
    r = search_ranked("alpha AND gamma", idx, "bm25")
    assert [d for d, _ in r["ranked"]] == [3]
    r = search_ranked("alpha NOT gamma", idx, "tfidf")
    assert [d for d, _ in r["ranked"]] == [1]
    print("Ranking self-tests passed (TF-IDF, cosine, BM25 match hand-computed values).\n")


if __name__ == "__main__":
    _self_test()

    from app.indexer import get_index

    index = get_index()
    print(f"Index: {len(index.docs)} documents\n")
    for q in ("neural information retrieval", '"language model" AND retrieval'):
        print(f"Query: {q}")
        for algo in ALGORITHMS:
            res = search_ranked(q, index, algo)
            print(f"  [{algo}] {len(res['ranked'])} matches, ranking time {res['rank_ms']} ms")
            for rank, (doc_id, score) in enumerate(res["ranked"][:3], 1):
                print(f"     {rank}. {score:.4f}  {index.docs[doc_id]['title'][:70]}")
        print()