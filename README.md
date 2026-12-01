# Moeen (مُعين): a bilingual AI assistant for an ERP system

Case: own case (ERP assistant), approved by (trainer's name) on (date). See [docs/PROPOSAL.md](docs/PROPOSAL.md).

> Work in progress: built step by step during the SDAIA Academy AE-203 course. The sections below are filled in as
> each step lands.

## Run it

```bash
uv sync
uv run pytest -q                       # tests, offline
uv run python evaluate.py --note "..." # the evaluation, logged to runs.jsonl
uv run uvicorn service:app             # the service on http://127.0.0.1:8000
```

Settings (environment): `LLM_PROVIDER`, `LLM_MODEL`, and others listed in `.env.example`. Keys go in `.env`, which is
never committed.

## What it does

## Results from two measured runs

## Cost per 1,000 requests

## Checks

## Known limits

## Use of AI tools

Built with Claude (Claude Code) as a pair programmer, step by step: each step was explained and reviewed before it was
committed.
