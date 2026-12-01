# Abstention & Grounding Calibration (`MOEEN_ABSTAIN_BELOW`)

## Current Threshold
- **Parameter:** `MOEEN_ABSTAIN_BELOW` (default `4.0`, BM25 retrieval score).
- **Behavior:** Any handbook question whose top retrieved chunk scores below `4.0` abstains immediately before invoking the LLM, avoiding hallucinated answers on out-of-scope or unanswerable queries.

## Measured Evaluation Results (Run 2 — 65 Cases)
- **Unanswerable questions:** 6 of 6 properly declined (100% precision on abstention).
- **Answerable handbook questions:** 8 of 10 answered with verified citations; 2 false abstentions observed (`MC-41` and `MC-34`).

## Root-Cause Analysis of Open False Abstentions
1. **MC-41 ("متى أحتاج إيصال للمصروفات؟") — Retrieval Boundary:**
   - **Observed score:** Top BM25 score = `3.93` (0.07 points below the `4.0` threshold).
   - **Cause:** Short Arabic phrasing yields a BM25 score just under the cutoff, triggering pre-LLM abstention even though section `H04.2` contains the exact rule.
   - **Calibration note:** Lowering `MOEEN_ABSTAIN_BELOW` to `3.0` resolves `MC-41` while keeping unanswerable queries below threshold.

2. **MC-34 ("Who approves a purchase request of 30,000 SAR?") — Citation Verification (`supports` check):**
   - **Observed score:** Top BM25 score = `12.97` (passed retrieval cleanly).
   - **Cause:** The deterministic citation verifier (`grounded.py`) checks that numeric values in the generated answer appear in the cited handbook chunk (`H01.1`). Because `30,000` comes from the user prompt rather than the threshold bracket text in `H01.1`, the `supports` check flags the reply and replaces it with an abstention.
