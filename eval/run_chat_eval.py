"""O3 / O9: run every golden question through /chat. Produces citation accuracy, p95 latency, cost,
and the answers + contexts that run_ragas.py scores. Run this BEFORE run_ragas.py."""
import argparse
import time

from common import Api, check, cited_gold, load, mean, p95, save


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=0, help="only the first N questions (smoke test)")
    ap.add_argument("--sleep", type=float, default=0.3, help="pause between calls (LLM rate limits)")
    args = ap.parse_args()

    api, golden = Api(), load("golden_qa.json")
    if args.limit:
        golden = golden[: args.limit]
    rows = []
    for g in golden:
        status, body, dt = api.chat(g["question"], top_k=5)
        ok = status == 200
        answer = body.get("answer", "") if ok else ""
        contexts = [c["snippet"] for c in body.get("citations", [])] if ok else []
        if not contexts:  # refusals carry no citations: use what retrieval produced so RAGAS still has contexts
            s_status, s_body, _ = api.search(g["question"], top_k=5)
            contexts = [h["snippet"] for h in s_body.get("hits", [])] if s_status == 200 else []
        rows.append({
            "id": g["id"], "mode": g["language_mode"], "question": g["question"], "ground_truth": g["ground_truth"],
            "answer": answer, "contexts": contexts, "status": status, "found": bool(body.get("found_in_docs")) if ok else False,
            "cite_ok": cited_gold(answer, g), "latency_s": dt,
            "cost_usd": float(body.get("metrics", {}).get("est_cost_usd", 0.0)) if ok else 0.0,
            "gold": [g["source_doc"], g["source_page"]],
        })
        print(f"{g['id']}  {status}  found={rows[-1]['found']}  cite_ok={rows[-1]['cite_ok']}  {dt:.1f}s")
        time.sleep(args.sleep)

    n = len(rows)
    answered = [r for r in rows if r["found"]]
    summary = {
        "n": n, "errors": sum(r["status"] != 200 for r in rows),
        "refusal_rate": 1 - len(answered) / n,
        "citation_accuracy": sum(r["cite_ok"] for r in rows) / n,
        "citation_accuracy_answered_only": (sum(r["cite_ok"] for r in answered) / len(answered)) if answered else float("nan"),
        "chat_p95_s": p95([r["latency_s"] for r in rows]),
        "chat_cost_usd": mean([r["cost_usd"] for r in rows]),
    }
    print("\nChat evaluation:", {k: round(v, 3) if isinstance(v, float) else v for k, v in summary.items()})
    check("citation_accuracy", summary["citation_accuracy"])
    check("chat_p95_s", summary["chat_p95_s"])
    check("chat_cost_usd", summary["chat_cost_usd"])
    save("chat_eval.json", {"summary": summary, "rows": rows})


if __name__ == "__main__":
    main()
