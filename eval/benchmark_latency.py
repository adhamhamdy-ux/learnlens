"""O9: p95 latency (search, chat), 50-page ingestion time and average chat cost.
Search/chat numbers come from run_retrieval.py / run_chat_eval.py; ingestion is measured here by uploading a
temporary 50-page PDF cut from the largest corpus file (then deleting it)."""
import tempfile
import time
from pathlib import Path

from common import CORPUS, Api, check, load_result, save


def ingestion_probe(api: Api):
    import fitz

    pdfs = sorted(CORPUS.glob("*.pdf"), key=lambda p: len(fitz.open(p)), reverse=True)
    if not pdfs:
        print("No PDFs in eval/corpus, skipping ingestion probe.")
        return None
    src = fitz.open(pdfs[0])
    pages = min(50, len(src))
    probe = fitz.open()
    probe.insert_pdf(src, from_page=0, to_page=pages - 1)
    tmp = Path(tempfile.gettempdir()) / "latency_probe_50p.pdf"
    probe.save(tmp)
    status, body, dt = api.upload(tmp)
    if status == 200:
        api.delete(body["id"])
    tmp.unlink(missing_ok=True)
    print(f"Ingestion probe: {pages} pages from {pdfs[0].name} -> status {status}, {dt:.1f}s")
    return dt if status == 200 and pages >= 50 else None


def main():
    api = Api()
    out = {}
    retrieval, chat = load_result("retrieval.json"), load_result("chat_eval.json")
    if retrieval:
        out["search_p95_s"] = retrieval["latency_p95_s"]
    if chat:
        out["chat_p95_s"] = chat["summary"]["chat_p95_s"]
        out["chat_cost_usd"] = chat["summary"]["chat_cost_usd"]
    ingest = ingestion_probe(api)
    if ingest is not None:
        out["ingest_50p_s"] = ingest
    print()
    for name, value in out.items():
        check(name, value)
    save("latency.json", out)
    print("\nNote: est_cost_usd uses hardcoded GPT-4o-mini prices in llm_client.py and counts only the answer call "
          "(not the router call), so update the prices to your real model before quoting cost.")


if __name__ == "__main__":
    main()
