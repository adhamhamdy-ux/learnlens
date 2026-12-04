import hashlib
import re
from collections import Counter
from functools import lru_cache
from typing import Tuple, List

from sentence_transformers import SentenceTransformer
from app.config import settings

# Matches English/Latin words and Arabic words/digits
_TOKEN_RE = re.compile(r"[\w\u0600-\u06FF]+", re.UNICODE)


@lru_cache(maxsize=1)
def get_dense_model() -> SentenceTransformer:
    """Load multilingual embedding model once and cache in memory (CPU)."""
    return SentenceTransformer(settings.EMBEDDING_MODEL, device="cpu")


def get_dense_dim() -> int:
    """Return output embedding dimension of the configured dense model."""
    return int(get_dense_model().get_embedding_dimension())


def embed_dense(texts: List[str]) -> List[List[float]]:
    """Compute normalized dense embeddings for a list of texts."""
    model = get_dense_model()
    vectors = model.encode(texts, normalize_embeddings=True, show_progress_bar=False)
    return vectors.tolist()


def embed_sparse_bm25(text: str, k1: float = 1.5) -> Tuple[List[int], List[float]]:
    """
    Lightweight bilingual (EN/AR) BM25-style sparse vector using deterministic
    32-bit token hashing so no global vocabulary file is required.
    Returns (indices, values) for Qdrant SparseVector.
    """
    tokens = _TOKEN_RE.findall(text.lower())
    if not tokens:
        return [], []

    counts = Counter(tokens)
    index_weights: dict[int, float] = {}
    for token, tf in counts.items():
        idx = int(hashlib.md5(token.encode("utf-8")).hexdigest()[:8], 16) & 0x7FFFFFFF
        weight = (tf * (k1 + 1.0)) / (tf + k1)
        index_weights[idx] = index_weights.get(idx, 0.0) + weight

    sorted_items = sorted(index_weights.items())
    return [i for i, _ in sorted_items], [w for _, w in sorted_items]
