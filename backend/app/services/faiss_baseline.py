import json
import os
from typing import List, Dict, Any

import faiss
import numpy as np

from app.config import settings
from app.services.embeddings import embed_dense

FAISS_DIR = os.path.join(settings.STORAGE_DIR, "faiss_index")
INDEX_PATH = os.path.join(FAISS_DIR, "baseline.index")
META_PATH = os.path.join(FAISS_DIR, "metadata.json")


def add_to_faiss_baseline(chunks: List[Dict[str, Any]]) -> None:
    """
    Append dense-only embeddings to the FAISS baseline index (Experiment E1).
    Not used in production retrieval; kept for baseline comparison.
    """
    if not chunks:
        return

    os.makedirs(FAISS_DIR, exist_ok=True)
    texts = [c["text"] for c in chunks]
    vectors = np.array(embed_dense(texts), dtype="float32")
    dim = vectors.shape[1]

    if os.path.exists(INDEX_PATH) and os.path.exists(META_PATH):
        index = faiss.read_index(INDEX_PATH)
        if index.d == dim:
            with open(META_PATH, "r", encoding="utf-8") as f:
                metadata = json.load(f)
        else:
            index = faiss.IndexFlatIP(dim)
            metadata = []
    else:
        index = faiss.IndexFlatIP(dim)
        metadata = []

    index.add(vectors)
    metadata.extend(chunks)

    faiss.write_index(index, INDEX_PATH)
    with open(META_PATH, "w", encoding="utf-8") as f:
        json.dump(metadata, f, ensure_ascii=False)


def remove_from_faiss_baseline(doc_id: str) -> None:
    if not (os.path.exists(INDEX_PATH) and os.path.exists(META_PATH)):
        return
    with open(META_PATH, "r", encoding="utf-8") as f:
        metadata = json.load(f)
    keep = [i for i, m in enumerate(metadata) if m.get("doc_id") != doc_id]
    if len(keep) == len(metadata):
        return
    index = faiss.read_index(INDEX_PATH)
    vecs = index.reconstruct_n(0, index.ntotal)
    new_index = faiss.IndexFlatIP(index.d)
    if keep:
        new_index.add(vecs[keep])
    faiss.write_index(new_index, INDEX_PATH)
    with open(META_PATH, "w", encoding="utf-8") as f:
        json.dump([metadata[i] for i in keep], f, ensure_ascii=False)        
