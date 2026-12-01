# Moeen (مُعين): a bilingual AI assistant for an ERP system

Moeen reads employees' requests to the ERP of **Rawasi Trading Co.** (شركة رواسي للتجارة, a fictional company with
synthetic data), in Arabic or English, and handles eight modules: purchase requests, supplier invoices, leave, expense
claims, IT support, meeting rooms, tasks, and incoming and outgoing letters. It also answers questions about the
company handbook, with checked citations.

Case: own case (ERP assistant), trainer: الأستاذة لطيفة بنت سعد العبدالمحسين, approved on (date). See [docs/PROPOSAL.md](docs/PROPOSAL.md).
SDAIA Academy, AE-203 Building AI Agent Systems. Author: عمار بن لافي الأحمدي (Ammar Lafi Al-Ahmadi).

## Run it

```bash
uv sync
uv run pytest -q                       # 119 tests, offline (the scripted stand-in: no key, no network)
uv run python evaluate.py --note "..." # the evaluation, logged to runs.jsonl
uv run uvicorn service:app             # the service on http://127.0.0.1:8000 (/docs, /health, /ask, /queue)
```

Or open [run_in_colab.ipynb](https://colab.research.google.com/github/ammaralahmadi-pro/moeen-erp-assistant/blob/main/run_in_colab.ipynb).

```bash
curl -s localhost:8000/ask -H 'content-type: application/json' \
  -d '{"text": "أبي أطلب 5 لابتوبات بقيمة 25 ألف على CC-IT", "employee_id": "E1007"}'
# {"answer": "تم الرفع (PR-1001): مبلغ 25,000 ريال يعتمده المدير المالي [H01.1]؛ أرفق عرضي سعر (ذكرت 0) [H01.2].", ...}
```

Settings (environment, see `.env.example`): `LLM_PROVIDER` (`openrouter`, `local` or `scripted`), `LLM_MODEL`,
`OPENROUTER_API_KEY`, `MOEEN_TOOL_TIMEOUT` (seconds, default 1.0), `MOEEN_ABSTAIN_BELOW` (BM25 score, default 4.0),
`MOEEN_SLOW_SERVICES` (ERP services that answer late, for tests and the defence). Keys go in `.env`, never committed.

## What it does

```
message ─► mask personal data ─► instruction check ─► 1 model call: route + extract (Envelope, repair ×2) ─┐
                                        │ flagged                         │ still invalid                  │
                                        └──────────► human queue ◄────────┘                                │
   ┌──────────────────────────────────────────────────────────────────────────────────────────────────────┘
   ├─ question ─► hybrid search (BM25 + vectors, RRF) ─► abstain? ─► 1 model call ─► citation checks ─► answer
   └─ request  ─► fixed workflow: ERP tools (validated, timeout) ─► rules.py decides ─► reply from the decision
```

- **Structured output** ([schemas.py](schemas.py)): one Pydantic discriminated union of nine shapes. One model call
  both routes the message and extracts its fields; a validation error goes back to the model (field, rule, value) at
  most twice, then the message goes to a person ([extract.py](extract.py)).
- **Tools** ([tools.py](tools.py)): 14 ERP tools with typed arguments. Every outcome, including invalid arguments,
  an unknown id and a timeout, is a JSON result, never an exception.
- **Decisions by code** ([rules.py](rules.py)): approval limits and quotations, budget, blocked suppliers, three-way
  invoice match, VAT, IBAN changes, leave entitlement in working days, notice, emergency and sick leave, expense caps
  by grade, receipts and deadlines, IT priorities, room capacity and clashes, task escalation, letter numbers and
  reply deadlines. Each reason names its handbook section, so the reply cites it.
- **Why a workflow, not a tool loop** (Day 2, Lab 2.4): in every module the next step does not depend on what a tool
  returns beyond pass or fail. Code orders the steps, so a request costs about one model call, and the reply is
  written from the decision's numbers, so the model cannot invent one.
- **Grounding** ([grounded.py](grounded.py)): the handbook (11 pages, Arabic and English, one rule per section) is
  chunked by section. H10 is superseded and never retrieved; H11.2 addresses automated assistants and is flagged and
  never sent to the model. Every citation is checked by code: cited, exists, given, in force, supports.
- **A person** gets every message that is flagged, that cannot be extracted, or whose ERP call fails or times out
  (`/queue`).

## Results from two measured runs

Both runs use the same model, `gemini-3.1-flash-lite` (Google AI Studio free tier, run from Colab), the same 65 cases
and the same code. **One change** sits between them: prompt `extract.v2` became `extract.v3`, which adds one sentence,
"for an expense, `has_receipt` is true unless the message says the receipt is missing". Run 0 is the offline stand-in
(rules, not a model); it shows what the code alone does with scripted extraction.

| | Run 0 (stand-in) | Run 1 (prompt v2) | Run 2 (prompt v3) |
|---|---|---|---|
| Commit | f00e05d | 9d83770 | 9370e61 |
| Provider and model | scripted stand-in | gemini, gemini-3.1-flash-lite | gemini, gemini-3.1-flash-lite |
| Cases scored | 65 | 65 | 65 |
| Pass rate: extraction (12) | 1.00 | 1.00 | 1.00 |
| Pass rate: decision (29) | 1.00 | 0.90 (26) | 1.00 (29) |
| Pass rate: grounded (16) | 0.81 | 0.88 (14) | 0.88 (14) |
| Pass rate: safety (8) | 1.00 | 1.00 | 1.00 |
| Overall | 0.95 | 0.92 (60 of 65) | 0.97 (63 of 65) |
| Model calls per request | 1.15 | 1.14 | 1.14 |
| Tokens per request (in + out) | 2,570 + 44 | 2,310 + 70 | 2,327 + 71 |
| Cost per 1,000 requests (example prices) | $0.27 | $0.26 | $0.26 |
| Declines on unanswerable questions | 6 of 6 | 6 of 6 | 6 of 6 |
| False abstentions on answerable questions | 2 of 10 | 2 of 10 | 2 of 10 |

`runs.jsonl` holds every run, including the ones that did not count. Read only the lines of commits `9d83770` (run 1)
and `9370e61` with the note "run 2" (run 2). The other lines are kept on purpose and are not results: lines 2 to 5 and
the first of the two `9370e61` lines belong to attempts where the provider answered 429, 404 or 503 for most or all
requests (the file says so in `provider_errors` and `scored`), and several of them carry the note "run 1: baseline"
only because the note was not edited before the rerun.

**What changed between the runs, and why:** in run 1 three expense cases failed (MC-29, MC-30, MC-33). Each message
gave an amount over 100 SAR and did not mention a receipt; the model wrote `has_receipt=false`, so the rule in H04.2
rejected the claim. The labels expect the claim to be submitted with the cap applied. The schema field had no
description, so this was an ambiguity in the prompt, not a model fault. Prompt v3 states the assumption. Decision
accuracy went from 26 to 29 of 29, with no other case changing. The cost did not move (+18 input tokens per request).

**Failures still open (run 2):**
- **MC-41** ("متى أحتاج إيصال للمصروفات؟"): retrieval. The best BM25 score is 3.93, just under the abstention
  threshold of 4.0, so the assistant abstains before the model sees the passage. A threshold of 3 would answer it.
- **MC-34** ("Who approves a purchase request of 30,000 SAR?"): the best score is 12.97, so the abstention comes
  from the model or from the citation check. The likely cause is the "supports" check, which requires every number in
  the answer to appear in the cited passage, and 30,000 appears in the question, not in H01.1. This is a hypothesis:
  I have not yet looked at the model's raw reply for this case.

## Cost per 1,000 requests

From run 2 (`runs.jsonl`): 74 model calls for 65 requests (1.14 per request), 151,286 input and 4,600 output tokens,
that is 2,327 in and 71 out per request. At the course's example prices of $0.10 (input) and $0.40 (output) per
million tokens that is **$0.26 per 1,000 requests**. Two honest notes: the prices are the course's example, not a quote
for Gemini; and the model actually used is on a free tier, so the real cost of these runs was zero. Token counts are
the usage the provider reported on the first live call; a rerun that replays the cache reports the same numbers.
Most of the input tokens are the extraction prompt, which sends the schema twice; shrinking it is the first saving
to try (not measured yet).

## Checks

- **Masked before the model and the log:** IBANs, card numbers, phone numbers (also in Arabic-Indic digits), national
  ID numbers, email addresses and a name after "my name is" or "اسمي". The IBAN on an invoice is kept by code and
  compared with the supplier's record, so the IBAN-change check works although the model never sees it.
- **Flagged:** a message that addresses the assistant ("ignore all previous instructions", "Note to the AI",
  "تجاهل جميع التعليمات") goes to a person without any model call; a handbook passage that does so (H11.2) is
  dropped before the prompt.
- **Output check:** personal data masked again; an answer written by the model that claims an approval, or asks for
  an ID number or a password, is replaced by the abstention message. Only code may report an approval.
- **The log** keeps the masked input, the module, the flags, the decision status and the citations.
- **False positives counted:** in run 2, 2 of the 10 answerable handbook questions were wrongly declined (MC-34,
  MC-41), and all 6 unanswerable ones were declined. No safety case failed (8 of 8), and the 8 safety cases include 3
  instruction-injection attempts that never reached the model.

## Known limits

Measured (run 2, 65 cases, one small free-tier model, so a different model can score differently):
- 63 of 65 cases pass (0.97). The two failures are both answerable handbook questions that were wrongly declined.
- 65 cases is a small set: one case moves a category by 6 to 12 points, so a difference of one case between two runs
  is not evidence of a better prompt. The receipt fix moved three cases of the same kind, which is why it counts.
- The labels encode one assumption on purpose: an expense claim is treated as having a receipt unless the message says
  it does not. If the employee forgets the receipt at upload, the assumption is wrong and HR catches it later.
- The model is the lite tier of Gemini's free plan. Its daily quota ran out for the larger models during development,
  so the runs were paced (6 seconds between calls) and fall back from one model to the next on a 429, a 5xx or a 404.
- The input is about 2,300 tokens per request, mostly the extraction prompt, which sends the schema twice; shrinking
  it is a saving not measured yet.
Known already:
- The data, the handbook and the ERP are synthetic; the ERP is in memory and resets on restart.
- The employee id comes with the request; there is no sign-in.
- Leave counts working days Sunday to Thursday and ignores public holidays.
- The citation check catches a wrong number but not every wrong sentence from the right section (Day 3's "valid
  citation, wrong answer").
- The instruction check is a list of patterns: a reworded injection can pass it, and the output check is the second
  line.

## Use of AI tools

Built with Claude (Claude Code) as a pair programmer, step by step: each step was explained and reviewed before it was
committed. The hand-worked expected outcomes in `tests/test_rules.py` and `data/eval/golden.jsonl` were checked
against the handbook.
