"""O2 / O4: Hit@5, MRR@5, Arabic-vs-English gap and search latency, measured through the real /search API."""
from common import (Api, check, gold_rank, is_cross_lang, load, p95, question_lang,
                    retrieval_summary, save)


def main():
    api, golden = Api(), load("golden_qa.json")
    rows, lat = [], []
    for g in golden:
        status, body, dt = api.search(g["question"], top_k=5)
        hits = body.get("hits", []) if status == 200 else []
        lat.append(dt)
        rows.append({"id": g["id"], "mode": g["language_mode"], "status": status, "rank": gold_rank(hits, g),
                     "gold": [g["source_doc"], g["source_page"]], "top5": [[h["filename"], h["page"]] for h in hits]})

    def part(pred):
        return retrieval_summary([r["rank"] for r, g in zip(rows, golden) if pred(g)])

    summary = {
        "overall": part(lambda g: True),
        "EN_questions": part(lambda g: question_lang(g["language_mode"]) == "EN"),
        "AR_questions": part(lambda g: question_lang(g["language_mode"]) == "AR"),
        "same_language": part(lambda g: not is_cross_lang(g["language_mode"])),
        "cross_language": part(lambda g: is_cross_lang(g["language_mode"])),
    }
    gap = max(0.0, (summary["EN_questions"]["hit@5"] - summary["AR_questions"]["hit@5"]) * 100)
    errors = sum(r["status"] != 200 for r in rows)

    print(f"\nRetrieval over {len(golden)} golden questions ({errors} request errors)")
    for name, s in summary.items():
        print(f"  {name:<15} n={s['n']:<3} hit@1={s['hit@1']:.3f}  hit@5={s['hit@5']:.3f}  mrr@5={s['mrr@5']:.3f}")
    print()
    check("hit@5", summary["overall"]["hit@5"])
    check("mrr@5", summary["overall"]["mrr@5"])
    check("arabic_gap_pts", gap)
    check("search_p95_s", p95(lat))
    save("retrieval.json", {"summary": summary, "arabic_gap_pts": gap, "latency_p95_s": p95(lat), "rows": rows})
    print("Misses to inspect:", [r["id"] for r in rows if not r["rank"]])


if __name__ == "__main__":
    main()
