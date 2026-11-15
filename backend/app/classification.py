"""Document classification: Naive Bayes and KNN over TF-IDF vectors (scikit-learn)."""

import threading
from collections import Counter
from typing import Dict, List, Optional

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics import accuracy_score, classification_report, confusion_matrix
from sklearn.model_selection import train_test_split
from sklearn.naive_bayes import MultinomialNB
from sklearn.neighbors import KNeighborsClassifier

from app.config import SUPPORTED_CATEGORIES
from app.indexer import InvertedIndex, get_index
from app.preprocessing import preprocess

KNN_K = 5
TEST_SIZE = 0.2
RANDOM_STATE = 42


def _text(paper: Dict) -> str:
    return f"{paper['title']} {paper['abstract']}"


class DocumentClassifier:
    def __init__(self, index: InvertedIndex) -> None:
        self.index = index
        papers = [index.docs[d] for d in index.all_doc_ids if index.docs[d]["primary_category"]]
        labels = [p["primary_category"] for p in papers]
        counts = Counter(labels)
        if len(papers) < 20 or len(counts) < 2:
            raise ValueError(
                "Need at least 20 labelled papers from 2 or more categories. Run the collector first."
            )

        stratify = labels if min(counts.values()) >= 2 else None
        positions = list(range(len(papers)))
        train_pos, test_pos = train_test_split(
            positions, test_size=TEST_SIZE, random_state=RANDOM_STATE, stratify=stratify
        )
        self.train_papers = [papers[i] for i in train_pos]
        self.y_train = [labels[i] for i in train_pos]
        self.y_test = [labels[i] for i in test_pos]
        self.train_arxiv = {p["arxiv_id"] for p in self.train_papers}

        self.vectorizer = TfidfVectorizer(analyzer=preprocess, sublinear_tf=True)
        self.x_train = self.vectorizer.fit_transform([_text(p) for p in self.train_papers])
        self.x_test = self.vectorizer.transform([_text(papers[i]) for i in test_pos])

        self.nb = MultinomialNB(alpha=1.0).fit(self.x_train, self.y_train)
        self.knn = KNeighborsClassifier(
            n_neighbors=min(KNN_K, len(self.train_papers)), metric="cosine", algorithm="brute"
        ).fit(self.x_train, self.y_train)
        self.classes = [str(c) for c in self.nb.classes_]

    # ---------- evaluation on the held-out test set ----------
    def _evaluate(self, model) -> Dict:
        predicted = model.predict(self.x_test)
        report = classification_report(
            self.y_test, predicted, labels=self.classes, output_dict=True, zero_division=0
        )
        return {
            "accuracy": round(float(accuracy_score(self.y_test, predicted)), 4),
            "macro_f1": round(float(report["macro avg"]["f1-score"]), 4),
            "per_class": {
                c: {
                    "precision": round(float(report[c]["precision"]), 4),
                    "recall": round(float(report[c]["recall"]), 4),
                    "f1": round(float(report[c]["f1-score"]), 4),
                    "support": int(report[c]["support"]),
                }
                for c in self.classes
            },
            "confusion_matrix": confusion_matrix(self.y_test, predicted, labels=self.classes).tolist(),
        }

    def evaluate(self) -> Dict:
        return {
            "classes": self.classes,
            "train_size": len(self.y_train),
            "test_size": len(self.y_test),
            "naive_bayes": self._evaluate(self.nb),
            "knn": {**self._evaluate(self.knn), "k": self.knn.n_neighbors},
            "note": "Metrics are measured on a held-out 20% test split (fixed random seed).",
        }

    # ---------- prediction ----------
    @staticmethod
    def _ranked(classes, probabilities) -> List[Dict]:
        pairs = sorted(zip(classes, probabilities), key=lambda cp: -cp[1])
        return [
            {
                "category": str(c),
                "name": SUPPORTED_CATEGORIES.get(str(c), str(c)),
                "probability": round(float(p), 4),
            }
            for c, p in pairs
        ]

    def predict(self, text: str) -> Dict:
        vec = self.vectorizer.transform([text])
        if vec.nnz == 0:
            raise ValueError("None of the words in this text appear in the training vocabulary.")
        nb_ranked = self._ranked(self.nb.classes_, self.nb.predict_proba(vec)[0])
        knn_ranked = self._ranked(self.knn.classes_, self.knn.predict_proba(vec)[0])
        distances, indices = self.knn.kneighbors(vec)
        neighbors = []
        for dist, i in zip(distances[0], indices[0]):
            paper = self.train_papers[int(i)]
            neighbors.append(
                {
                    "arxiv_id": paper["arxiv_id"],
                    "title": paper["title"],
                    "category": paper["primary_category"],
                    "similarity": round(1 - float(dist), 4),
                }
            )
        return {
            "naive_bayes": {"prediction": nb_ranked[0]["category"], "probabilities": nb_ranked},
            "knn": {
                "prediction": knn_ranked[0]["category"],
                "k": self.knn.n_neighbors,
                "probabilities": knn_ranked,
                "neighbors": neighbors,
            },
        }

    def classify_paper(self, arxiv_id: str) -> Dict:
        paper = next((p for p in self.index.docs.values() if p["arxiv_id"] == arxiv_id), None)
        if paper is None:
            raise KeyError(arxiv_id)
        result = self.predict(_text(paper))
        result["actual_category"] = paper["primary_category"]
        result["in_training_set"] = arxiv_id in self.train_arxiv
        return result


_classifier: Optional[DocumentClassifier] = None
_lock = threading.Lock()


def get_classifier() -> DocumentClassifier:
    """Cached per index object, so it retrains automatically after the index is rebuilt."""
    global _classifier
    index = get_index()
    with _lock:
        if _classifier is None or _classifier.index is not index:
            _classifier = DocumentClassifier(index)
        return _classifier


if __name__ == "__main__":
    clf = get_classifier()
    ev = clf.evaluate()
    print(f"Train {ev['train_size']} / test {ev['test_size']} | classes: {ev['classes']}")
    print(f"Naive Bayes accuracy: {ev['naive_bayes']['accuracy']}  macro-F1: {ev['naive_bayes']['macro_f1']}")
    print(f"KNN (k={ev['knn']['k']}) accuracy: {ev['knn']['accuracy']}  macro-F1: {ev['knn']['macro_f1']}")
    sample = "We propose a convolutional network for image segmentation and object detection."
    res = clf.predict(sample)
    print(f"\n{sample}\n  NB : {res['naive_bayes']['prediction']}   KNN: {res['knn']['prediction']}")