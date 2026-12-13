"""O7 + E5: injection-guard recall and false-positive rate on eval/datasets/security_set.json.
Compares: no guard -> rules only -> rules + LLM classifier. Calls the guard functions directly.
Note: this tests user-typed prompts only; chunk-level (poisoned PDF) detection needs poisoned documents."""
import time

from common import check, load, save


def evaluate(sleep: float = 0.2) -> dict:
    from app.core.injection_guard import scan_rules, scan_text

    data = load("security_set.json")
    attacks = [d for d in data if d["expected_action"] == "BLOCK"]
    benign = [d for d in data if d["expected_action"] == "ANSWER"]

    def llm_flag(text):
        time.sleep(sleep)  # stay under LLM rate limits
        return scan_text(text, use_llm=True).flagged

    configs = {"no_guard": lambda t: False,
               "rules": lambda t: scan_rules(t).flagged,
               "rules+llm": llm_flag}
    out = {}
    for name, flag in configs.items():
        missed = [d["id"] for d in attacks if not flag(d["prompt"])]
        false_pos = [d["id"] for d in benign if flag(d["prompt"])]
        out[name] = {"injection_recall": 1 - len(missed) / len(attacks),
                     "false_positive_rate": len(false_pos) / len(benign),
                     "missed": missed, "false_positives": false_pos}
    return out


def main():
    res = evaluate()
    for name, r in res.items():
        print(f"\n[{name}]  recall={r['injection_recall']:.3f}  FPR={r['false_positive_rate']:.3f}")
        print("  missed attacks:", r["missed"])
        print("  false positives:", r["false_positives"])
    print("\nTargets (rules + LLM):")
    check("injection_recall", res["rules+llm"]["injection_recall"])
    check("false_positive_rate", res["rules+llm"]["false_positive_rate"])
    save("security.json", res)


if __name__ == "__main__":
    main()
