import uuid
from typing import List, Optional, Dict, Any
from qdrant_client.models import Modifier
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
    Range,
    Prefetch,
    FusionQuery,
    Fusion,
    MatchAny,
    FilterSelector
)

from app.config import settings
from app.services.embeddings import embed_dense, embed_sparse_bm25, get_dense_dim


def get_qdrant_client() -> QdrantClient:
    return QdrantClient(url=settings.QDRANT_URL)


def ensure_collection(client: QdrantClient) -> None:
    """Create the single shared Qdrant collection (or recreate if embedding dim changed)."""
    dim = get_dense_dim()
    collections = [c.name for c in client.get_collections().collections]
    if settings.QDRANT_COLLECTION in collections:
        info = client.get_collection(settings.QDRANT_COLLECTION)
        dense_cfg = info.config.params.vectors
        existing_size = dense_cfg["dense"].size if isinstance(dense_cfg, dict) and "dense" in dense_cfg else None
        if existing_size == dim:
            return
        client.delete_collection(settings.QDRANT_COLLECTION)

    client.create_collection(
        collection_name=settings.QDRANT_COLLECTION,
        vectors_config={
            "dense": VectorParams(size=dim, distance=Distance.COSINE),
        },
        sparse_vectors_config={
            "sparse": SparseVectorParams(modifier=Modifier.IDF), 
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
    min_score: Optional[float] = None,
    doc_ids: Optional[List[str]] = None,
) -> List[Dict[str, Any]]:
    """
    Single shared tenant-filtered hybrid search (Dense + Sparse + RRF fusion).
    All features (Search, Chat, Summarize, Quiz) must call this function.
    """
    client = get_qdrant_client()
    ensure_collection(client)

    q_dense = embed_dense([query])[0]
    s_indices, s_values = embed_sparse_bm25(query)

    must_filters = [FieldCondition(key="tenant_id", match=MatchValue(value=tenant_id))]
    if doc_ids is not None:
        if not doc_ids:
            return []            # user owns nothing, so nothing to search
        must_filters.append(FieldCondition(key="doc_id", match=MatchAny(any=doc_ids)))
    if doc_id:
        must_filters.append(FieldCondition(key="doc_id", match=MatchValue(value=doc_id)))
        q_filter = Filter(must=must_filters)
    top_dense = client.query_points(
        collection_name=settings.QDRANT_COLLECTION,
        query=q_dense, using="dense",
        query_filter=q_filter, limit=1, with_payload=False,
    ).points

    threshold = settings.MIN_DENSE_SCORE if min_score is None else min_score
    if not top_dense or top_dense[0].score < threshold:
        return []
    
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

    


def get_document_chunks(
    tenant_id: str,
    doc_id: str,
    page_start: Optional[int] = None,
    page_end: Optional[int] = None,
    limit: int = 200,
) -> List[Dict[str, Any]]:
    """
    Fetch chunks for a specific document (and optional page range) from Qdrant,
    always filtered by tenant_id and sorted by page number.
    """
    client = get_qdrant_client()
    ensure_collection(client)

    must_filters = [
        FieldCondition(key="tenant_id", match=MatchValue(value=tenant_id)),
        FieldCondition(key="doc_id", match=MatchValue(value=doc_id)),
    ]
    if page_start is not None or page_end is not None:
        must_filters.append(
            FieldCondition(
                key="page",
                range=Range(gte=page_start, lte=page_end),
            )
        )

    points, _ = client.scroll(
        collection_name=settings.QDRANT_COLLECTION,
        scroll_filter=Filter(must=must_filters),
        limit=limit,
        with_payload=True,
        with_vectors=False,
    )

    chunks = []
    for pt in points:
        payload = pt.payload or {}
        chunks.append(
            {
                "doc_id": payload.get("doc_id", ""),
                "filename": payload.get("filename", ""),
                "page": int(payload.get("page", 0)),
                "text": payload.get("text", ""),
            }
        )
    chunks.sort(key=lambda c: c["page"])
    return chunks


def delete_document_vectors(tenant_id: str, doc_id: str) -> None:
    client = get_qdrant_client()
    ensure_collection(client)
    client.delete(
        collection_name=settings.QDRANT_COLLECTION,
        points_selector=FilterSelector(filter=Filter(must=[
            FieldCondition(key="tenant_id", match=MatchValue(value=tenant_id)),
            FieldCondition(key="doc_id", match=MatchValue(value=doc_id)),
        ])),
    )
