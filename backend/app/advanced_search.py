"""Advanced search: spelling correction, autocomplete, synonyms, fuzzy matching, related keywords."""

import bisect
import heapq
import math
import re
from collections import Counter
from typing import Dict, List, Optional, Tuple

import nltk

from app import database
from app.indexer import InvertedIndex, get_index
from app.preprocessing import (
    get_stop_words,
    normalize_text,
    preprocess,
    remove_stop_words,
    stem_word,
    tokenize,
)
from app.ranking import search_ranked

# Hand-written acronym expansions (domain knowledge for AI/IR papers)
DOMAIN_SYNONYMS: Dict[str, List[str]] = {
    "ai": ["artificial intelligence"],
    "ml": ["machine learning"],
    "dl": ["deep learning"],
    "nlp": ["natural language processing"],
    "cv": ["computer vision"],
    "ir": ["information retrieval"],
    "llm": ["large language model"],
    "llms": ["large language model"],
    "cnn": ["convolutional neural network"],
    "rnn": ["recurrent neural network"],
    "gan": ["generative adversarial network"],
    "rl": ["reinforcement learning"],
    "nn": ["neural network"],
    "rag": ["retrieval augmented generation"],
    "vqa": ["visual question answering"],
    "ocr": ["optical character recognition"],
}

_WORD_RE = re.compile(r"[A-Za-z0-9*?]+:?")


# ======================================================================
# Edit distance (Damerau-Levenshtein, optimal string alignment variant)
# ======================================================================
def edit_distance(a: str, b: str, max_dist: Optional[int] = None) -> int:
    """Minimum insertions, deletions, substitutions and adjacent swaps turning a into b.

    If max_dist is given and the distance is certainly larger, returns a value > max_dist early.
    """
    if a == b:
        return 0
    la, lb = len(a), len(b)
    if max_dist is not None and abs(la - lb) > max_dist:
        return max_dist + 1
    if la == 0 or lb == 0:
        return max(la, lb)

    prev_prev: List[int] = []
    prev = list(range(lb + 1))
    prev_min = 0
    for i in range(1, la + 1):
        cur = [i] + [0] * lb
        row_min = cur[0]
        for j in range(1, lb + 1):
            cost = 0 if a[i - 1] == b[j - 1] else 1
            value = min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + cost)
            if i > 1 and j > 1 and a[i - 1] == b[j - 2] and a[i - 2] == b[j - 1]:
                value = min(value, prev_prev[j - 2] + 1)
            cur[j] = value
            if value < row_min:
                row_min = value
        if max_dist is not None and row_min > max_dist and prev_min > max_dist:
            return max_dist + 1
        prev_min = row_min
        prev_prev, prev = prev, cur
    return prev[lb]


def max_distance(length: int) -> int:
    """How many edits we allow for a word of this length."""
    if length < 4:
        return 0
    return 1 if length <= 5 else 2


def _wordnet_synsets(word: str):
    from nltk.corpus import wordnet

    try:
        return wordnet.synsets(word)
    except LookupError:
        nltk.download("wordnet", quiet=True)
        nltk.download("omw-1.4", quiet=True)
        return wordnet.synsets(word)


# ======================================================================
# Helper object built from the current index
# ======================================================================
class AdvancedSearch:
    def __init__(self, index: InvertedIndex) -> None:
        self.index = index
        self.word_freq: Counter = Counter()
        for paper in index.docs.values():
            for text in [paper["title"], paper["abstract"]] + list(paper["authors"]):
                self.word_freq.update(remove_stop_words(tokenize(normalize_text(text))))

        self.vocab: List[str] = sorted(w for w in self.word_freq if w.isalpha() and len(w) >= 3)
        self.by_length: Dict[int, List[str]] = {}
        for word in self.vocab:
            self.by_length.setdefault(len(word), []).append(word)

        # stem -> most frequent surface word (readable display of index terms)
        best: Dict[str, str] = {}
        for word, freq in self.word_freq.items():
            stem = stem_word(word)
            if stem not in best or freq > self.word_freq[best[stem]]:
                best[stem] = word
        self.stem_display = best

        self._cand_cache: Dict[Tuple[str, int], List[Tuple[str, int, int]]] = {}
        self._syn_cache: Dict[str, List[str]] = {}

    # ---------- vocabulary ----------
    def is_known(self, word: str) -> bool:
        return word in self.word_freq or stem_word(word) in self.index.fields["all"].postings

    def candidates(self, word: str, max_dist: int, limit: int = 5) -> List[Tuple[str, int, int]]:
        """Vocabulary words within max_dist edits: [(word, distance, frequency)], best first."""
        if max_dist <= 0:
            return []
        key = (word, max_dist)
        if key not in self._cand_cache:
            if len(self._cand_cache) > 5000:
                self._cand_cache.clear()
            found = []
            for length in range(max(3, len(word) - max_dist), len(word) + max_dist + 1):
                for cand in self.by_length.get(length, ()):
                    if cand == word:
                        continue
                    dist = edit_distance(word, cand, max_dist)
                    if dist <= max_dist:
                        found.append((cand, dist, self.word_freq[cand]))
            found.sort(key=lambda x: (x[1], -x[2], x[0]))
            self._cand_cache[key] = found
        return self._cand_cache[key][:limit]

    def _query_words(self, query: str) -> List[str]:
        words = remove_stop_words(tokenize(normalize_text(query)))
        return list(dict.fromkeys(words))

    # ---------- 1. spelling correction ----------
    def spell_check(self, query: str) -> Dict:
        corrections: Dict[str, str] = {}
        details: Dict[str, List[Dict]] = {}

        def fix(match: "re.Match[str]") -> str:
            token = match.group(0)
            if token.endswith(":") or "*" in token or "?" in token or token in ("AND", "OR", "NOT"):
                return token
            low = token.lower()
            if not low.isalpha() or len(low) < 4 or low in get_stop_words() or self.is_known(low):
                return token
            cands = self.candidates(low, max_distance(len(low)), 5)
            if not cands:
                return token
            corrections[low] = cands[0][0]
            details[low] = [{"word": w, "distance": d, "freq": f} for w, d, f in cands]
            return cands[0][0]

        corrected = _WORD_RE.sub(fix, query)
        return {
            "suggestion": corrected if corrections else None,
            "corrections": corrections,
            "details": details,
        }

    # ---------- 2. autocomplete ----------
    def autocomplete(self, text: str, limit: int = 8) -> List[Dict]:
        text = text.lstrip().lower()
        if not text:
            return []
        suggestions: List[Dict] = []
        seen = set()

        for item in database.top_queries(200):                    # earlier searches first
            q = item["query"]
            if q.startswith(text) and q != text.strip() and q not in seen:
                seen.add(q)
                suggestions.append({"text": q, "type": "history"})

        match = re.search(r"([a-z0-9]+)$", text)                  # complete the last word
        if match:
            prefix, head = match.group(1), text[: match.start()]
            i = bisect.bisect_left(self.vocab, prefix)
            matches = []
            while i < len(self.vocab) and self.vocab[i].startswith(prefix):
                matches.append(self.vocab[i])
                i += 1
            for word in heapq.nlargest(limit, matches, key=lambda w: self.word_freq[w]):
                full = head + word
                if word != prefix and full not in seen:
                    seen.add(full)
                    suggestions.append({"text": full, "type": "term"})
        return suggestions[:limit]

    # ---------- 3. synonyms ----------
    def synonyms(self, word: str, limit: int = 4) -> List[str]:
        word = word.lower()
        if word in self._syn_cache:
            return self._syn_cache[word]
        result = list(DOMAIN_SYNONYMS.get(word, []))

        word_stem = stem_word(word)
        found: Dict[str, int] = {}
        for synset in _wordnet_synsets(word)[:3]:                 # most common senses only
            for lemma in synset.lemma_names():
                name = lemma.lower()
                if (
                    name.isalpha()
                    and name != word
                    and name in self.word_freq                    # must occur in our papers
                    and stem_word(name) != word_stem
                    and name not in get_stop_words()
                ):
                    found[name] = self.word_freq[name]
        result += [w for w, _ in sorted(found.items(), key=lambda kv: (-kv[1], kv[0]))[:limit]]
        self._syn_cache[word] = result
        return result

    def expand_synonyms(self, query: str) -> Dict:
        words = self._query_words(query)
        expansions: Dict[str, List[str]] = {}
        parts: List[str] = []
        for word in words:
            parts.append(word)
            syns = self.synonyms(word)
            if syns:
                expansions[word] = syns
            for syn in syns:
                parts.append(f'"{syn}"' if " " in syn else syn)
        return {"expanded_query": " OR ".join(dict.fromkeys(parts)), "expansions": expansions, "words": words}

    # ---------- 4. fuzzy matching ----------
    def expand_fuzzy(self, query: str, per_word: int = 4) -> Dict:
        words = self._query_words(query)
        expansions: Dict[str, List[str]] = {}
        parts: List[str] = []
        for word in words:
            parts.append(word)
            if word.isalpha() and len(word) >= 4:
                dist = 1 if self.is_known(word) else max_distance(len(word))
                variants = [w for w, _, _ in self.candidates(word, dist, per_word)]
                if variants:
                    expansions[word] = variants
                    parts.extend(variants)
        return {"expanded_query": " OR ".join(dict.fromkeys(parts)), "expansions": expansions, "words": words}

    # ---------- 5. related keywords ----------
    def related_keywords(self, query: str, limit: int = 10) -> Dict:
        result = search_ranked(query, self.index, "bm25", "all")
        top_docs = [doc_id for doc_id, score in result["ranked"][:10] if score > 0]
        if not top_docs:
            return {"keywords": [], "based_on_documents": 0}

        fi = self.index.fields["all"]
        n_docs = len(fi.doc_lengths)
        query_terms = set(result["query_terms"])
        scores: Counter = Counter()
        doc_hits: Counter = Counter()
        for doc_id in top_docs:
            paper = self.index.docs[doc_id]
            counts = Counter(preprocess(paper["title"] + " " + paper["abstract"]))
            for term, tf in counts.items():
                df = fi.df(term)
                if term in query_terms or df < 2 or term.isdigit() or len(term) < 3:
                    continue
                scores[term] += (1 + math.log10(tf)) * math.log10(n_docs / df)
                doc_hits[term] += 1

        min_hits = 2 if len(top_docs) >= 3 else 1
        keywords = []
        for term, score in scores.most_common():
            if doc_hits[term] >= min_hits:
                keywords.append(
                    {"keyword": self.stem_display.get(term, term), "score": round(score, 4), "docs": doc_hits[term]}
                )
            if len(keywords) >= limit:
                break
        return {"keywords": keywords, "based_on_documents": len(top_docs)}


# ---------- shared helper tied to the current index ----------
_helper: Optional[AdvancedSearch] = None


def get_helper() -> AdvancedSearch:
    global _helper
    index = get_index()
    if _helper is None or _helper.index is not index:      # index was rebuilt -> refresh vocabulary
        _helper = AdvancedSearch(index)
    return _helper


if __name__ == "__main__":
    assert edit_distance("kitten", "sitting") == 3
    assert edit_distance("ab", "ba") == 1
    assert edit_distance("retreival", "retrieval") == 1
    assert edit_distance("flaw", "lawn") == 2
    assert edit_distance("abcdef", "uvwxyz", 2) > 2
    print("Edit-distance self-tests passed.\n")

    helper = get_helper()
    print(f"Vocabulary: {len(helper.vocab)} words\n")

    for q in ("retreival of documants", "nueral netwrok"):
        res = helper.spell_check(q)
        print(f"spelling      {q!r} -> {res['suggestion']!r}   {res['corrections']}")
    for text in ("retri", "neural net"):
        print(f"autocomplete  {text!r} -> {[s['text'] for s in helper.autocomplete(text, 5)]}")
    for q in ("nlp image recognition", "model training"):
        res = helper.expand_synonyms(q)
        print(f"synonyms      {q!r} -> {res['expansions']}")
    res = helper.expand_fuzzy("retreival")
    print(f"fuzzy         'retreival' -> {res['expanded_query']}")
    res = helper.related_keywords("information retrieval", 8)
    print(f"related       'information retrieval' -> {[k['keyword'] for k in res['keywords']]}")