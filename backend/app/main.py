"""ScholarFind FastAPI application (Stage 7: collection, documents, preprocessing, index, Boolean + ranked search)."""

import threading
import time
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from typing import Dict, Optional

from fastapi import BackgroundTasks, FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from app import database
from app.collector import collect_all, collect_category
from app.config import APP_NAME, APP_VERSION, FRONTEND_ORIGINS, SUPPORTED_CATEGORIES
from app.indexer import get_index, paper_summary, rebuild_index
from app.preprocessing import analyze
from app.query_processor import evaluate_query
from app.ranking import compare_algorithms, search_ranked
from app.advanced_search import get_helper
from app.classification import get_classifier
from app.recommender import get_recommender
from app.evaluation import run_evaluation


@asynccontextmanager
async def lifespan(app: FastAPI):
    database.init_db()
    try:
        idx = get_index()
        print(f"Index ready: {len(idx.docs)} documents, {len(idx.fields['all'].postings)} terms", flush=True)
    except Exception as exc:  # noqa: BLE001
        print(f"Index build failed at startup: {exc}", flush=True)
    yield


app = FastAPI(title=f"{APP_NAME} API", version=APP_VERSION, lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=FRONTEND_ORIGINS,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ---------- collection state (one collection job at a time) ----------
collection_lock = threading.Lock()
collection_status = {
    "running": False,
    "category": None,
    "target_count": None,
    "started_at": None,
    "finished_at": None,
    "log": [],
    "results": [],
    "error": None,
}


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


class CollectRequest(BaseModel):
    category: str = Field(..., description="a category code like cs.IR, or 'all'")
    count: int = Field(200, ge=1, le=1000, description="target papers per category")
    primary_only: bool = True


def run_collection(category: str, count: int, primary_only: bool) -> None:
    def log(message: str) -> None:
        print(message, flush=True)
        collection_status["log"].append(message)
        del collection_status["log"][:-50]          # keep only the last 50 lines

    try:
        if category == "all":
            results = collect_all(list(SUPPORTED_CATEGORIES), count, primary_only, log)
        else:
            results = [collect_category(category, count, primary_only, log=log)]
        collection_status["results"] = results
        rebuild_index()
        log("Search index rebuilt with the new papers.")
    except Exception as exc:  # noqa: BLE001
        collection_status["error"] = str(exc)
        log(f"Collection failed: {exc}")
    finally:
        collection_status["running"] = False
        collection_status["finished_at"] = _now()


# ---------- basic routes ----------
@app.get("/api/health")
def health():
    return {"status": "ok", "app": APP_NAME, "version": APP_VERSION}


@app.get("/api/categories")
def categories():
    return [{"code": code, "name": name} for code, name in SUPPORTED_CATEGORIES.items()]


@app.get("/api/stats/papers")
def paper_stats():
    return {
        "total_papers": database.count_papers(),
        "by_primary_category": database.count_by_primary_category(),
    }


@app.get("/api/algorithms")
def algorithms():
    return [
        {"id": "bm25", "name": "BM25", "description": "Probabilistic ranking with term-frequency saturation and length normalisation (k1=1.5, b=0.75)."},
        {"id": "tfidf", "name": "TF-IDF", "description": "Sum of (1+log tf) x log(N/df) weights of the query terms; no length normalisation."},
        {"id": "cosine", "name": "Cosine similarity", "description": "Cosine of the angle between the TF-IDF vectors of the query and the document."},
    ]


# ---------- collection routes ----------
@app.post("/api/collect", status_code=202)
def start_collection(request: CollectRequest, background_tasks: BackgroundTasks):
    if request.category != "all" and request.category not in SUPPORTED_CATEGORIES:
        raise HTTPException(
            status_code=400,
            detail=f"Unknown category. Use one of {list(SUPPORTED_CATEGORIES)} or 'all'.",
        )

    with collection_lock:
        if collection_status["running"]:
            raise HTTPException(status_code=409, detail="A collection is already running.")
        collection_status.update(
            {
                "running": True,
                "category": request.category,
                "target_count": request.count,
                "started_at": _now(),
                "finished_at": None,
                "log": [],
                "results": [],
                "error": None,
            }
        )

    background_tasks.add_task(run_collection, request.category, request.count, request.primary_only)
    return {"message": "Collection started", "category": request.category, "count": request.count}


@app.get("/api/collect/status")
def collection_state():
    return collection_status


# ---------- document management routes ----------
@app.get("/api/papers")
def list_papers(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    category: Optional[str] = None,
    q: Optional[str] = None,
):
    if category and category not in SUPPORTED_CATEGORIES:
        raise HTTPException(status_code=400, detail="Unknown category.")
    items, total = database.list_papers(page, page_size, category, q)
    pages = (total + page_size - 1) // page_size
    return {"total": total, "page": page, "page_size": page_size, "pages": pages, "items": items}


@app.get("/api/papers/{arxiv_id:path}")
def get_paper(arxiv_id: str):
    paper = database.get_paper_by_arxiv_id(arxiv_id)
    if paper is None:
        raise HTTPException(status_code=404, detail="Paper not found.")
    return paper


# ---------- preprocessing routes ----------
class PreprocessRequest(BaseModel):
    text: str = Field(..., min_length=1, max_length=20000)


@app.post("/api/preprocess")
def preprocess_text(request: PreprocessRequest):
    return analyze(request.text)


@app.get("/api/preprocess/paper")
def preprocess_paper(arxiv_id: str):
    paper = database.get_paper_by_arxiv_id(arxiv_id)
    if paper is None:
        raise HTTPException(status_code=404, detail="Paper not found.")
    return {
        "arxiv_id": arxiv_id,
        "title": analyze(paper["title"]),
        "abstract": analyze(paper["abstract"]),
    }


# ---------- index explorer routes ----------
@app.get("/api/index/stats")
def index_stats():
    return get_index().stats()


@app.post("/api/index/rebuild")
def index_rebuild():
    return rebuild_index().stats()


@app.get("/api/index/terms")
def index_terms(
    field: str = "all",
    prefix: str = "",
    sort: str = Query("df", pattern="^(df|alpha)$"),
    limit: int = Query(50, ge=1, le=500),
    offset: int = Query(0, ge=0),
):
    try:
        total, items = get_index().list_terms(field, prefix, sort, limit, offset)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return {"field": field, "prefix": prefix, "total": total, "items": items}


@app.get("/api/index/term")
def index_term(
    term: str = Query(..., min_length=1),
    field: str = "all",
    limit: int = Query(50, ge=1, le=500),
):
    try:
        return get_index().lookup_term(term, field, limit)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


# ---------- Boolean search (unranked) ----------
@app.get("/api/search/boolean")
def boolean_search(
    q: str = Query(..., min_length=1),
    field: str = "all",
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
):
    index = get_index()
    start = time.perf_counter()
    try:
        result = evaluate_query(q, index, field)
    except ValueError as exc:       # includes QuerySyntaxError
        raise HTTPException(status_code=400, detail=str(exc))
    elapsed_ms = round((time.perf_counter() - start) * 1000, 3)

    papers = [index.docs[doc_id] for doc_id in result["doc_ids"]]
    papers.sort(key=lambda p: p["published"], reverse=True)      # Boolean results are unranked
    total = len(papers)
    pages = (total + page_size - 1) // page_size
    window = papers[(page - 1) * page_size : page * page_size]

    database.log_search(q, "boolean", total, elapsed_ms)
    return {
        "query": q,
        "parsed": result["parsed"],
        "field": result["default_field"],
        "ignored_terms": result["ignored_terms"],
        "total": total,
        "page": page,
        "page_size": page_size,
        "pages": pages,
        "time_ms": elapsed_ms,
        "items": [paper_summary(p) for p in window],
    }


# ---------- ranked search (TF-IDF / cosine / BM25) ----------
def _ranked_payload(result: Dict, index, page: int, page_size: int, category: Optional[str]) -> Dict:
    ranked = result["ranked"]
    if category:
        ranked = [(d, s) for d, s in ranked if index.docs[d]["primary_category"] == category]
    total = len(ranked)
    pages = (total + page_size - 1) // page_size
    start = (page - 1) * page_size
    fi = index.field(result["field"])

    items = []
    for offset, (doc_id, score) in enumerate(ranked[start : start + page_size]):
        item = paper_summary(index.docs[doc_id])
        item["rank"] = start + offset + 1
        item["score"] = round(score, 6)
        item["matched_terms"] = [t for t in result["query_terms"] if doc_id in fi.postings.get(t, {})]
        items.append(item)

    return {
        "query": result["query"],
        "mode": result["mode"],
        "parsed": result["parsed"],
        "algorithm": result["algorithm"],
        "field": result["field"],
        "category": category,
        "query_terms": result["query_terms"],
        "ignored_terms": result["ignored_terms"],
        "total": total,
        "page": page,
        "page_size": page_size,
        "pages": pages,
        "rank_ms": result["rank_ms"],
        "time_ms": result["rank_ms"],
        "items": items,
    }


@app.get("/api/search")
def ranked_search(
    q: str = Query(..., min_length=1, max_length=300),
    algorithm: str = Query("bm25", pattern="^(tfidf|cosine|bm25)$"),
    field: str = "all",
    category: Optional[str] = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(10, ge=1, le=100),
):
    if category and category not in SUPPORTED_CATEGORIES:
        raise HTTPException(status_code=400, detail="Unknown category.")
    index = get_index()
    start = time.perf_counter()
    try:
        result = search_ranked(q, index, algorithm, field)
    except ValueError as exc:       # includes QuerySyntaxError
        raise HTTPException(status_code=400, detail=str(exc))
    payload = _ranked_payload(result, index, page, page_size, category)
    payload["time_ms"] = round((time.perf_counter() - start) * 1000, 3)    # total response time
    database.log_search(q, algorithm, payload["total"], payload["time_ms"])
    return payload


@app.get("/api/search/compare")
def compare_search(
    q: str = Query(..., min_length=1, max_length=300),
    field: str = "all",
    top_k: int = Query(10, ge=1, le=50),
    relevant: Optional[str] = Query(None, description="comma-separated arXiv ids judged relevant"),
):
    ids = [x.strip() for x in relevant.split(",") if x.strip()] if relevant else None
    try:
        return compare_algorithms(q, get_index(), field, top_k, ids)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

# ---------- advanced search routes (spelling, autocomplete, related, synonyms, fuzzy) ----------
@app.get("/api/suggest/autocomplete")
def suggest_autocomplete(q: str = Query("", max_length=200), limit: int = Query(8, ge=1, le=20)):
    return {"query": q, "suggestions": get_helper().autocomplete(q, limit)}


@app.get("/api/suggest/spelling")
def suggest_spelling(q: str = Query(..., min_length=1, max_length=300)):
    return {"query": q, **get_helper().spell_check(q)}


@app.get("/api/suggest/related")
def suggest_related(q: str = Query(..., min_length=1, max_length=300), limit: int = Query(10, ge=1, le=30)):
    try:
        return {"query": q, **get_helper().related_keywords(q, limit)}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.get("/api/search/advanced")
def advanced_search(
    q: str = Query(..., min_length=1, max_length=300),
    mode: str = Query("synonyms", pattern="^(synonyms|fuzzy)$"),
    algorithm: str = Query("bm25", pattern="^(tfidf|cosine|bm25)$"),
    field: str = "all",
    category: Optional[str] = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(10, ge=1, le=100),
):
    if category and category not in SUPPORTED_CATEGORIES:
        raise HTTPException(status_code=400, detail="Unknown category.")
    helper = get_helper()
    index = get_index()
    start = time.perf_counter()
    expansion = helper.expand_synonyms(q) if mode == "synonyms" else helper.expand_fuzzy(q)
    if not expansion["expanded_query"]:
        raise HTTPException(status_code=400, detail="The query contains no searchable words.")
    try:
        result = search_ranked(expansion["expanded_query"], index, algorithm, field)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    payload = _ranked_payload(result, index, page, page_size, category)
    payload["time_ms"] = round((time.perf_counter() - start) * 1000, 3)
    payload.update(
        {
            "original_query": q,
            "expansion_mode": mode,
            "expanded_query": expansion["expanded_query"],
            "expansions": expansion["expansions"],
        }
    )
    database.log_search(q, algorithm, payload["total"], payload["time_ms"])
    return payload

# ---------- classification and similar papers ----------
class ClassifyRequest(BaseModel):
    text: str = Field(..., min_length=3, max_length=20000)


@app.get("/api/classify/evaluate")
def classify_evaluate():
    try:
        return get_classifier().evaluate()
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.post("/api/classify")
def classify_text(request: ClassifyRequest):
    try:
        return get_classifier().predict(request.text)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.get("/api/classify/paper")
def classify_paper(arxiv_id: str):
    try:
        return get_classifier().classify_paper(arxiv_id)
    except KeyError:
        raise HTTPException(status_code=404, detail="Paper not found.")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.get("/api/similar")
def similar_papers(arxiv_id: str, limit: int = Query(10, ge=1, le=50)):
    try:
        return get_recommender().similar(arxiv_id, limit)
    except KeyError:
        raise HTTPException(status_code=404, detail="Paper not found in the index.")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.get("/api/duplicates")
def duplicate_papers(
    threshold: float = Query(0.8, ge=0.3, le=1.0), limit: int = Query(50, ge=1, le=200)
):
    try:
        return get_recommender().duplicates(threshold, limit)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


# ---------- analytics and evaluation ----------
@app.get("/api/analytics")
def analytics():
    stats = get_index().stats()
    return {
        "total_papers": database.count_papers(),
        "indexed_documents": stats["total_documents"],
        "unique_terms": stats["unique_terms"],
        "total_searches": database.count_searches(),
        "top_queries": database.top_queries(10),
        "category_distribution": [
            {"category": code, "name": SUPPORTED_CATEGORIES.get(code, code), "papers": n}
            for code, n in database.count_by_primary_category().items()
        ],
        "algorithm_performance": database.algorithm_performance(),
        "recent_searches": database.recent_searches(30),
    }


@app.get("/api/evaluate")
def evaluate_engine(top_k: int = Query(10, ge=1, le=50)):
    try:
        return run_evaluation(get_index(), top_k)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))