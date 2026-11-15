"""Query parsing and evaluation: Boolean, phrase, proximity, wildcard and field queries."""

import re
from typing import Dict, List, Optional, Tuple

from app.indexer import FieldIndex, InvertedIndex, normalize_field
from app.preprocessing import preprocess


class QuerySyntaxError(ValueError):
    """Raised when a query cannot be parsed."""


# ======================================================================
# Postings list operations (two-pointer merges on sorted doc-id lists)
# ======================================================================
def intersect(a: List[int], b: List[int]) -> List[int]:
    i = j = 0
    out: List[int] = []
    while i < len(a) and j < len(b):
        if a[i] == b[j]:
            out.append(a[i])
            i += 1
            j += 1
        elif a[i] < b[j]:
            i += 1
        else:
            j += 1
    return out


def union(a: List[int], b: List[int]) -> List[int]:
    i = j = 0
    out: List[int] = []
    while i < len(a) and j < len(b):
        if a[i] == b[j]:
            out.append(a[i])
            i += 1
            j += 1
        elif a[i] < b[j]:
            out.append(a[i])
            i += 1
        else:
            out.append(b[j])
            j += 1
    out.extend(a[i:])
    out.extend(b[j:])
    return out


def difference(a: List[int], b: List[int]) -> List[int]:
    """a minus b."""
    i = j = 0
    out: List[int] = []
    while i < len(a):
        if j >= len(b) or a[i] < b[j]:
            out.append(a[i])
            i += 1
        elif a[i] == b[j]:
            i += 1
            j += 1
        else:
            j += 1
    return out


# ======================================================================
# Positional search: phrase and proximity
# ======================================================================
def _candidates(fi: FieldIndex, terms: List[str]) -> List[int]:
    """Documents containing ALL the given terms."""
    result: Optional[List[int]] = None
    for term in terms:
        docs = fi.doc_ids(term)
        result = docs if result is None else intersect(result, docs)
        if not result:
            return []
    return result or []


def phrase_docs(fi: FieldIndex, terms: List[str]) -> List[int]:
    """Documents where the terms occur consecutively, in order."""
    hits: List[int] = []
    for doc_id in _candidates(fi, terms):
        first_positions = fi.postings[terms[0]][doc_id]
        rest = [set(fi.postings[t][doc_id]) for t in terms[1:]]
        if any(all((p + i + 1) in positions for i, positions in enumerate(rest)) for p in first_positions):
            hits.append(doc_id)
    return hits


def _min_window(position_lists: List[List[int]]) -> int:
    """Smallest (max - min) span containing one position from every list."""
    events = sorted((pos, k) for k, plist in enumerate(position_lists) for pos in plist)
    need = len(position_lists)
    counts = [0] * need
    have = 0
    left = 0
    best = float("inf")
    for right in range(len(events)):
        k = events[right][1]
        if counts[k] == 0:
            have += 1
        counts[k] += 1
        while have == need:
            best = min(best, events[right][0] - events[left][0])
            kl = events[left][1]
            counts[kl] -= 1
            if counts[kl] == 0:
                have -= 1
            left += 1
    return int(best) if best != float("inf") else 10**9


def proximity_docs(fi: FieldIndex, terms: List[str], window: int) -> List[int]:
    """Documents where all terms occur within `window` positions of each other (any order)."""
    unique = list(dict.fromkeys(terms))
    hits: List[int] = []
    for doc_id in _candidates(fi, unique):
        lists = [fi.postings[t][doc_id] for t in unique]
        if len(unique) == 1 or _min_window(lists) <= window:
            hits.append(doc_id)
    return hits


# ======================================================================
# Lexer and parser
# ======================================================================
TOKEN_RE = re.compile(
    r'''
    (?P<lparen>\() |
    (?P<rparen>\)) |
    (?:(?P<field>[A-Za-z]+):)?
    (?:"(?P<phrase>[^"]*)"(?:~(?P<prox>\d+))? | (?P<word>[^\s()"]+))
    ''',
    re.VERBOSE,
)

Node = Tuple  # ("term", text, field) | ("phrase", text, field, slop) | ("not", n) | ("and"/"or", l, r)


def _lex(query: str) -> List[Tuple[str, object]]:
    tokens: List[Tuple[str, object]] = []
    for m in TOKEN_RE.finditer(query):
        if m.group("lparen"):
            tokens.append(("LPAREN", None))
        elif m.group("rparen"):
            tokens.append(("RPAREN", None))
        else:
            field = normalize_field(m.group("field")) if m.group("field") else None
            if m.group("phrase") is not None:
                prox = m.group("prox")
                tokens.append(("PHRASE", (m.group("phrase"), field, int(prox) if prox else None)))
            else:
                word = m.group("word")
                if field is None and word in ("AND", "OR", "NOT"):
                    tokens.append((word, None))
                else:
                    tokens.append(("TERM", (word, field)))
    return tokens


class _Parser:
    def __init__(self, tokens: List[Tuple[str, object]]) -> None:
        self.tokens = tokens
        self.pos = 0

    def peek(self) -> Optional[str]:
        return self.tokens[self.pos][0] if self.pos < len(self.tokens) else None

    def next(self) -> Tuple[str, object]:
        token = self.tokens[self.pos]
        self.pos += 1
        return token

    def parse(self) -> Node:
        if not self.tokens:
            raise QuerySyntaxError("Empty query.")
        node = self.or_expr()
        if self.pos < len(self.tokens):
            raise QuerySyntaxError("Unbalanced closing parenthesis.")
        return node

    def or_expr(self) -> Node:
        node = self.and_expr()
        while self.peek() == "OR":
            self.next()
            node = ("or", node, self.and_expr())
        return node

    def and_expr(self) -> Node:
        node = self.not_expr()
        while True:
            kind = self.peek()
            if kind == "AND":
                self.next()
                node = ("and", node, self.not_expr())
            elif kind in ("TERM", "PHRASE", "LPAREN", "NOT"):   # implicit AND
                node = ("and", node, self.not_expr())
            else:
                break
        return node

    def not_expr(self) -> Node:
        if self.peek() == "NOT":
            self.next()
            return ("not", self.not_expr())
        return self.primary()

    def primary(self) -> Node:
        kind = self.peek()
        if kind == "LPAREN":
            self.next()
            node = self.or_expr()
            if self.peek() != "RPAREN":
                raise QuerySyntaxError("Missing closing parenthesis.")
            self.next()
            return node
        if kind == "TERM":
            _, (text, field) = self.next()
            return ("term", text, field)
        if kind == "PHRASE":
            _, (text, field, slop) = self.next()
            return ("phrase", text, field, slop)
        where = "at the end of the query" if kind is None else f"near '{kind}'"
        raise QuerySyntaxError(f"Expected a search term {where}.")


def parse_query(query: str) -> Node:
    return _Parser(_lex(query or "")).parse()


def format_ast(node: Node) -> str:
    kind = node[0]
    if kind == "term":
        return (f"{node[2]}:" if node[2] else "") + node[1]
    if kind == "phrase":
        text = f'"{node[1]}"' + (f"~{node[3]}" if node[3] is not None else "")
        return (f"{node[2]}:" if node[2] else "") + text
    if kind == "not":
        return f"NOT {format_ast(node[1])}"
    return f"({format_ast(node[1])} {kind.upper()} {format_ast(node[2])})"


# ======================================================================
# Evaluation
# ======================================================================
class _Evaluator:
    def __init__(self, index: InvertedIndex, default_field: str) -> None:
        self.index = index
        self.default_field = default_field
        self.ranking_terms: List[str] = []
        self.ignored: List[str] = []

    def _note_terms(self, terms: List[str], negated: bool) -> None:
        if negated:
            return
        for term in terms:
            if term not in self.ranking_terms:
                self.ranking_terms.append(term)

    def evaluate(self, node: Node, negated: bool = False) -> Optional[List[int]]:
        kind = node[0]
        if kind == "term":
            return self._term(node[1], node[2], negated)
        if kind == "phrase":
            return self._phrase(node[1], node[2], node[3], negated)
        if kind == "not":
            child = self.evaluate(node[1], not negated)
            return None if child is None else difference(self.index.all_doc_ids, child)
        left = self.evaluate(node[1], negated)
        right = self.evaluate(node[2], negated)
        if left is None:
            return right
        if right is None:
            return left
        return intersect(left, right) if kind == "and" else union(left, right)

    def _term(self, text: str, field: Optional[str], negated: bool) -> Optional[List[int]]:
        fi = self.index.field(field or self.default_field)
        if "*" in text or "?" in text:
            stems = self.index.expand_wildcard(text, fi.name)
            self._note_terms(stems, negated)
            result: List[int] = []
            for stem in stems:
                result = union(result, fi.doc_ids(stem))
            return result
        terms = preprocess(text)
        if not terms:
            self.ignored.append(text)
            return None
        self._note_terms(terms, negated)
        return _candidates(fi, terms)

    def _phrase(
        self, text: str, field: Optional[str], slop: Optional[int], negated: bool
    ) -> Optional[List[int]]:
        fi = self.index.field(field or self.default_field)
        terms = preprocess(text)
        if not terms:
            self.ignored.append(text)
            return None
        self._note_terms(terms, negated)
        if len(terms) == 1:
            return fi.doc_ids(terms[0])
        if slop is None:
            return phrase_docs(fi, terms)
        return proximity_docs(fi, terms, slop)


def evaluate_query(query: str, index: InvertedIndex, default_field: str = "all") -> Dict:
    """Parse and evaluate a query. Returns an UNRANKED set of matching document ids."""
    field = normalize_field(default_field)
    ast = parse_query(query)
    evaluator = _Evaluator(index, field)
    doc_ids = evaluator.evaluate(ast) or []
    return {
        "query": query,
        "parsed": format_ast(ast),
        "default_field": field,
        "doc_ids": doc_ids,
        "count": len(doc_ids),
        "ranking_terms": evaluator.ranking_terms,
        "ignored_terms": evaluator.ignored,
    }


if __name__ == "__main__":
    # ---- self-tests on small hand-made data (verifies the algorithms) ----
    assert intersect([1, 3, 5, 7], [3, 4, 5, 8]) == [3, 5]
    assert union([1, 3, 5], [2, 3, 6]) == [1, 2, 3, 5, 6]
    assert difference([1, 2, 3, 4], [2, 4]) == [1, 3]
    assert _min_window([[1, 10], [4, 20]]) == 3

    test_index = FieldIndex("test")
    test_index.add_document(1, [["neural", "network", "model"]])
    test_index.add_document(2, [["network", "neural", "model"]])
    test_index.add_document(3, [["neural", "deep", "network"]])
    assert phrase_docs(test_index, ["neural", "network"]) == [1]
    assert proximity_docs(test_index, ["neural", "network"], 1) == [1, 2]
    assert proximity_docs(test_index, ["neural", "network"], 2) == [1, 2, 3]
    print("Self-tests passed.\n")

    # ---- real queries on your arXiv index ----
    from app.indexer import get_index

    idx = get_index()
    print(f"Index: {len(idx.docs)} docs, {len(idx.fields['all'].postings)} terms\n")
    demos = [
        "retrieval",
        "retrieval AND ranking",
        "retrieval OR ranking",
        "retrieval NOT neural",
        '"language model"',
        '"language model"~3',
        "retriev*",
        "title:retrieval",
        "(retrieval OR recommendation) AND neural",
    ]
    for q in demos:
        res = evaluate_query(q, idx)
        print(f"{q:<42} -> {res['count']:>4} docs | {res['parsed']}")