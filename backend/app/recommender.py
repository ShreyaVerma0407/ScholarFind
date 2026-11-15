"""Similar-paper recommendation and near-duplicate detection (TF-IDF + cosine similarity)."""

import threading
from typing import Dict, List, Optional

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer

from app.indexer import InvertedIndex, get_index, paper_summary
from app.preprocessing import preprocess


class Recommender:
    def __init__(self, index: InvertedIndex) -> None:
        self.index = index
        self.doc_ids = list(index.all_doc_ids)
        if len(self.doc_ids) < 2:
            raise ValueError("At least 2 indexed papers are needed.")
        texts = [f"{index.docs[d]['title']} {index.docs[d]['abstract']}" for d in self.doc_ids]
        self.vectorizer = TfidfVectorizer(analyzer=preprocess, sublinear_tf=True)
        self.matrix = self.vectorizer.fit_transform(texts).tocsr()     # rows are L2-normalised
        self.terms = self.vectorizer.get_feature_names_out()
        self.row_of = {index.docs[d]["arxiv_id"]: i for i, d in enumerate(self.doc_ids)}

    def _shared_terms(self, i: int, j: int, top: int = 5) -> List[str]:
        product = self.matrix[i].multiply(self.matrix[j]).tocsr()
        if product.nnz == 0:
            return []
        order = np.argsort(-product.data)[:top]
        return [str(self.terms[product.indices[k]]) for k in order]

    def similar(self, arxiv_id: str, limit: int = 10) -> Dict:
        if arxiv_id not in self.row_of:
            raise KeyError(arxiv_id)
        i = self.row_of[arxiv_id]
        sims = (self.matrix @ self.matrix[i].T).toarray().ravel()
        sims[i] = -1.0                                   # exclude the paper itself
        items = []
        for j in np.argsort(-sims)[:limit]:
            if sims[j] <= 0:
                break
            item = paper_summary(self.index.docs[self.doc_ids[int(j)]])
            item["similarity"] = round(float(sims[j]), 4)
            item["shared_terms"] = self._shared_terms(i, int(j))
            items.append(item)
        source = self.index.docs[self.doc_ids[i]]
        return {
            "source": {
                "arxiv_id": source["arxiv_id"],
                "title": source["title"],
                "primary_category": source["primary_category"],
            },
            "method": "TF-IDF vectors + cosine similarity",
            "items": items,
        }

    def duplicates(self, threshold: float = 0.8, limit: int = 50) -> Dict:
        pairs = []
        n = self.matrix.shape[0]
        block = 500
        for start in range(0, n, block):
            sims = (self.matrix[start : start + block] @ self.matrix.T).toarray()
            rows, cols = np.nonzero(sims >= threshold)
            for r, c in zip(rows, cols):
                i = start + int(r)
                if int(c) > i:                            # each pair once, no self-pairs
                    pairs.append((float(sims[r, c]), i, int(c)))
        pairs.sort(reverse=True)
        items = []
        for sim, i, j in pairs[:limit]:
            a = self.index.docs[self.doc_ids[i]]
            b = self.index.docs[self.doc_ids[j]]
            items.append(
                {
                    "similarity": round(sim, 4),
                    "a": {"arxiv_id": a["arxiv_id"], "title": a["title"]},
                    "b": {"arxiv_id": b["arxiv_id"], "title": b["title"]},
                }
            )
        return {"threshold": threshold, "total_pairs": len(pairs), "items": items}


_recommender: Optional[Recommender] = None
_lock = threading.Lock()


def get_recommender() -> Recommender:
    global _recommender
    index = get_index()
    with _lock:
        if _recommender is None or _recommender.index is not index:
            _recommender = Recommender(index)
        return _recommender


if __name__ == "__main__":
    rec = get_recommender()
    first = rec.index.docs[rec.doc_ids[0]]
    result = rec.similar(first["arxiv_id"], 3)
    print(f"Papers similar to: {result['source']['title'][:70]}")
    for item in result["items"]:
        print(f"  {item['similarity']:.4f}  {item['title'][:60]}  shared={item['shared_terms']}")
    dup = rec.duplicates(0.8)
    print(f"\nNear-duplicate pairs at threshold 0.8: {dup['total_pairs']}")