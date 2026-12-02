"""The Day 1 and Day 3 measurement tools run offline and back the choices the assistant makes."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))

import search_eval  # noqa: E402


def test_search_eval_backs_section_chunks_and_hybrid_search():
    rows = search_eval.run()
    pick = {(r["chunking"], r["method"], r["lang"]): r for r in rows}
    hybrid = pick[("Section", "Hybrid (BM25 + vectors, RRF)", "all")]
    assert hybrid["n"] == 30 and hybrid["hit@4"] >= 0.9 and hybrid["mrr"] >= 0.9
    fixed = pick[("Fixed 300/50", "Hybrid (BM25 + vectors, RRF)", "all")]
    assert hybrid["mrr"] > fixed["mrr"]  # section chunks beat fixed windows, which is why the assistant uses them
    assert {r["method"] for r in rows} >= {"FTS5 (SQLite)", "BM25", "Vectors (char n-grams)"}
    assert {r["lang"] for r in rows} == {"all", "en", "ar"}


def test_search_eval_report_names_the_metrics():
    text = search_eval.report(search_eval.run())
    assert "hit@1" in text and "MRR" in text and "By language" in text


def test_walkthrough_notebook_is_saved_with_outputs_and_no_errors():
    import json

    nb = json.loads((Path(__file__).resolve().parents[1] / "moeen_walkthrough.ipynb").read_text(encoding="utf-8"))
    code = [c for c in nb["cells"] if c["cell_type"] == "code"]
    outs = [o for c in code for o in c.get("outputs", [])]
    assert code and all(o["output_type"] != "error" for o in outs)
    assert sum("image/png" in o.get("data", {}) for o in outs) >= 5
