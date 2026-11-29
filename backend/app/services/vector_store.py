import uuid
from typing import List, Optional, Dict, Any

from qdrant_client import QdrantClient
from qdrant_client.models import (
    Distance,
    VectorParams,
    SparseVectorParams,
    SparseVector,
    PointStruct,
    Filter,
    FieldCondition,
    MatchValue,
    Prefetch,
    FusionQuery,
    Fusion,
)

from app.config import settings
from app.services.embeddings import embed_dense, embed_sparse_bm25

DENSE_DIM = 1024  # BAAI/bge-m3 output dimension


def get_qdrant_client() -> QdrantClient:
    return QdrantClient(url=settings.QDRANT_URL)


def ensure_collection(client: QdrantClient) -> None:
    """Create the single shared Qdrant collection if it does not exist."""
    collections = [c.name for c in client.get_collections().collections]
    if settings.QDRANT_COLLECTION in collections:
        return

    client.create_collection(
        collection_name=settings.QDRANT_COLLECTION,
        vectors_config={
            "dense": VectorParams(size=DENSE_DIM, distance=Distance.COSINE),
        },
        sparse_vectors_config={
            "sparse": SparseVectorParams(),
        },
    )


def upsert_chunks(chunks: List[Dict[str, Any]]) -> int:
    """
    Embed and upsert chunks into Qdrant.
    Each chunk dict must have: tenant_id, doc_id, filename, page, text.
    """
    if not chunks:
        return 0

    client = get_qdrant_client()
    ensure_collection(client)

    texts = [c["text"] for c in chunks]
    dense_vecs = embed_dense(texts)

    points = []
    for chunk, d_vec in zip(chunks, dense_vecs):
        s_indices, s_values = embed_sparse_bm25(chunk["text"])
        points.append(
            PointStruct(
                id=str(uuid.uuid4()),
                vector={
                    "dense": d_vec,
                    "sparse": SparseVector(indices=s_indices, values=s_values),
                },
                payload={
                    "tenant_id": chunk["tenant_id"],
                    "doc_id": chunk["doc_id"],
                    "filename": chunk["filename"],
                    "page": chunk["page"],
                    "text": chunk["text"],
                },
            )
        )

    client.upsert(collection_name=settings.QDRANT_COLLECTION, points=points)
    return len(points)


def hybrid_search(
    query: str,
    tenant_id: str,
    doc_id: Optional[str] = None,
    top_k: int = 5,
) -> List[Dict[str, Any]]:
    """
    Single shared tenant-filtered hybrid search (Dense + Sparse + RRF fusion).
    All features (Search, Chat, Summarize, Quiz) must call this function.
    """
    client = get_qdrant_client()
    ensure_collection(client)

    q_dense = embed_dense([query])[0]
    s_indices, s_values = embed_sparse_bm25(query)

    must_filters = [
        FieldCondition(key="tenant_id", match=MatchValue(value=tenant_id))
    ]
    if doc_id:
        must_filters.append(
            FieldCondition(key="doc_id", match=MatchValue(value=doc_id))
        )
    q_filter = Filter(must=must_filters)

    prefetch_list = [
        Prefetch(query=q_dense, using="dense", filter=q_filter, limit=top_k * 3),
    ]
    if s_indices:
        prefetch_list.append(
            Prefetch(
                query=SparseVector(indices=s_indices, values=s_values),
                using="sparse",
                filter=q_filter,
                limit=top_k * 3,
            )
        )

    results = client.query_points(
        collection_name=settings.QDRANT_COLLECTION,
        prefetch=prefetch_list,
        query=FusionQuery(fusion=Fusion.RRF),
        limit=top_k,
        with_payload=True,
    )

    hits = []
    for pt in results.points:
        payload = pt.payload or {}
        hits.append(
            {
                "doc_id": payload.get("doc_id", ""),
                "filename": payload.get("filename", ""),
                "page": int(payload.get("page", 0)),
                "snippet": payload.get("text", ""),
                "score": float(pt.score),
            }
        )
    return hits
