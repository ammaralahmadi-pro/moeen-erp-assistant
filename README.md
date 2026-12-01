# Moeen (مُعين): a bilingual AI assistant for an ERP system

Moeen reads employees' requests to the ERP of **Rawasi Trading Co.** (شركة رواسي للتجارة, a fictional company with
synthetic data), in Arabic or English, and handles eight modules: purchase requests, supplier invoices, leave, expense
claims, IT support, meeting rooms, tasks, and incoming and outgoing letters. It also answers questions about the
company handbook, with checked citations.

Case: own case (ERP assistant), approved by (trainer's name) on (date). See [docs/PROPOSAL.md](docs/PROPOSAL.md).
SDAIA Academy, AE-203 Building AI Agent Systems.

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

| | Run 0 (stand-in) | Run 1 | Run 2 |
|---|---|---|---|
| Commit | 98307e0 | | |
| Provider and model | scripted stand-in (rules, not a model) | | |
| Cases | 65 | | |
| Pass rate: extraction (12) | 1.00 | | |
| Pass rate: decision (29) | 1.00 | | |
| Pass rate: grounded (16) | 0.81 | | |
| Pass rate: safety (8) | 1.00 | | |
| Overall | 0.95 | | |
| Model calls and tokens per request | 1.15; 2,570 in + 44 out | | |
| Abstention on unanswerable / false abstention | see [docs/abstention.md](docs/abstention.md) | | |

**What changed between the runs, and why:** (to fill after run 2.)

**Failures still open:** (to fill: case id and where the fault is: model, retrieval, rule or label.)

## Cost per 1,000 requests

(To fill from the measured run: model calls, input and output tokens per request, the prices used and where they
come from, and the result. `evaluate.py` prints it at the course's example prices of $0.10 / $0.40 per million.)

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
- **False positives counted:** (to fill.)

## Known limits

(To fill with numbers after the runs.) Known already:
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
