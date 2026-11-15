"""End-to-end API check. Run from the backend folder:  python test_api.py

Uses FastAPI's TestClient (no server needed). Searches made by this test are removed
from the search log afterwards so your analytics stay accurate.
"""

import sys

from fastapi.testclient import TestClient

from app import database
from app.main import app


def last_log_id() -> int:
    with database.get_connection() as conn:
        return conn.execute("SELECT COALESCE(MAX(id), 0) FROM search_log").fetchone()[0]


def main() -> None:
    start_id = last_log_id()
    failures = 0

    with TestClient(app) as client:
        listing = client.get("/api/papers", params={"page_size": 1}).json()
        if not listing["items"]:
            print("Database is empty. Run: python collect_papers.py --all --count 200")
            sys.exit(1)
        sample_id = listing["items"][0]["arxiv_id"]

        checks = [
            ("health", "GET", "/api/health", {}, 200, lambda d: d["status"] == "ok"),
            ("paper list", "GET", "/api/papers", {"params": {"page_size": 2}}, 200, lambda d: len(d["items"]) == 2),
            ("paper 404", "GET", "/api/papers/does-not-exist", {}, 404, None),
            ("preprocess", "POST", "/api/preprocess", {"json": {"text": "Neural networks are learning"}}, 200,
             lambda d: d["final_index_terms"] == ["neural", "network", "learn"]),
            ("index stats", "GET", "/api/index/stats", {}, 200, lambda d: d["total_documents"] > 0),
            ("index term", "GET", "/api/index/term", {"params": {"term": "retrieval"}}, 200, lambda d: d["found"]),
            ("boolean search", "GET", "/api/search/boolean", {"params": {"q": "retrieval AND ranking"}}, 200,
             lambda d: "items" in d),
            ("search bm25", "GET", "/api/search", {"params": {"q": "neural information retrieval", "algorithm": "bm25"}}, 200,
             lambda d: d["total"] > 0),
            ("search tfidf", "GET", "/api/search", {"params": {"q": "neural information retrieval", "algorithm": "tfidf"}}, 200,
             lambda d: d["total"] > 0),
            ("search cosine", "GET", "/api/search", {"params": {"q": "neural information retrieval", "algorithm": "cosine"}}, 200,
             lambda d: d["total"] > 0),
            ("structured search", "GET", "/api/search", {"params": {"q": '"language model" AND retrieval'}}, 200,
             lambda d: d["mode"] == "structured"),
            ("bad query -> 400", "GET", "/api/search", {"params": {"q": "AND"}}, 400, None),
            ("compare", "GET", "/api/search/compare", {"params": {"q": "neural ranking"}}, 200,
             lambda d: set(d["algorithms"]) == {"tfidf", "cosine", "bm25"}),
            ("spelling", "GET", "/api/suggest/spelling", {"params": {"q": "retreival"}}, 200,
             lambda d: d["suggestion"] is not None),
            ("autocomplete", "GET", "/api/suggest/autocomplete", {"params": {"q": "retri"}}, 200,
             lambda d: len(d["suggestions"]) > 0),
            ("related keywords", "GET", "/api/suggest/related", {"params": {"q": "information retrieval"}}, 200,
             lambda d: "keywords" in d),
            ("synonym search", "GET", "/api/search/advanced", {"params": {"q": "nlp models", "mode": "synonyms"}}, 200,
             lambda d: "expanded_query" in d),
            ("fuzzy search", "GET", "/api/search/advanced", {"params": {"q": "retreival", "mode": "fuzzy"}}, 200,
             lambda d: "expanded_query" in d),
            ("classify evaluate", "GET", "/api/classify/evaluate", {}, 200,
             lambda d: 0 <= d["naive_bayes"]["accuracy"] <= 1),
            ("classify text", "POST", "/api/classify",
             {"json": {"text": "We propose a convolutional network for image segmentation"}}, 200, lambda d: "knn" in d),
            ("similar papers", "GET", "/api/similar", {"params": {"arxiv_id": sample_id}}, 200, lambda d: "items" in d),
            ("duplicates", "GET", "/api/duplicates", {}, 200, lambda d: "total_pairs" in d),
            ("analytics", "GET", "/api/analytics", {}, 200, lambda d: "category_distribution" in d),
            ("evaluate", "GET", "/api/evaluate", {}, 200, lambda d: "note" in d),
        ]

        for name, method, path, kwargs, expected, validator in checks:
            response = client.request(method, path, **kwargs)
            passed = response.status_code == expected
            if passed and validator is not None:
                try:
                    passed = bool(validator(response.json()))
                except Exception:  # noqa: BLE001
                    passed = False
            if not passed:
                failures += 1
            print(f"[{'OK' if passed else 'FAIL'}]  {name:<20} HTTP {response.status_code}")
            if not passed:
                print(f"        response: {response.text[:300]}")

    with database.get_connection() as conn:       # remove the searches made by this test
        conn.execute("DELETE FROM search_log WHERE id > ?", (start_id,))

    print()
    print("ALL CHECKS PASSED" if failures == 0 else f"{failures} CHECK(S) FAILED")
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()