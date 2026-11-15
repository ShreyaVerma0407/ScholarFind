"""Evaluation of the three rankers against YOUR relevance judgments (nothing is fabricated).

judgments.json format (backend/data/judgments.json):
{"queries": [{"query": "neural ranking", "relevant": ["2501.01234", "2502.05678"]}]}
"""

import argparse
import json
from typing import Dict, List

from app.config import DATA_DIR
from app.indexer import InvertedIndex, get_index
from app.ranking import ALGORITHMS, average_precision, search_ranked

JUDGMENTS_PATH = DATA_DIR / "judgments.json"


def load_judgments() -> List[Dict]:
    if not JUDGMENTS_PATH.exists():
        return []
    try:
        data = json.loads(JUDGMENTS_PATH.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ValueError(f"judgments.json is not valid JSON: {exc}") from exc
    entries = data.get("queries", []) if isinstance(data, dict) else []
    return [e for e in entries if isinstance(e, dict) and e.get("query") and e.get("relevant")]


def run_evaluation(index: InvertedIndex, top_k: int = 10) -> Dict:
    entries = load_judgments()
    arxiv_to_doc = {p["arxiv_id"]: d for d, p in index.docs.items()}
    metric_names = ("precision_at_k", "recall_at_k", "average_precision")
    sums = {a: {m: 0.0 for m in metric_names} for a in ALGORITHMS}
    per_query: List[Dict] = []

    for entry in entries:
        relevant = {arxiv_to_doc[a] for a in entry["relevant"] if a in arxiv_to_doc}
        unknown = [a for a in entry["relevant"] if a not in arxiv_to_doc]
        if not relevant:
            continue
        row = {
            "query": entry["query"],
            "relevant_in_collection": len(relevant),
            "unknown_ids": unknown,
            "algorithms": {},
        }
        for algo in ALGORITHMS:
            ranked_ids = [d for d, _ in search_ranked(entry["query"], index, algo)["ranked"]]
            top = ranked_ids[:top_k]
            hits = sum(1 for d in top if d in relevant)
            metrics = {
                "precision_at_k": round(hits / len(top), 4) if top else 0.0,
                "recall_at_k": round(hits / len(relevant), 4),
                "average_precision": round(average_precision(ranked_ids, relevant), 4),
            }
            row["algorithms"][algo] = metrics
            for name in metric_names:
                sums[algo][name] += metrics[name]
        per_query.append(row)

    used = len(per_query)
    return {
        "judged_queries": used,
        "top_k": top_k,
        "per_query": per_query,
        "mean": {a: {m: round(v / used, 4) for m, v in s.items()} for a, s in sums.items()} if used else None,
        "note": (
            "Computed from the relevance judgments in data/judgments.json."
            if used
            else "No relevance judgments found. Create backend/data/judgments.json "
            "(see python -m app.evaluation --pool) to enable precision/recall."
        ),
    }


def pool(index: InvertedIndex, query: str, top_k: int) -> None:
    seen: Dict[int, List[str]] = {}
    for algo in ALGORITHMS:
        for doc_id, _ in search_ranked(query, index, algo)["ranked"][:top_k]:
            seen.setdefault(doc_id, []).append(algo)
    print(f"Pooled top-{top_k} results for: {query}  ({len(seen)} distinct papers)\n")
    for doc_id, algos in sorted(seen.items(), key=lambda kv: (-len(kv[1]), kv[0])):
        paper = index.docs[doc_id]
        print(f"{paper['arxiv_id']:<16} [{','.join(algos)}]")
        print(f"    {paper['title'][:100]}")
    print("\nRead the abstracts, then list the arXiv ids you judge RELEVANT in data/judgments.json")


def main() -> None:
    parser = argparse.ArgumentParser(description="Evaluate rankers against your judgments.")
    parser.add_argument("--init", action="store_true", help="create an empty judgments.json")
    parser.add_argument("--pool", metavar="QUERY", help="list pooled top results to judge")
    parser.add_argument("--top", type=int, default=10)
    parser.add_argument("--run", action="store_true", help="compute precision/recall/MAP")
    args = parser.parse_args()

    if args.init:
        if JUDGMENTS_PATH.exists():
            print(f"{JUDGMENTS_PATH} already exists.")
        else:
            JUDGMENTS_PATH.write_text(json.dumps({"queries": []}, indent=2), encoding="utf-8")
            print(f"Created {JUDGMENTS_PATH}")
    elif args.pool:
        pool(get_index(), args.pool, args.top)
    elif args.run:
        result = run_evaluation(get_index(), args.top)
        print(result["note"])
        if result["mean"]:
            print(f"\nMean over {result['judged_queries']} queries (top-{args.top}):")
            for algo, m in result["mean"].items():
                print(f"  {algo:<7} P@k={m['precision_at_k']}  R@k={m['recall_at_k']}  MAP={m['average_precision']}")
    else:
        parser.print_help()


if __name__ == "__main__":
    main()