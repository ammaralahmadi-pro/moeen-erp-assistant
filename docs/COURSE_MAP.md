# Course Map: AE-203 Days 1 to 3 and Their Labs in Moeen

Where each technique from the course slides and labs lives in this repository. Measured numbers come from the files
named here; nothing in this table was re-measured for it.

## Day 1: Calling models well

| Course item | Lab | Where in Moeen |
| :--- | :--- | :--- |
| Count tokens, compare Arabic and English | Lab 1.1, Code 1 and 2 | `llm.count_tokens`; `tools/token_cost.py` writes the language table to [token_cost.md](token_cost.md) (needs the open tokenizer, so run it in Colab) |
| Tokens of one request (system prompt + schema + message) | Lab 1.1, Code 3 | `llm.LEDGER` in `evaluate.py`; measured 2,327 input and 71 output tokens per request in run 2 (`runs.jsonl`) |
| Daily cost and cost per 1,000 requests, small vs large model | Lab 1.1, Code 4 | `evaluate.py` (`cost_per_1k_usd` in `runs.jsonl`: $0.26); both price levels in [token_cost.md](token_cost.md) |
| Latency and peak load | Lab 1.1, Code 5 | [token_cost.md](token_cost.md) (the lab's assumptions: 0.6 s first token, 40 tokens/s, 15% of traffic in the busiest hour) |
| One client for hosted, local and scripted providers | Lab 1.2 | `llm.py` (`LLM_PROVIDER`: gemini, openrouter, local, scripted; `serve_local`) |
| Prompts as versioned files with an owner | Lab 1.3, Code 1 | `prompts/extract.v1.md` to `v3`, `prompts/grounded.v1.md` (header with name, version, owner); loaded by `prompts.py` |
| Property tests for prompts | Lab 1.3, Code 2 | `tests/test_extract.py::test_prompt_has_an_owner_and_refuses_missing_values`; `tests/test_safety.py` (every reply carries the AI disclosure, the output check blocks a model-made approval) |
| Streaming and timeouts | Lab 1.4, Code 3 | `llm.py` (a timeout on every call; the planned-failure endpoint with `stream()` from the course); tool timeouts in `tools.py`, tested in `tests/test_workflows.py` |
| Retry, backoff and fallback | Lab 1.4, Code 4 | `llm._complete` (fallback models, waits between rounds), `LLM_FALLBACK=scripted` with `/health` `fallback_used` |

## Day 2: Structured data and tools

| Course item | Lab | Where in Moeen |
| :--- | :--- | :--- |
| One Pydantic schema per request type | Lab 2.1, Code 1 | `schemas.py` (8 modules plus policy question; the same models validate the forms) |
| JSON Schema response format | Lab 2.1, Code 2 | `extract.py` sends the schema as `response_format` |
| Parse and validate one reply | Lab 2.1, Code 3 | `extract.parse` |
| Valid rate and field accuracy over many messages | Lab 2.1, Code 4 | `evaluate.py`, category `extraction` (12 cases, 100% in run 2) |
| Validation error as a repair message, loop with a cap of 2 | Lab 2.2, Code 1 and 2 | `extract.feedback`, `extract.extract(repairs=2)`; `tests/test_extract.py` |
| Human queue for what still fails | Lab 2.2, Code 3 | `/queue` in `service.py`, staff queue page, PII masked |
| Tool definitions with validated arguments | Lab 2.3, Code 1 | `tools.py` |
| Tool errors and timeouts, tested | Lab 2.3, Code 2 | `erp.ToolError`, deadlines in `tools.py`; `tests/test_workflows.py` |
| Fixed workflow vs tool loop, compare and decide | Lab 2.4, Code 3 and 4 | `moeen.py` (fixed workflow per module); the reason is in the README, "Architecture & Key Design Choices" |
| Policy rules as code | Day 2 slides | `rules.py` (approvals, quotations, budget, leave, expenses, three-way match); `tests/test_rules.py` |

## Day 3: Grounded answers

| Course item | Lab | Where in Moeen |
| :--- | :--- | :--- |
| Load pages and normalise Arabic | Lab 3.1, Code 1 | `erp.pages`, `erp.normalise` (diacritics, tatweel, alef forms, taa marbuta, Arabic digits) |
| Chunk by section | Lab 3.1, Code 2 | `erp.chunk_by_section` (used by the assistant) |
| Fixed windows with overlap | Lab 3.1, Code 3 | `erp.chunk_fixed` (300 characters, 50 overlap), compared in [search_eval.md](search_eval.md) |
| Index and search in SQLite FTS5 | Lab 3.1, Code 4 | `tools/search_eval.py` (`FTS5` class), results in [search_eval.md](search_eval.md) |
| Search evaluation: hit@k and MRR | Lab 3.2, Code 1 | `tools/search_eval.py` → [search_eval.md](search_eval.md); `tests/test_course_measures.py` |
| Keyword search with BM25 | Lab 3.2, Code 2 | `erp.BM25` |
| Vectors and hybrid search with RRF | Lab 3.2, Code 3 | `erp.Vectors` (character n-grams), `erp.rrf`, `erp.Retriever` |
| Evaluation by language | Lab 3.2, Code 4 | [search_eval.md](search_eval.md), "By language" |
| Passages with identifiers | Lab 3.3, Code 1 | section refs such as `H01.1` on every chunk; `grounded.passages` |
| Answer and collect citations | Lab 3.3, Code 2 | `grounded.answer` |
| Citation checker (cited, exists, given, in force, supports) | Lab 3.3, Code 3 | `grounded.check`; `tests/test_grounded.py` |
| Superseded pages | Lab 3.3, Code 4 | `status` on each page; the retriever leaves superseded pages out, and the checker rejects a citation to them |
| Abstention threshold on both error rates | Lab 3.4 | `tools/abstention.py` → [abstention.md](abstention.md) (`MOEEN_ABSTAIN_BELOW=4.0`) |

## Day 4 and the capstone rubric

| Rubric item | Where in Moeen |
| :--- | :--- |
| Service and tests (25) | `service.py` (`/health`, `/ask`, plus the ERP endpoints), offline `pytest` |
| Structured output and tools (20) | `schemas.py`, `extract.py`, `tools.py`, `moeen.py` |
| Grounding and abstention (20) | `grounded.py`, `erp.Retriever`, [abstention.md](abstention.md), [search_eval.md](search_eval.md) |
| Evaluation (20) | `data/eval/golden.jsonl` (65 cases), `evaluate.py`, `runs.jsonl` (two measured runs, before and after one change) |
| Safety (15) | `erp.mask_pii`, `erp.instruction_like`, disclosure line, no message text in the log; `tests/test_safety.py` |
