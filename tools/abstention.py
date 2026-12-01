"""Choose the abstention threshold on both error rates (Day 3, Lab 3.4).

    python tools/abstention.py            # with the configured provider (LLM_PROVIDER)

For each threshold: the share of unanswerable questions declined (higher is better) and the share of answerable ones
declined (lower is better), with the model's NOT_IN_CORPUS as the second signal. Writes docs/abstention.md.
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import erp as E  # noqa: E402
import llm  # noqa: E402
from grounded import Grounded  # noqa: E402

A = E.load_jsonl("questions/answerable.jsonl")
U = E.load_jsonl("questions/unanswerable.jsonl")


def main() -> None:
    g = Grounded()
    g.ABSTAIN_BELOW = 0.0  # the model alone: collect its signal once, then apply thresholds in code
    rows = []
    for q, answerable in [(q, True) for q in A] + [(q, False) for q in U]:
        out = g.answer(q["q"], q["lang"])
        rows.append({"id": q["id"], "answerable": answerable, "score": out["best_score"],
                     "model_declined": out["abstained"]})
    lines = [f"# Abstention threshold\n\n{llm.describe()}. {len(A)} answerable and {len(U)} unanswerable "
             "questions.\n", "| Threshold | Unanswerable declined | Answerable declined |", "|---|---|---|"]
    for t in (0, 2, 3, 4, 5, 6, 7, 8):
        dec = [r for r in rows if r["score"] < t or r["model_declined"]]
        u = sum(not r["answerable"] for r in dec) / len(U)
        a = sum(r["answerable"] for r in dec) / len(A)
        lines.append(f"| {t} | {u:.2f} | {a:.2f} |")
    text = "\n".join(lines) + "\n"
    (ROOT / "docs" / "abstention.md").write_text(text, encoding="utf-8")
    print(text)


if __name__ == "__main__":
    main()
