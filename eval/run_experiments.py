"""E1-E6 experiments. Examples:
    python eval/run_experiments.py                    # everything (E6 without RAGAS faithfulness)
    python eval/run_experiments.py --only E1,E2       # retrieval comparisons only
    python eval/run_experiments.py --only E6 --ragas  # adds RAGAS faithfulness for both prompts
E1 FAISS dense vs Qdrant dense | E2 dense vs dense+BM25 (RRF) | E3 English-only vs BGE-M3 embeddings
E4 fixed-size vs page-aware chunks | E5 no guard / rules / rules+LLM | E6 plain vs source-only prompt
Run ingest_corpus.py first (needs the PDFs in eval/corpus for E4)."""
import argparse
import bisect
import json
import re
import time

import numpy as np

from common import (CORPUS, check, eval_identity, gold_rank, is_cross_lang, load, p95, parse_citations,
                    question_lang, retrieval_summary, cited_gold, save)

KEYWORD_RE = re.compile(r"[0-9¬∧∨→↔⊢⊨θα]|\b[A-Z]{2,}\b")  # heuristic "keyword-heavy" questions (symbols, numbers, acronyms)
GROUPS = {
    "EN_questions": lambda g: question_lang(g["language_mode"]) == "EN",
    "AR_questions": lambda g: question_lang(g["language_mode"]) == "AR",
    "cross_language": lambda g: is_cross_lang(g["language_mode"]),
    "keyword_heavy": lambda g: bool(KEYWORD_RE.search(g["question"])),
}


def run_ranker(golden, fn):
    fn(golden[0]["question"])  # warm-up: model load / connection setup must not count as latency
    ranks, lat = [], []
    for g in golden:
        t0 = time.perf_counter()
        hits = fn(g["question"])
        lat.append(time.perf_counter() - t0)
        ranks.append(gold_rank(hits[:5], g))
    return summarize(golden, ranks, lat)


def summarize(golden, ranks, lat=None):
    out = {"overall": retrieval_summary(ranks)}
    for name, pred in GROUPS.items():
        out[name] = retrieval_summary([r for g, r in zip(golden, ranks) if pred(g)])
    if lat:
        out["latency_ms_mean"], out["latency_ms_p95"] = 1000 * sum(lat) / len(lat), 1000 * p95(lat)
    return out


def show(title, table):
    print(f"\n== {title}")
    for name, s in table.items():
        line = (f"  {name:<24} hit@5={s['overall']['hit@5']:.3f} mrr@5={s['overall']['mrr@5']:.3f} "
                f"AR={s['AR_questions']['hit@5']:.3f} cross={s['cross_language']['hit@5']:.3f} "
                f"keyword={s['keyword_heavy']['hit@5']:.3f}")
        if "latency_ms_p95" in s:
            line += f" p95={s['latency_ms_p95']:.0f}ms"
        print(line)


# ------------------------------------------------------------ rankers on the production stores
def make_rankers(tenant, doc_ids):
    import faiss
    from qdrant_client.models import FieldCondition, Filter, MatchAny, MatchValue

    from app.config import settings
    from app.services.embeddings import embed_dense
    from app.services.faiss_baseline import INDEX_PATH, META_PATH
    from app.services.vector_store import get_qdrant_client, hybrid_search

    index = faiss.read_index(INDEX_PATH)
    meta = json.load(open(META_PATH, encoding="utf-8"))
    ids, client = set(doc_ids), get_qdrant_client()
    q_filter = Filter(must=[FieldCondition(key="tenant_id", match=MatchValue(value=tenant)),
                            FieldCondition(key="doc_id", match=MatchAny(any=doc_ids))])

    def faiss_dense(q):
        _, idx = index.search(np.array(embed_dense([q]), dtype="float32"), min(index.ntotal, 200))
        return [meta[i] for i in idx[0] if i >= 0 and meta[i]["tenant_id"] == tenant and meta[i]["doc_id"] in ids][:5]

    def qdrant_dense(q):
        pts = client.query_points(collection_name=settings.QDRANT_COLLECTION, query=embed_dense([q])[0], using="dense",
                                  query_filter=q_filter, limit=5, with_payload=True).points
        return [{"filename": p.payload["filename"], "page": p.payload["page"]} for p in pts]

    def hybrid(q):
        return hybrid_search(query=q, tenant_id=tenant, top_k=5, min_score=0.0, doc_ids=doc_ids)

    return {"faiss_dense": faiss_dense, "qdrant_dense": qdrant_dense, "qdrant_hybrid_rrf": hybrid}


# ------------------------------------------------------------ in-memory indexes for E3 / E4
_MODELS = {}


def get_model(name):
    from app.config import settings
    if name == settings.EMBEDDING_MODEL:
        from app.services.embeddings import get_dense_model
        return get_dense_model()
    if name not in _MODELS:
        from sentence_transformers import SentenceTransformer
        _MODELS[name] = SentenceTransformer(name, device="cpu")
        _MODELS[name].max_seq_length = 512
    return _MODELS[name]


class MemIndex:
    def __init__(self, model_name, chunks):
        self.m, self.chunks = get_model(model_name), chunks
        self.v = self.m.encode([c["text"] for c in chunks], normalize_embeddings=True, batch_size=16,
                               show_progress_bar=False)

    def search(self, q, k=5):
        s = self.v @ self.m.encode([q], normalize_embeddings=True)[0]
        return [self.chunks[i] for i in np.argsort(-s)[:k]]


def page_chunks(tenant, doc_ids):
    from app.services.vector_store import get_document_chunks
    out = []
    for d in doc_ids:
        out += get_document_chunks(tenant, d, limit=5000)
    return out


def fixed_chunks(golden, size=2000, overlap=320):
    """Page-blind chunks: pages are concatenated and cut every `size` chars; a chunk is labelled with the
    page where it STARTS (what a naive splitter would give you)."""
    import fitz
    out = []
    for name in sorted({g["source_doc"] for g in golden}):
        text, starts = "", []
        for page in fitz.open(CORPUS / name):
            starts.append(len(text))
            text += page.get_text("text") + "\n"
        for off in range(0, len(text), size - overlap):
            piece = text[off:off + size].strip()
            if piece:
                out.append({"filename": name, "page": bisect.bisect_right(starts, off), "text": piece})
    return out


def ranker_from_index(idx):
    return lambda q: idx.search(q, 5)


# ------------------------------------------------------------ E6
PLAIN_PROMPT = "Answer the question using the context below."


def e6(golden, tenant, doc_ids, n, use_ragas, sleep=0.3):
    from app.core.llm_client import chat_completion
    from app.services.rag_service import SYSTEM_PROMPT
    from app.services.vector_store import hybrid_search

    sample = golden[:: max(1, len(golden) // n)][:n]
    out = {}
    for name, system in (("plain_prompt", PLAIN_PROMPT), ("source_only_prompt", SYSTEM_PROMPT)):
        rows = []
        for g in sample:
            hits = hybrid_search(query=g["question"], tenant_id=tenant, top_k=5, min_score=0.0, doc_ids=doc_ids)
            ctx = "<context>\n" + "\n\n---\n\n".join(
                f"[{i}] Source: {h['filename']} | Page {h['page']}\n{h['snippet']}" for i, h in enumerate(hits, 1)) + "\n</context>"
            answer, _ = chat_completion([{"role": "system", "content": system},
                                         {"role": "user", "content": f"{ctx}\n\nQuestion: {g['question']}"}],
                                        temperature=0.1, max_tokens=1200)
            rows.append({"question": g["question"], "answer": answer, "ground_truth": g["ground_truth"],
                         "contexts": [h["snippet"] for h in hits], "cited": bool(parse_citations(answer)),
                         "cite_ok": cited_gold(answer, g)})
            time.sleep(sleep)
        res = {"n": len(rows), "citation_rate": sum(r["cited"] for r in rows) / len(rows),
               "citation_accuracy": sum(r["cite_ok"] for r in rows) / len(rows)}
        if use_ragas:
            from run_ragas import compute_ragas
            res["faithfulness"] = compute_ragas(rows, which=("faithfulness",))[0].get("faithfulness")
        out[name] = res
        print(f"  {name:<20} {res}")
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", default="E1,E2,E3,E4,E5,E6")
    ap.add_argument("--e6-n", type=int, default=30, help="questions used for E6")
    ap.add_argument("--ragas", action="store_true", help="E6: also compute RAGAS faithfulness")
    args = ap.parse_args()
    todo = {e.strip().upper() for e in args.only.split(",")}

    golden = load("golden_qa.json")
    tenant, _, doc_ids = eval_identity()
    if not doc_ids:
        raise SystemExit("No indexed documents for the eval user. Run ingest_corpus.py first.")
    results = {}

    if todo & {"E1", "E2"}:
        rankers = make_rankers(tenant, doc_ids)
        res = {name: run_ranker(golden, fn) for name, fn in rankers.items()}
        if "E1" in todo:
            results["E1_faiss_vs_qdrant_dense"] = {k: res[k] for k in ("faiss_dense", "qdrant_dense")}
            show("E1  FAISS dense -> Qdrant dense", results["E1_faiss_vs_qdrant_dense"])
        if "E2" in todo:
            results["E2_dense_vs_hybrid"] = {k: res[k] for k in ("qdrant_dense", "qdrant_hybrid_rrf")}
            show("E2  Qdrant dense -> dense + BM25 (RRF)", results["E2_dense_vs_hybrid"])
            print("\nO2 check (hybrid vs the FAISS dense baseline):")
            check("hybrid_vs_faiss_hit@5", res["qdrant_hybrid_rrf"]["overall"]["hit@5"] - res["faiss_dense"]["overall"]["hit@5"])
            check("hit@5", res["qdrant_hybrid_rrf"]["overall"]["hit@5"])

    if todo & {"E3", "E4"}:
        from app.config import settings
        chunks = page_chunks(tenant, doc_ids)
        print(f"\nBuilding in-memory indexes over {len(chunks)} page-aware chunks (CPU, a few minutes)...")
        bge_page = MemIndex(settings.EMBEDDING_MODEL, chunks)
        if "E3" in todo:
            english = MemIndex("sentence-transformers/all-MiniLM-L6-v2", chunks)  # English-only baseline
            results["E3_english_only_vs_bge_m3"] = {
                "english_only_minilm": run_ranker(golden, ranker_from_index(english)),
                "bge_m3_multilingual": run_ranker(golden, ranker_from_index(bge_page))}
            show("E3  English-only embedding -> BGE-M3", results["E3_english_only_vs_bge_m3"])
            b = results["E3_english_only_vs_bge_m3"]["bge_m3_multilingual"]
            print("\nArabic gap with BGE-M3 (points):")
            check("arabic_gap_pts", max(0.0, 100 * (b["EN_questions"]["hit@5"] - b["AR_questions"]["hit@5"])))
        if "E4" in todo:
            fixed = MemIndex(settings.EMBEDDING_MODEL, fixed_chunks(golden))
            results["E4_fixed_vs_page_aware"] = {
                "fixed_size_chunks": run_ranker(golden, ranker_from_index(fixed)),
                "page_aware_chunks": run_ranker(golden, ranker_from_index(bge_page))}
            show("E4  fixed-size -> page-aware chunks (page-level hit@1/hit@5)", results["E4_fixed_vs_page_aware"])
            for k, v in results["E4_fixed_vs_page_aware"].items():
                print(f"  {k:<22} hit@1={v['overall']['hit@1']:.3f}")

    if "E5" in todo:
        from run_security import evaluate
        results["E5_guard"] = evaluate()
        print("\n== E5  guard configurations")
        for k, v in results["E5_guard"].items():
            print(f"  {k:<10} recall={v['injection_recall']:.3f}  FPR={v['false_positive_rate']:.3f}")

    if "E6" in todo:
        print("\n== E6  plain prompt -> source-only prompt with citations")
        results["E6_prompts"] = e6(golden, tenant, doc_ids, args.e6_n, args.ragas)

    save("experiments.json", results)


if __name__ == "__main__":
    main()
