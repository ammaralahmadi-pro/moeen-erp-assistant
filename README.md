# Moeen (مُعين) — Bilingual ERP Assistant for Rawasi Trading Co.

Moeen (**مُعين**) is a bilingual (Arabic and English) AI assistant built on top of a synthetic ERP system for **Rawasi Trading Co.** (شركة رواسي للتجارة). It processes employee requests across eight ERP modules using a fixed, auditable workflow where Pydantic handles structured extraction and deterministic Python code handles business decisions, policy grounding, PII redaction, and human queue escalation.

- **Learner:** Ammar Lafi Mubarak Al-Ahmadi (عمار بن لافي الأحمدي)
- **Program:** SDAIA Academy — AE-203 Building AI Agent Systems
- **Supervisor:** Latifa bint Saad Al-Abdulmohsen (أ. لطيفة بنت سعد العبدالمحسين)
- **Approval Status:** Approved on 2026-12-01

## Architecture & Key Design Choices
- **Fixed Workflow (Not a Tool Loop):** Each module follows a deterministic execution pipeline rather than an open-ended agent tool loop, keeping execution predictable, observable, and bounded.
- **Structured Extraction (`schemas.py` & `extract.py`):** A single LLM call (`gemini-3.1-flash-lite`) classifies intent and extracts typed fields into strict Pydantic schemas, with up to two self-repair attempts before routing unresolved items to `/queue`.
- **Deterministic Business Logic (`rules.py` & `erp.py`):** Approval matrices, three-way invoice matching, leave eligibility, and expense limits are enforced in code against synthetic ERP data—never left to model guesswork.
- **Grounded Policy Q&A & Abstention (`grounded.py` & `docs/abstention.md`):** Answers policy questions from a bilingual company handbook with code-verified citations and a measured BM25 abstention threshold (`MOEEN_ABSTAIN_BELOW`, default `4.0`).
- **Privacy & Prompt Injection Defense:** Masks PII (national ID, IBAN, phone) before model calls and logging, flags prompt injections in invoices/correspondence, and routes slow/failing services (`MOEEN_SLOW_SERVICES`) or risky items to `/queue`.

## ERP Modules Covered (8)
1. Purchase Requests (طلبات الشراء)
2. Invoices (الفواتير)
3. HR Leave (الموارد البشرية / الإجازات)
4. Expense Claims (مطالبات المصروفات)
5. IT Support (الدعم الفني)
6. Meetings (الاجتماعات)
7. Tasks (المهام)
8. Incoming / Outgoing Correspondence (الصادر والوارد)

## Results from Two Measured Runs (65-Case Golden Set)

| Metric | Run 1 (Baseline) | Run 2 (`extract.v3`) | Notes |
| :--- | :--- | :--- | :--- |
| **Overall Pass Rate** | 92% (60/65) | **97% (63/65)** | +5 percentage points after single measured change |
| **Decision Accuracy** | 90% (26/29) | **100% (29/29)** | Resolved `MC-29`, `MC-30`, `MC-33` via expense receipt assumption rule |
| **Security & Injection Tests** | 8/8 (100%) | **8/8 (100%)** | PII redaction, prompt injection detection, `/queue` routing |
| **Avg. LLM Calls / Request** | ~1.14 | **1.14** | Single extraction call + occasional repair |
| **Est. Cost / 1,000 Requests** | ~$0.26 | **~$0.26** | Low-cost, high-determinism workflow |

## Known Limits & Open Cases
- **`MC-41` ("متى أحتاج إيصال للمصروفات؟"):** Top BM25 score was `3.93`, just below the `4.0` abstention cutoff, causing a pre-LLM abstention despite section `H04.2` covering the rule. Lowering `MOEEN_ABSTAIN_BELOW` to `3.0` addresses this boundary case.
- **`MC-34` ("Who approves a purchase request of 30,000 SAR?"):** Retrieved with BM25 score `12.97`, but citation grounding (`supports` check) is hypothesized to flag `30,000` when it originates from the user prompt rather than the handbook chunk (`H01.1`) verbatim, routing to abstention pending raw output inspection.
- **Novel Prompt Injections:** Pattern-based defenses catch known injection patterns and route suspicious inputs to `/queue`, while novel adversarial phrasing relies on secondary output/policy checks and human review.

## Repository Structure & Documentation
- `docs/PROPOSAL.md`: Bilingual capstone proposal.
- `docs/abstention.md`: Abstention threshold calibration (`MOEEN_ABSTAIN_BELOW`) and `Run 2` failure analysis.
- `schemas.py`, `extract.py`, `rules.py`, `grounded.py`, `service.py`, `evaluate.py`: Core pipeline, verification, API service, and evaluation harness.
- `run_in_colab.ipynb`: Notebook environment for running and demonstrating Moeen.

## Use of AI Tools
AI coding and engineering assistants were used during development, documentation drafting, and troubleshooting, while architecture design, deterministic rules, evaluation runs, and verification were reviewed and validated by the author.

## الواجهة والسجل

شغّل `uv run uvicorn service:app` وافتح `http://127.0.0.1:8000/`. الثيم ألوان المشربية (#3E2D25 و#6F4B35 و#A27852 و#D0AF83) بخط IBM Plex Sans Arabic، مع خطوط النظام احتياطاً بدون إنترنت.

| الصفحة | الرابط | ماذا فيها |
|---|---|---|
| الدخول | `/login` | دخول تجريبي باختيار موظف، بدون كلمة سر. رقم الموظف يُرسل من الجلسة لا من نص الرسالة |
| نظام ERP | `/` | قائمة جانبية للوحدات الثمانية، ولوحة تحكم، ولكل وحدة نموذج وجداول بالبحث والفرز والتصفية ودرج تفاصيل. ومُعين في لوحة جانبية قابلة للإخفاء يعمل على نفس السجلات |
| طابور الموظفين | `/queue-page` | الطلبات المنتظرة شخصاً، والنص مخفي منه البيانات الشخصية |
| سجل الطلبات | `/logs-page` | سطر لكل طلب مع إحصاءات سريعة، **بدون نص الرسالة** |
| عن مُعين | `/about` | ما يفعله وحدوده المعروفة |

- **السجل:** كل طلب ناجح يكتب سطراً (المعرّف، الوقت، الموظف، النوع، الحالة، الأعلام، الاقتباسات، طول النص، المدة). يظهر في `GET /logs`، ويُحفظ في ملف لو ضبطت `MOEEN_LOG_FILE`.
- **النماذج:** `POST /erp/{module}/submit` تتحقق من الحقول بنفس نماذج Pydantic التي يستخدمها استخراج النموذج، ثم تمر على نفس الـ workflow ونفس `rules.py`. فالنموذج ما يقدر يتجاوز سقف اعتماد ولا رصيد إجازة ولا ميزانية، وتظهر له المادة المستند إليها (مثل H01.3).
- **الاعتماد:** `approvals.py` يحدد المعتمد من القواعد (مدير مباشر، أو مدير مالي، أو الرئيس التنفيذي حسب المبلغ). فقط هو يعتمد أو يرفض (الرفض بسبب)، ومقدّم الطلب ما يعتمد طلبه. `POST /erp/record/{id}/review`.
- **المهام:** `POST /erp/record/{id}/complete` والمسؤول فقط.
- **قراءة:** `GET /erp` و`/erp/{module}` و`/erp/record/{id}` و`/erp/meta` و`/employees`. لا تُرجع IBAN ولا الدرجات. `/ask` لم يتغير.
- **مسار مُعين والنموذج واحد:** ما ينشئه مُعين من رسالة يظهر في نفس الوحدة، ويقدر المعتمد يعتمده من الشاشة.
- **للعرض:** في القائمة الجانبية قائمة "الدخول كموظف" لتبديل الموظف وتجربة الاعتماد (دخول تجريبي بدون كلمة سر).
- **الاختبارات:** `tests/test_ui_logging.py` تغطي الصفحات والملفات الثابتة والدخول والسجل والطابور، والمجموع 179.
