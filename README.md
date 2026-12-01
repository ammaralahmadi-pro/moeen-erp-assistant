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
uv run uvicorn service:app             # the service on [http://127.0.0.1:8000](http://127.0.0.1:8000) (/docs, /health, /ask, /queue)
