"""Text preprocessing: normalization, tokenization, stop words, stemming, lemmatization."""

import re
import unicodedata
from functools import lru_cache
from typing import Dict, List, Optional, Set

import nltk
from nltk.corpus import stopwords
from nltk.stem import PorterStemmer, WordNetLemmatizer

_stemmer = PorterStemmer()
_lemmatizer = WordNetLemmatizer()
_stop_words: Optional[Set[str]] = None

TOKEN_PATTERN = re.compile(r"[a-z0-9]+")


def get_stop_words() -> Set[str]:
    """English stop words from NLTK (downloaded automatically if missing)."""
    global _stop_words
    if _stop_words is None:
        try:
            words = set(stopwords.words("english"))
        except LookupError:
            nltk.download("stopwords", quiet=True)
            words = set(stopwords.words("english"))
        # Remove apostrophes so "don't" style entries match our tokens ("don", "t")
        words |= {w.replace("'", "") for w in words}
        words |= {"s", "t", "d", "ll", "m", "re", "ve"}
        _stop_words = words
    return _stop_words


def normalize_text(text: str) -> str:
    """Unicode-normalize, lowercase, and collapse whitespace."""
    text = unicodedata.normalize("NFKC", text or "")
    text = text.lower()
    return re.sub(r"\s+", " ", text).strip()


def tokenize(text: str) -> List[str]:
    """Split normalized text into alphanumeric tokens (punctuation is dropped)."""
    return TOKEN_PATTERN.findall(text)


def remove_stop_words(tokens: List[str], min_len: int = 2) -> List[str]:
    stop = get_stop_words()
    return [t for t in tokens if t not in stop and (len(t) >= min_len or t.isdigit())]


@lru_cache(maxsize=100000)
def stem_word(word: str) -> str:
    return _stemmer.stem(word)


@lru_cache(maxsize=100000)
def lemmatize_word(word: str) -> str:
    """Try verb form first (learning -> learn), then noun form (papers -> paper)."""
    try:
        verb = _lemmatizer.lemmatize(word, pos="v")
        return verb if verb != word else _lemmatizer.lemmatize(word, pos="n")
    except LookupError:
        nltk.download("wordnet", quiet=True)
        nltk.download("omw-1.4", quiet=True)
        verb = _lemmatizer.lemmatize(word, pos="v")
        return verb if verb != word else _lemmatizer.lemmatize(word, pos="n")


def preprocess(
    text: str,
    stem: bool = True,
    lemmatize: bool = False,
    remove_stopwords: bool = True,
) -> List[str]:
    """Full pipeline used for indexing and querying. Returns the final token list."""
    tokens = tokenize(normalize_text(text))
    if remove_stopwords:
        tokens = remove_stop_words(tokens)
    if lemmatize:
        tokens = [lemmatize_word(t) for t in tokens]
    if stem:
        tokens = [stem_word(t) for t in tokens]
    return tokens


def analyze(text: str) -> Dict:
    """Return every intermediate step (for the 'original vs processed' view)."""
    normalized = normalize_text(text)
    tokens = tokenize(normalized)
    no_stop = remove_stop_words(tokens)
    return {
        "original": text,
        "normalized": normalized,
        "tokens": tokens,
        "after_stopword_removal": no_stop,
        "stemmed": [stem_word(t) for t in no_stop],
        "lemmatized": [lemmatize_word(t) for t in no_stop],
        "final_index_terms": preprocess(text),
        "counts": {
            "tokens": len(tokens),
            "after_stopword_removal": len(no_stop),
            "unique_final_terms": len(set(preprocess(text))),
        },
    }


if __name__ == "__main__":
    import json

    sample = "Neural networks are learning better representations of Information Retrieval papers!"
    print(json.dumps(analyze(sample), indent=2))