"""O8: RAGAS faithfulness / answer relevancy / context precision / context recall on the answers saved by
run_chat_eval.py, then writes an EvaluationRun row for the admin dashboard.

Needs (pin these in backend/requirements.txt):  ragas==0.4.4  langchain-openai  datasets
The LLM judge is your configured LLM_MODEL (Groq gpt-oss-120b by default); embeddings are your local BGE-M3.
"""
import argparse

from common import check, load_result, save, save_evaluation_run

ALL = ("faithfulness", "answer_relevancy", "context_precision", "context_recall")


def compute_ragas(rows, which=ALL):
    """rows need: question, answer, contexts (list[str]), ground_truth. Returns ({metric: mean}, dataframe)."""
    from langchain_core.embeddings import Embeddings
    from langchain_openai import ChatOpenAI
    from ragas import EvaluationDataset, evaluate
    from ragas.embeddings import LangchainEmbeddingsWrapper
    from ragas.llms import LangchainLLMWrapper
    from ragas.metrics import (Faithfulness, LLMContextPrecisionWithReference, LLMContextRecall,
                               ResponseRelevancy)
    from ragas.run_config import RunConfig

    from app.config import settings
    from app.services.embeddings import embed_dense

    class BGE(Embeddings):  # reuse the production embedding model instead of calling OpenAI embeddings
        def embed_documents(self, texts):
            return embed_dense(texts)

        def embed_query(self, text):
            return embed_dense([text])[0]

    llm = LangchainLLMWrapper(ChatOpenAI(model=settings.LLM_MODEL, api_key=settings.LLM_API_KEY,
                                         base_url=settings.LLM_BASE_URL, temperature=0, max_tokens=2000))
    # strictness=1: Groq-style endpoints reject n>1 completions, which the default (3) needs.
    factory = {"faithfulness": Faithfulness, "answer_relevancy": lambda: ResponseRelevancy(strictness=1),
               "context_precision": LLMContextPrecisionWithReference, "context_recall": LLMContextRecall}
    ds = EvaluationDataset.from_list([
        {"user_input": r["question"], "response": r["answer"], "retrieved_contexts": r["contexts"],
         "reference": r["ground_truth"]} for r in rows])
    result = evaluate(ds, metrics=[factory[m]() for m in which], llm=llm,
                      embeddings=LangchainEmbeddingsWrapper(BGE()),
                      run_config=RunConfig(timeout=240, max_workers=4), raise_exceptions=False)
    df = result.to_pandas()
    scores = {}
    for col in df.columns:
        key = ("faithfulness" if "faithful" in col else "answer_relevancy" if "relevan" in col
               else "context_precision" if "precision" in col else "context_recall" if "recall" in col else None)
        if key:  # failed judge calls come back as NaN and are skipped in the mean
            scores[key] = float(df[col].mean(skipna=True))
            scores[f"{key}_failed"] = int(df[col].isna().sum())
    return scores, df


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-db", action="store_true", help="do not write an EvaluationRun row")
    args = ap.parse_args()

    data = load_result("chat_eval.json")
    if not data:
        raise SystemExit("Run run_chat_eval.py first.")
    rows = [r for r in data["rows"] if r["answer"]]
    print(f"Scoring {len(rows)} answers with RAGAS (this makes several LLM calls per answer)...")
    scores, df = compute_ragas(rows)

    print()
    for m in ALL:
        if m in scores:
            check(m, scores[m])
    from app.config import settings
    metrics = {**scores, "n": len(rows), "judge_model": settings.LLM_MODEL, "source": "chat_eval.json"}
    save("ragas.json", {"scores": metrics, "per_item": df.drop(columns=["retrieved_contexts"], errors="ignore")
                        .to_dict("records")})
    if not args.no_db:
        save_evaluation_run(metrics)


if __name__ == "__main__":
    main()
