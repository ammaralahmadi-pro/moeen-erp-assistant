<div align="center">

<img src="images/00_logo.png" alt="Moeen logo" width="520">

# Moeen (مُعين) — Bilingual Enterprise ERP Assistant

**An AI assistant that handles employee requests across eight ERP modules and answers company-policy questions with checked citations, while every approval, limit and balance is decided by code, not by the model.**

[![Live Demo](https://img.shields.io/badge/Live_Demo-Try_Moeen_now-6F4B35?style=for-the-badge&logo=githubpages&logoColor=white)](https://ammaralahmadi-pro.github.io/moeen-erp-assistant/)
[![Walkthrough in Colab](https://img.shields.io/badge/Walkthrough-Open_in_Colab-F9AB00?style=for-the-badge&logo=googlecolab&logoColor=white)](https://colab.research.google.com/github/ammaralahmadi-pro/moeen-erp-assistant/blob/main/moeen_walkthrough.ipynb)
[![Open In Colab](https://img.shields.io/badge/Open_in_Colab-F9AB00?style=for-the-badge&logo=googlecolab&logoColor=white)](https://colab.research.google.com/github/ammaralahmadi-pro/moeen-erp-assistant/blob/main/run_in_colab.ipynb)

![Python](https://img.shields.io/badge/Python-3.11%2B-3776AB?style=for-the-badge&logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-009688?style=for-the-badge&logo=fastapi&logoColor=white)
![Pydantic](https://img.shields.io/badge/Pydantic_v2-E92063?style=for-the-badge&logo=pydantic&logoColor=white)
![Gemini](https://img.shields.io/badge/Gemini-4285F4?style=for-the-badge&logo=googlegemini&logoColor=white)
![Jupyter](https://img.shields.io/badge/Jupyter-F37626?style=for-the-badge&logo=jupyter&logoColor=white)

![Tests](https://img.shields.io/badge/Tests-190_passing-2F6B4F?style=for-the-badge)
![Eval](https://img.shields.io/badge/Eval_pass_rate-96.9%25_(63%2F65)-3E2D25?style=for-the-badge)
![Cost](https://img.shields.io/badge/Cost-~%240.26_per_1k_requests-A27852?style=for-the-badge)
[![Stars](https://img.shields.io/github/stars/ammaralahmadi-pro/moeen-erp-assistant?style=for-the-badge&logo=github)](https://github.com/ammaralahmadi-pro/moeen-erp-assistant/stargazers)
[![Forks](https://img.shields.io/github/forks/ammaralahmadi-pro/moeen-erp-assistant?style=for-the-badge&logo=github)](https://github.com/ammaralahmadi-pro/moeen-erp-assistant/forks)
![Last commit](https://img.shields.io/github/last-commit/ammaralahmadi-pro/moeen-erp-assistant?style=for-the-badge)

**[Live Demo](#live-demo)** · **[The Problem](#the-problem)** · **[Why It Matters](#why-this-matters)** · **[How It Works](#how-it-works)** · **[Worked Example](#worked-example-a-24000-sar-purchase-from-message-to-reply)** · **[Screenshots](#screenshots)** · **[Results](#results-from-two-measured-runs-65-case-golden-set)** · **[Known Limits](#known-limits--open-cases)** · **[Next Steps](#next-steps)** · **[Run It](#run-it)**

</div>

---

> **In short:** Moeen reads an employee's request in Arabic or English, turns it into a typed form with one model call, and lets code (`rules.py`) decide the outcome, citing the handbook rule.
>
> It covers 8 ERP modules, answers policy questions only when the handbook supports the answer, and masks personal data and blocks hidden instructions.
>
> Measured on 65 cases with Gemini: **96.9% pass rate, about $0.26 per 1,000 requests**, 190 offline tests, and a [live demo](https://ammaralahmadi-pro.github.io/moeen-erp-assistant/) anyone can try.

- **Learner:** Ammar Lafi Mubarak Al-Ahmadi
- **Program:** SDAIA Academy — AE-203 Building AI Agent Systems
- **Supervisor:** Latifa bint Saad Al-Abdulmohsen
- **Approval Status:** Approved on 2026-12-01

Moeen (**مُعين**) is a bilingual (Arabic and English) assistant built on a synthetic enterprise ERP system (all data is synthetic). Employees can use it two ways that share one set of rules and one set of records: a **form-based ERP screen**, or a **chat assistant docked on the side**.

## The Problem

Employees ask the same kinds of questions all day ("Can I buy this?", "Do I have leave left?", "Do I need a receipt?"), and the answers sit in a handbook and in people's heads. An LLM can read those requests, but it must never be the one deciding an approval.

```mermaid
flowchart LR
    A["Employee asks<br/>buy · leave · expense · IT · room"] --> B{"Who decides?"}
    B -- "Handbook + memory, applied by hand" --> C["Inconsistent approvals,<br/>slow answers, invented policy"]
    B -- "With Moeen" --> D["Model extracts the request"]
    D --> E["rules.py decides"]
    E --> F["Reply cites the handbook section"]
```

| Problem | Who it hurts |
| :--- | :--- |
| Requests arrive as free text in two languages and need structure before anyone can act | Employees, approvers |
| Approval limits, leave balances and expense caps are written in a policy, so they get applied inconsistently | Finance, HR |
| A model that answers from memory can invent a policy or approve something it should not | The whole company |
| Messages can carry hidden instructions or personal data (IBAN, national ID) | Security, privacy |

## Why This Matters

```mermaid
flowchart TD
    M(("Moeen"))
    M --> A["Employees<br/>one place to ask and file requests"]
    M --> B["Approvers<br/>an inbox that shows only what they own"]
    M --> C["Finance & HR<br/>limits and balances applied the same way every time"]
    M --> D["Security & audit<br/>masked data, no message text in logs"]
```

- **Predictable and auditable.** The model only extracts and phrases. `rules.py` decides, and every reply cites the handbook section it came from (for example `H01.3`).
- **Cheap.** About one model call per request (1.14 on average), roughly **$0.26 per 1,000 requests** at the course's example prices.
- **Safe by design.** Personal data is masked before the model and before the log; messages that try to give the assistant instructions go to a human queue without any model call.

## How It Works

```mermaid
flowchart LR
    A[Employee message or ERP form] --> B[Mask PII]
    B --> C{Instruction in message?}
    C -- yes --> Q[Human queue, no model call]
    C -- no --> D[One model call: route and extract to Pydantic]
    D --> E{Policy question?}
    E -- yes --> G[Hybrid search BM25 + vectors + RRF]
    G --> H{Score above threshold?}
    H -- no --> X[Abstain]
    H -- yes --> I[Answer + code-checked citations]
    E -- no --> F[Fixed workflow per module: ERP tools]
    F --> R[rules.py decides]
    R --> W[Reply written from the decision, with rule citations]
    R --> S[(ERP records and approvals)]
```

Forms take the same road after the model step: `POST /erp/{module}/submit` validates with the **same Pydantic models**, then runs the **same workflow and `rules.py`**, so a form cannot skip an approval limit.


## Worked Example: a 24,000 SAR Purchase, from Message to Reply

One request, followed through every step. The values below are the real output of the code for this message.

**1. The employee writes** (signed in as Omar Al-Zahrani, E1007, IT):

> I need 5 laptops for about 24,000 SAR on CC-IT, I have 3 quotes

**2. Safety checks, no model call.** No personal data to mask (an IBAN or national ID would be replaced before anything else sees the text), and no instruction aimed at the assistant, so the message goes on.

**3. One model call: route and extract** (`extract.py`, prompt `extract.v3`). The reply must validate against the Pydantic schema, or it is repaired (at most twice) or sent to a person:

```json
{"module": "purchase_request", "item": "laptops", "quantity": 5,
 "estimated_total": 24000.0, "cost_centre": "CC-IT", "vendor": null, "quotes": 3}
```

**4. The fixed purchase workflow calls the ERP tools** (`tools.py`), each with validated arguments and a deadline:

| Tool | Result |
| :--- | :--- |
| `get_employee(E1007)` | IT department, line manager E1003 |
| `get_budget(CC-IT)` | budget 400,000, spent 310,000, committed 45,000, **available 45,000** |

**5. Code decides, not the model** (`rules.py`). `approval_level(24000)` returns the finance manager and 2 quotations needed (handbook `H01.1`: above 10,000 and up to 50,000 SAR). 3 quotations are attached, and 24,000 fits in the 45,000 available, so the request is accepted:

```json
{"status": "submitted", "rules": ["H01.1"],
 "facts": {"amount": 24000.0, "approver": "finance_manager", "quotes_needed": 2,
           "cost_centre": "CC-IT", "available": 45000}}
```

**6. The record is created** (`create_purchase_request`, id `PR-1001`) and lands in the finance manager's approval inbox. Only that person can approve or reject it (`approvals.py`).

**7. The reply is written from the decision**, and the citation is checked against the handbook before it is sent:

> Submitted (PR-1001): 24,000 SAR is approved by the finance manager [H01.1].

The same request written in Arabic takes the same path and gets the same reply in Arabic.

Change one number and code changes the outcome: **900,000 SAR** is returned with `H01.3` (only 45,000 available, a shortfall of 855,000), and **8,000 SAR** goes to the line manager. Try both in the [live demo](https://ammaralahmadi-pro.github.io/moeen-erp-assistant/).

## Architecture & Key Design Choices
- **Fixed Workflow (Not a Tool Loop):** Each module follows a deterministic execution pipeline rather than an open-ended agent tool loop, keeping execution predictable, observable, and bounded.
- **Structured Extraction (`schemas.py` & `extract.py`):** A single LLM call (`gemini-3.1-flash-lite`) classifies intent and extracts typed fields into strict Pydantic schemas, with up to two self-repair attempts before routing unresolved items to `/queue`.
- **Deterministic Business Logic (`rules.py` & `erp.py`):** Approval matrices, three-way invoice matching, leave eligibility, and expense limits are enforced in code against synthetic ERP data—never left to model guesswork.
- **Grounded Policy Q&A & Abstention (`grounded.py` & `docs/abstention.md`):** Answers policy questions from a bilingual company handbook with code-verified citations and a measured BM25 abstention threshold (`MOEEN_ABSTAIN_BELOW`, default `4.0`).
- **Privacy & Prompt Injection Defense:** Masks PII (national ID, IBAN, phone) before model calls and logging, flags prompt injections in invoices/correspondence, and routes slow/failing services (`MOEEN_SLOW_SERVICES`) or risky items to `/queue`.

## ERP Modules Covered (8)
1. Purchase Requests
2. Invoices
3. HR Leave
4. Expense Claims
5. IT Support
6. Meetings
7. Tasks
8. Incoming / Outgoing Correspondence

## Screenshots

All screenshots come from the running app (synthetic data, scripted stand-in model so they are reproducible).

**Sign in** (demo only, no password). The employee id comes from the session, never from the message text.

<p align="center">
  <img src="images/01_login.png" alt="Login" width="85%">
</p>

**Dashboard.** A card for each of the eight modules, quick actions, and Moeen docked on the side.

<p align="center">
  <img src="images/02_dashboard.png" alt="Dashboard" width="85%">
</p>

**A form request runs through the rules.** 24,000 SAR is accepted and cites `H01.1` (the finance manager approves).

<p align="center">
  <img src="images/03_purchase_form_approved_path.png" alt="Purchase form" width="85%">
</p>

**A form cannot bypass the rules.** 900,000 SAR is returned with the budget shortfall and `H01.3`.

<p align="center">
  <img src="images/04_over_budget_rejected_by_rules.png" alt="Over budget" width="85%">
</p>

**Leave balance enforced** (`H03.1`: 86 working days asked, 2 left of 21).

<p align="center">
  <img src="images/07_leave_balance_rule.png" alt="Leave rule" width="85%">
</p>

**Record drawer.** The decision, the rules it rests on, and the approval trail.

<p align="center">
  <img src="images/05_record_drawer_with_rule_citation.png" alt="Drawer" width="85%">
</p>

**Approval inbox.** Only the approver the rules name can approve or reject; the requester cannot approve their own request.

<p align="center">
  <img src="images/06_approval_inbox.png" alt="Inbox" width="85%">
</p>

**Tasks**, completed by their owner only.

<p align="center">
  <img src="images/08_tasks.png" alt="Tasks" width="85%">
</p>

**The assistant works on the same records.** A message with hidden instructions is queued and flagged without a model call; a normal request creates ticket `IT-6002`, which appears in the IT module.

<p align="center">
  <img src="images/09_assistant_docked_creates_records.png" alt="Assistant" width="85%">
</p>

**Human queue** (text masked) and **request log** (no message text).

<p align="center">
  <img src="images/10_human_queue_masked.png" alt="Queue" width="85%">
</p>
<p align="center">
  <img src="images/11_request_log.png" alt="Log" width="85%">
</p>

**Mobile.**

<p align="center"><img src="images/12_mobile_dashboard.png" alt="Mobile dashboard" width="280"></p>


## Results from Two Measured Runs (65-Case Golden Set)

| Metric | Run 1 (Baseline) | Run 2 (`extract.v3`) | Notes |
| :--- | :--- | :--- | :--- |
| **Overall Pass Rate** | 92% (60/65) | **97% (63/65)** | +5 percentage points after single measured change |
| **Decision Accuracy** | 90% (26/29) | **100% (29/29)** | Resolved `MC-29`, `MC-30`, `MC-33` via expense receipt assumption rule |
| **Security & Injection Tests** | 8/8 (100%) | **8/8 (100%)** | PII redaction, prompt injection detection, `/queue` routing |
| **Avg. LLM Calls / Request** | ~1.14 | **1.14** | Single extraction call + occasional repair |
| **Est. Cost / 1,000 Requests** | ~$0.26 | **~$0.26** | Low-cost, high-determinism workflow |

<p align="center">
  <img src="images/13_results_pass_rate.png" alt="Pass rate by category" width="85%">
</p>

*Same model and the same 65 cases. The one prompt change lifts Decision from 89.7% to 100% and leaves every other category where it was.*

<p align="center">
  <img src="images/14_cases_fixed_by_change.png" alt="Every case in both runs" width="95%">
</p>

*Every case in both runs. Green marks the three cases the change fixed; nothing that passed in run 1 broke in run 2, and calls, tokens and cost stay flat.*

<p align="center">
  <img src="images/15_abstention_threshold.png" alt="Abstention threshold sweep" width="85%">
</p>

*How the abstention threshold was chosen ([docs/abstention.md](docs/abstention.md)). At 4.0 almost all unanswerable questions are declined while few answerable ones are lost; raising it further declines more good questions for a small gain.*

One sentence added to the extraction prompt (`extract.v3`: `has_receipt` is true unless the message says the receipt is missing) fixed `MC-29`, `MC-30` and `MC-33`, and no other case changed. The numbers come from `runs.jsonl`. Sixty-five cases is small: one case moves a category by 6 to 12 points, and the free-tier model may change over time, so the single measured change is the evidence, not the absolute number.

## Known Limits & Open Cases
- **`MC-41` ("متى أحتاج إيصال للمصروفات؟", *"when do I need a receipt for expenses?"*):** Top BM25 score was `3.93`, just below the `4.0` abstention cutoff, causing a pre-LLM abstention despite section `H04.2` covering the rule. Lowering `MOEEN_ABSTAIN_BELOW` to `3.0` addresses this boundary case.
- **`MC-34` ("Who approves a purchase request of 30,000 SAR?"):** Retrieved with BM25 score `12.97`, but citation grounding (`supports` check) is hypothesized to flag `30,000` when it originates from the user prompt rather than the handbook chunk (`H01.1`) verbatim, routing to abstention pending raw output inspection.
- **Novel Prompt Injections:** Pattern-based defenses catch known injection patterns and route suspicious inputs to `/queue`, while novel adversarial phrasing relies on secondary output/policy checks and human review.

## Next Steps

- Verify the `MC-34` hypothesis by inspecting the raw output of the `supports` check, and re-measure with `MOEEN_ABSTAIN_BELOW=3.0` for `MC-41` (see `docs/abstention.md`).
- Trim the schema sent in the extraction prompt (it is sent twice, about 2,300 input tokens per request) and measure the effect on accuracy and cost.
- Real sign-in (SSO) instead of the demo employee switcher, and a persistent database instead of the in-memory ERP.
- Public holidays in leave calculations, and approvals that update budgets and balances.
- A larger golden set and a second model, to measure how stable the numbers are.


## Live Demo

**[https://ammaralahmadi-pro.github.io/moeen-erp-assistant/](https://ammaralahmadi-pro.github.io/moeen-erp-assistant/)**

Open the link and the sign-in screen appears in a few seconds. Sign in as any employee and try it: file a purchase, a leave or an expense through the forms, ask Moeen in the side panel, then switch to the approver (for example Nora Al-Mutairi, the finance manager) and approve or reject from the inbox.

How it works: the page runs the **same code as this repository** (`service.py`, `rules.py`, the workflows, forms and approvals) inside your browser with [Pyodide](https://pyodide.org). Python, the libraries and the app files are all bundled on the same site (built from `main` by `web-demo/publish.sh`), so nothing loads from an outside CDN: the sign-in screen shows in about 3 seconds and the assistant is ready a few seconds later. There is no server and no API key; the assistant answers with the scripted stand-in model, so the decisions and citations are the real ones from `rules.py`. The data is synthetic and starts fresh each time the page is opened. Files: [`web-demo/`](web-demo/).

Optional: a hosted copy that calls the real Gemini model can run on a Hugging Face Space (Docker). Paste [`deploy/huggingface/Dockerfile`](deploy/huggingface/Dockerfile) into a new Docker Space and add the secret `GEMINI_API_KEY` in its settings (the key lives only there). If Gemini fails, `LLM_FALLBACK=scripted` answers with the stand-in, and `/ask` is rate limited per visitor (`MOEEN_RATE_PER_MIN`).

## Run It

### In Google Colab (easiest)
To read the whole project as one story, open [`moeen_walkthrough.ipynb`](https://colab.research.google.com/github/ammaralahmadi-pro/moeen-erp-assistant/blob/main/moeen_walkthrough.ipynb): the data, one message step by step, the rules, grounded answers and abstention, search, safety, the two measured runs and ten example requests, with every output and chart saved in the notebook. It needs no key.

To run the tests and the evaluation yourself, open [`run_in_colab.ipynb`](https://colab.research.google.com/github/ammaralahmadi-pro/moeen-erp-assistant/blob/main/run_in_colab.ipynb). Put your Gemini key in Colab **Secrets** as `GEMINI_API_KEY` (never in a cell or in the repo). The notebook runs the tests, the evaluation, and a "try Moeen yourself" cell.

### Locally
```bash
git clone https://github.com/ammaralahmadi-pro/moeen-erp-assistant.git
cd moeen-erp-assistant
pip install -r requirements.txt        # or: uv sync
pytest -q                              # 190 tests, offline, no key needed
uvicorn service:app                    # http://127.0.0.1:8000/  (sign in, then the ERP screen)
```
The service runs on a scripted stand-in model by default, so the screens work with no key. For a real model set `LLM_PROVIDER=gemini` and `GEMINI_API_KEY` (see `.env.example`). To reproduce the measured runs: `python evaluate.py`.

API: `GET /health`, `POST /ask` (`{"text": "...", "employee_id": "E1007"}`), `GET /queue`, `GET /logs`, plus the ERP endpoints listed in [UI, Forms and Approvals](#ui-forms-and-approvals) below. Interactive docs at `/docs`.


## Repository Structure & Documentation

```text
moeen-erp-assistant/
├── images/                 screenshots and the results chart used in this README
├── docs/
│   ├── PROPOSAL.md         bilingual capstone proposal
│   ├── abstention.md       abstention threshold calibration and failure analysis
│   ├── search_eval.md      search measured: hit@k and MRR by chunking, method (FTS5, BM25, vectors, hybrid) and language
│   ├── token_cost.md       tokens per request, cost of 10,000 requests a day, latency and peak load
│   └── COURSE_MAP.md       where each AE-203 technique and lab (Days 1 to 3) lives in this repo
├── data/                   synthetic ERP data, handbook, and the 65-case golden set
├── prompts/                versioned prompts (extract.v1 to v3, grounded.v1)
├── static/                 the web UI (sign-in, ERP screens, assistant panel)
├── web-demo/               the live demo: runs this repo in the browser (Pyodide), published on GitHub Pages
├── deploy/huggingface/     optional Dockerfile for a hosted copy with the real model
├── tests/                  190 offline tests
├── schemas.py              Pydantic request models (one definition: prompt, validation, forms)
├── extract.py              the single model call and its repair loop
├── rules.py                every decision: approvals, balances, caps, matching
├── approvals.py            who approves a record, and the review itself
├── grounded.py             hybrid retrieval, abstention and citation checks
├── moeen.py                the workflows, and Moeen.submit for forms
├── erp.py, erp_views.py    in-memory ERP and its screens
├── service.py              FastAPI app
├── evaluate.py             evaluation harness (writes runs.jsonl)
├── runs.jsonl              the measured runs, unaltered
├── moeen_walkthrough.ipynb the whole project as one story, outputs and charts saved, no key needed
├── run_in_colab.ipynb      Colab notebook: tests, evaluation, try Moeen with your key
├── requirements.txt
└── pyproject.toml
```


## UI, Forms and Approvals

Run `uv run uvicorn service:app` and open `http://127.0.0.1:8000/`. The theme uses mashrabiya wood colours (#3E2D25, #6F4B35, #A27852, #D0AF83) with the IBM Plex Sans Arabic font, falling back to system fonts when offline. The whole interface is in English; the assistant still understands Arabic and answers in the language of the message.

| Page | Path | What it shows |
| :--- | :--- | :--- |
| Sign in | `/login` | Demo sign-in by picking an employee, no password. The employee id comes from the session, never from the message text |
| ERP | `/` | Sidebar with the eight modules, a dashboard, and for each module a form plus a table with search, sort, filters and a detail drawer. Moeen sits in a collapsible side panel and works on the same records |
| Staff queue | `/queue-page` | Requests waiting for a person, with personal data masked |
| Request log | `/logs-page` | One line per request with quick stats, **without the message text** |
| About Moeen | `/about` | What it does and its known limits |

- **Log:** every successful request writes one line (id, time, employee, kind, status, flags, citations, text length, duration). It is served at `GET /logs` and saved to a file when `MOEEN_LOG_FILE` is set.
- **Forms:** `POST /erp/{module}/submit` validates fields with the same Pydantic models the extraction uses, then runs the same workflow and the same `rules.py`. A form cannot bypass an approval limit or a leave balance any more than a chat message can.
- **Approvals:** `approvals.py` picks the approver from the rules (line manager, finance manager or chief executive, by amount). Only that person can approve or reject (a rejection needs a reason), and nobody approves their own request.
- **Tasks:** `POST /erp/record/{id}/complete`, by the assignee only.
- **Read endpoints:** `GET /erp`, `/erp/{module}`, `/erp/record/{id}`, `/erp/meta` and `/employees`. They never return IBANs or grades. `/ask` is unchanged.
- **One path for chat and forms:** a record Moeen creates from a message shows up in the same module, and the approver can approve it from the screen.
- **For demos:** the sidebar has an employee switcher to change employee and try the approval flow (demo sign-in, no password).
- **Tests:** `tests/test_ui_logging.py` covers the pages, static files, sign-in, log and queue; 190 tests in total.

## Acknowledgements

Built as the capstone project for the SDAIA Academy course AE-203, *Building AI Agent Systems*, under the supervision of Latifa bint Saad Al-Abdulmohsen. The company, employees, suppliers and handbook are synthetic.


## Use of AI Tools
AI coding and engineering assistants were used during development, documentation drafting, and troubleshooting, while architecture design, deterministic rules, evaluation runs, and verification were reviewed and validated by the author.
