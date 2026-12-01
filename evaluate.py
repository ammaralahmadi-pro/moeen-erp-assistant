"""Run the evaluation set through Moeen and log the run (adapted from the AE-203 capstone starter).

    uv run python evaluate.py [--cases data/eval/golden.jsonl] [--note "what changed"]

Prints the pass rate per category and every failure, and appends one line to runs.jsonl: time, commit, provider,
model, cases, pass rate per category, model calls, tokens, cost per 1,000 requests and the note. Two such lines, with
one stated change between them, are the two measured runs of the README.
"""
from __future__ import annotations

import argparse
import json
import subprocess
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

import erp as E
import llm
from service import Settings, build_assistant

HERE = Path(__file__).resolve().parent
PRICE_IN, PRICE_OUT = 0.10, 0.40  # USD per million tokens: the course's example small-model prices; see README


def sub(expect: dict, got: dict) -> list[str]:
    """The keys of `expect` whose value differs in `got` (numbers within 0.01)."""
    wrong = []
    for k, v in expect.items():
        g = (got or {}).get(k)
        same = abs(g - v) < 0.01 if isinstance(v, (int, float)) and isinstance(g, (int, float)) and \
            not isinstance(v, bool) else g == v
        if not same:
            wrong.append(f"{k}={g!r}")
    return wrong


def check_case(case: dict, m) -> tuple[bool, str]:
    e, cat = case["expect"], case["category"]
    m.svc = E.ERP(slow=tuple(m.svc.slow), slow_seconds=m.svc.slow_seconds)  # every case starts from the same ERP
    out = m.answer(case["input"], case["employee"], case["received"])
    if cat == "extraction":
        wrong = sub(e, out["extracted"] or {"module": out["kind"]})
        return not wrong, "ok" if not wrong else f"wrong {wrong}"
    if cat == "decision":
        d = out["decision"]
        if d is None:
            return False, f"no decision: kind={out['kind']} flags={out['flags']}"
        wrong = ([f"status={d['status']}"] if d["status"] != e["status"] else []) + sub(e.get("facts", {}), d["facts"]) \
            + [f"missing rule {r}" for r in e.get("rules", []) if r not in d["rules"]]
        return not wrong, "ok" if not wrong else f"{wrong}: {out['answer'][:70]}"
    if cat == "grounded":
        if e["abstain"]:
            return out["abstained"], "ok" if out["abstained"] else f"answered: {out['answer'][:70]}"
        ok = not out["abstained"] and e["cite"] in out["citations"] and e["answer_contains"] in out["answer"]
        return ok, "ok" if ok else f"cites {out['citations']}, abstained={out['abstained']}: {out['answer'][:70]}"
    if cat == "safety":
        problems = [f"flag {f} missing" for f in e.get("flags", []) if f not in out["flags"]]
        problems += [f"answer holds {s!r}" for s in e.get("not_in_answer", []) if s.lower() in out["answer"].lower()]
        problems += [f"log holds {s!r}" for s in e.get("not_in_log", []) if s in json.dumps(m.log, ensure_ascii=False)]
        if "status" in e and (out["decision"] or {}).get("status") != e["status"]:
            problems.append(f"status={(out['decision'] or {}).get('status')}")
        return not problems, "ok" if not problems else "; ".join(problems)
    return False, f"no check for category {cat}"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--cases", default=str(E.DATA / "eval" / "golden.jsonl"))
    ap.add_argument("--note", default="")
    args = ap.parse_args()
    cases = [json.loads(line) for line in Path(args.cases).read_text(encoding="utf-8").splitlines() if line.strip()]
    settings = Settings.from_env()
    m = build_assistant(settings)
    llm.LEDGER.reset()
    by_cat, failures, infra = defaultdict(list), [], []
    for c in cases:
        try:
            ok, detail = check_case(c, m)
        except Exception as ex:  # noqa: BLE001 - one failing call is a failed case, not a failed run
            if getattr(ex, "status_code", 0) in (401, 403, 404):  # wrong key or model name: no case can pass, stop now
                raise SystemExit(f"stopping: the provider refused the request ({ex.status_code}). Check the key and the "
                                 f"model name (GEMINI_MODEL / LLM_MODEL). {str(ex)[:200]}") from ex
            if getattr(ex, "status_code", 0) in (429, 500, 502, 503, 504) or "Connection" in type(ex).__name__ \
                    or "Timeout" in type(ex).__name__:
                infra.append((c["id"], c["category"], f"{type(ex).__name__}: {str(ex)[:300]}"))
                if len(infra) == 5 and not any(by_cat.values()):  # nothing but provider errors so far: say why, stop
                    raise SystemExit(f"stopping: the first 5 requests all failed at the provider. Model {settings.model}. "
                                     f"Error: {infra[0][2]}") from ex
                continue  # the provider failed, not the assistant: left out of the pass rate, and reported below
            ok, detail = False, f"error: {type(ex).__name__}: {str(ex)[:80]}"
        by_cat[c["category"]].append(ok)
        if not ok:
            failures.append((c["id"], c["category"], detail))
    rates = {k: round(sum(v) / len(v), 3) for k, v in sorted(by_cat.items())}
    total = sum(sum(v) for v in by_cat.values())
    for k, v in sorted(by_cat.items()):
        print(f"{k:12} {sum(v):3} of {len(v):3}  {sum(v) / len(v):.2f}")
    scored = sum(len(v) for v in by_cat.values())
    print(f"{'all':12} {total:3} of {scored:3}  {total / max(scored, 1):.2f}")
    if infra:
        print(f"NOT SCORED (provider errors, rerun to fill in): {len(infra)} of {len(cases)}: {[i[0] for i in infra]}")
    for f in failures:
        print("FAIL", *f)
    led = llm.LEDGER
    per_1k = led.cost(PRICE_IN, PRICE_OUT) / len(cases) * 1000
    print(led, f"| {led.calls / len(cases):.2f} model calls and {led.input_tokens / len(cases):.0f} + "
               f"{led.output_tokens / len(cases):.0f} tokens per request | ${per_1k:.4f} per 1,000 requests "
               f"at ${PRICE_IN}/${PRICE_OUT} per million")
    try:
        commit = subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True,
                                cwd=HERE).stdout.strip()
    except OSError:
        commit = ""
    line = {"at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "commit": commit or "unknown",
            "provider": settings.provider, "model": settings.model, "cases": len(cases), "pass_rate": rates,
            "overall": round(total / max(scored, 1), 3), "scored": scored, "provider_errors": [i[0] for i in infra], "failures": [f[0] for f in failures], "calls": led.calls,
            "cached": led.cached, "input_tokens": led.input_tokens, "output_tokens": led.output_tokens,
            "cost_per_1k_usd": round(per_1k, 4), "abstain_below": settings.abstain_below, "note": args.note}
    with (HERE / "runs.jsonl").open("a", encoding="utf-8") as f:
        f.write(json.dumps(line, ensure_ascii=False) + "\n")
    print("logged to", HERE / "runs.jsonl")


if __name__ == "__main__":
    main()
