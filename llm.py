"""llm.py: a provider-neutral model client, with a cache, a usage ledger and a token counter.

Adapted from the SDAIA Academy AE-203 course helpers (labs/llm.py). The scripted stand-in model is replaced by
Moeen's own rules in standin.py, so tests run offline on ERP requests.

    import llm
    resp = llm.complete([{"role": "user", "content": "Hello"}])
    print(llm.text(resp), resp.usage)

Providers (set LLM_PROVIDER in labs/.env):
    openrouter  free hosted open-weight models (the default when OPENROUTER_API_KEY is set)
    local       any OpenAI-compatible server: LOCAL_BASE_URL (Ollama, llama.cpp server, vLLM, LM Studio, LiteLLM,
                or the course's own stand-in server started by `serve_local()`)
    scripted    the course's scripted stand-in model: no key, no network. It imitates a model with rules so every
                cell runs offline; its answers are NOT a model's answers. Used when no key is set.

All three return the Chat Completions shape (an `openai` ChatCompletion object), so the code above them does not
change when the provider does.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import threading
import time
from dataclasses import dataclass, field
from datetime import date, timedelta
from pathlib import Path
from typing import Any, Iterator

try:
    from dotenv import load_dotenv

    load_dotenv(Path(__file__).resolve().parent / ".env")
except ImportError:  # python-dotenv is optional
    pass

ROOT = Path(__file__).resolve().parent
CACHE = ROOT / "cache"  # replayed responses (git-ignored)

PROVIDERS = {
    "openrouter": {"base_url": "https://openrouter.ai/api/v1", "key_env": "OPENROUTER_API_KEY",
                   "model": "google/gemma-4-31b-it:free"},
    "gemini": {"base_url": "https://generativelanguage.googleapis.com/v1beta/openai/", "key_env": "GEMINI_API_KEY",
               "model": None},  # Google AI Studio free key; the model is chosen by _gemini_model()
    "local": {"base_url": os.getenv("LOCAL_BASE_URL", "http://127.0.0.1:8765/v1"), "key_env": "LOCAL_API_KEY",
              "model": os.getenv("LOCAL_MODEL", "moeen-stand-in")},
    "scripted": {"base_url": None, "key_env": None, "model": "scripted-stand-in"},
}


def _gemini_models() -> list[str]:
    """GEMINI_MODEL if set; otherwise the plain gemini-N-flash models this key may use, newest first (the newest can be
    unstable or have no free quota, so complete() walks down the list on a 429, a 5xx or a 404)."""
    if os.getenv("GEMINI_MODEL"):
        return [x.strip() for x in os.environ["GEMINI_MODEL"].split(",") if x.strip()]  # "a,b,c": a first, then b, c
    try:
        from openai import OpenAI
        ids = [m.id.removeprefix("models/") for m in OpenAI(base_url=PROVIDERS["gemini"]["base_url"],
                                                             api_key=os.environ["GEMINI_API_KEY"]).models.list()]
        plain = sorted(((tuple(int(x) for x in m.group(1).split(".")), i) for i in ids
                        if (m := re.fullmatch(r"gemini-(\d+(?:\.\d+)?)-flash", i))), reverse=True)
        return [i for _, i in plain[:4]] or ["gemini-flash-latest"]
    except Exception:  # noqa: BLE001 - offline or no key: Google's moving alias for a current Flash
        return ["gemini-flash-latest"]


PROVIDER = os.getenv("LLM_PROVIDER") or ("openrouter" if os.getenv("OPENROUTER_API_KEY") else "scripted")
_GEMINI = _gemini_models() if PROVIDER == "gemini" else []
MODEL = os.getenv("LLM_MODEL") or (_GEMINI[0] if _GEMINI else PROVIDERS[PROVIDER]["model"])
FALLBACKS = [m for m in os.getenv("LLM_FALLBACKS", "google/gemma-4-26b-a4b-it:free,nvidia/nemotron-3-ultra-550b-a55b:free").split(",") if m]
USE_CACHE = os.getenv("LLM_CACHE", "1") == "1"
QUICK = os.getenv("MOEEN_QUICK", "0") == "1"


def pick(full, quick):
    """The small value in quick mode (MOEEN_QUICK=1), the full one otherwise."""
    return quick if QUICK else full


def check(cond: bool, msg: str) -> bool:
    print(("✅ " if cond else "❌ ") + msg)
    return bool(cond)


def describe() -> str:
    note = "  (scripted stand-in: rules, not a model)" if PROVIDER == "scripted" else ""
    return f"provider: {PROVIDER} | model: {MODEL}{note}"


# ------------------------------------------------------------------ the usage ledger
@dataclass
class Ledger:
    calls: int = 0
    cached: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    seconds: float = 0.0
    by_model: dict = field(default_factory=dict)

    def add(self, resp: Any, seconds: float, cached: bool) -> None:
        u = getattr(resp, "usage", None)
        i, o = (u.prompt_tokens, u.completion_tokens) if u else (0, 0)
        self.calls += 1
        self.cached += cached
        self.input_tokens += i
        self.output_tokens += o
        self.seconds += seconds
        m = self.by_model.setdefault(getattr(resp, "model", "?"), [0, 0, 0])
        m[0] += 1
        m[1] += i
        m[2] += o

    def reset(self) -> None:
        self.__init__()

    def cost(self, price_in: float, price_out: float) -> float:
        """Cost in the price's currency, prices per million tokens."""
        return (self.input_tokens * price_in + self.output_tokens * price_out) / 1e6

    def __str__(self) -> str:
        return (f"{self.calls} calls ({self.cached} from cache), {self.input_tokens:,} input and "
                f"{self.output_tokens:,} output tokens, {self.seconds:.1f} s")


LEDGER = Ledger()

# ------------------------------------------------------------------ tokens
_tokenizer = None
TOKENIZER_ID = os.getenv("LLM_TOKENIZER", "Qwen/Qwen3-0.6B")  # an open tokenizer file: a few MB, no model weights


def count_tokens(obj: Any) -> int:
    """Tokens of a string (or a JSON-able object) under an open tokenizer; offline, an estimate of chars / 3.5.

    Every model family has its own tokenizer: use this to compare texts, and the response's usage for billing."""
    global _tokenizer
    text = obj if isinstance(obj, str) else json.dumps(obj, ensure_ascii=False, default=str)
    if _tokenizer is None:
        try:
            from tokenizers import Tokenizer

            _tokenizer = Tokenizer.from_pretrained(TOKENIZER_ID)
        except Exception:  # noqa: BLE001 - offline or blocked
            _tokenizer = False
    return len(_tokenizer.encode(text).ids) if _tokenizer else round(len(text) / 3.5)


# ------------------------------------------------------------------ the client
_clients: dict[tuple, Any] = {}


def client(provider: str | None = None, timeout: float = 60, max_retries: int = 0):
    """An OpenAI SDK client pointed at the provider. The same class talks to every OpenAI-compatible server.

    Made once per provider and settings, then reused: its connection pool keeps the TCP and TLS connection open, so
    the second and later calls skip the set-up."""
    from openai import OpenAI

    p = PROVIDERS[provider or PROVIDER]
    if p["base_url"] is None:
        raise ValueError("the scripted provider has no client; call complete()")
    key = os.getenv(p["key_env"] or "", "") or "not-needed"
    k = (p["base_url"], key, timeout, max_retries)
    if k not in _clients:
        _clients[k] = OpenAI(base_url=p["base_url"], api_key=key, timeout=timeout, max_retries=max_retries)
    return _clients[k]


def _cache_key(payload: dict) -> Path:
    raw = json.dumps(payload, sort_keys=True, ensure_ascii=False, default=str)
    return CACHE / (hashlib.sha256(raw.encode()).hexdigest()[:24] + ".json")


_last_call = [0.0]


def _pace(provider: str) -> None:
    """Free tiers allow only a few requests a minute: keep a minimum gap between real calls (LLM_MIN_INTERVAL seconds;
    6 for Gemini, 0 elsewhere). Calls answered from the cache never wait."""
    gap = float(os.environ.get("LLM_MIN_INTERVAL", "6" if provider == "gemini" else "0"))
    wait = _last_call[0] + gap - time.monotonic()
    if wait > 0:
        time.sleep(wait)
    _last_call[0] = time.monotonic()


def _complete(messages: list[dict], *, model: str | None = None, provider: str | None = None, tools: list | None = None,
             response_format: dict | None = None, temperature: float = 0, max_tokens: int | None = None,
             timeout: float = 60, use_cache: bool | None = None, **extra):
    """One Chat Completions call through the configured provider. Returns an openai ChatCompletion.

    Identical requests are replayed from labs/cache/ (LLM_CACHE=0 turns that off). On a rate limit or a server error,
    the next model of LLM_FALLBACKS is tried once each."""
    from openai import APIStatusError, RateLimitError
    from openai.types.chat import ChatCompletion

    provider = provider or PROVIDER
    model = model or (MODEL if provider == PROVIDER else PROVIDERS[provider]["model"])
    kw = {k: v for k, v in dict(tools=tools, response_format=response_format, max_tokens=max_tokens, **extra).items()
          if v is not None}
    t0 = time.perf_counter()
    if provider == "scripted":
        resp = ChatCompletion.model_validate(scripted_reply(messages, model=model, **kw))
        LEDGER.add(resp, time.perf_counter() - t0, False)
        return resp
    payload = {"provider": provider, "model": model, "messages": messages, "temperature": temperature, **kw}
    path = _cache_key(payload)
    if (USE_CACHE if use_cache is None else use_cache) and path.exists():
        resp = ChatCompletion.model_validate_json(path.read_text(encoding="utf-8"))
        LEDGER.add(resp, 0.0, True)
        return resp
    c = client(provider, timeout=timeout)
    _pace(provider)
    others = FALLBACKS if provider == "openrouter" else (_GEMINI if provider == "gemini" else [])
    models = [model] + [m for m in others if m != model]
    rounds = int(os.environ.get("LLM_RETRY_ROUNDS", "1" if provider not in ("openrouter", "gemini") else "4"))
    for rnd in range(rounds):  # free models are rate limited in bursts: after a full pass, wait and try them again
        resp = None
        for i, m in enumerate(models):
            try:
                resp = c.chat.completions.create(model=m, messages=messages, temperature=temperature, **kw)
                break
            except (RateLimitError, APIStatusError) as e:
                status = getattr(e, "status_code", 0)
                if not (status == 429 or status >= 500 or (status == 404 and provider == "gemini")):
                    raise
                last = i == len(models) - 1
                if last and rnd == rounds - 1:
                    raise
                if not last:
                    print(f"   {m} answered {status}; trying {models[i + 1]}")
        if resp is not None:
            break
        wait = 15 * (rnd + 1)
        print(f"   every model is busy; waiting {wait}s (round {rnd + 1} of {rounds})")
        time.sleep(wait)
    LEDGER.add(resp, time.perf_counter() - t0, False)
    CACHE.mkdir(exist_ok=True)
    path.write_text(resp.model_dump_json(), encoding="utf-8")
    return resp


FALLBACK_USED = 0  # how many calls the scripted stand-in answered because the real provider failed (see /health)


def complete(messages: list[dict], *, model: str | None = None, provider: str | None = None, tools: list | None = None,
             response_format: dict | None = None, temperature: float = 0, max_tokens: int | None = None,
             timeout: float = 60, use_cache: bool | None = None, **extra):
    """`_complete`, plus an optional safety net for a public demo: with LLM_FALLBACK=scripted, a failed real-provider call
    (rate limit, quota, outage, bad key) is answered by the scripted stand-in instead of an error. Off by default, so the
    evaluation never mixes stand-in answers into a real-model score."""
    global FALLBACK_USED
    try:
        return _complete(messages, model=model, provider=provider, tools=tools, response_format=response_format,
                         temperature=temperature, max_tokens=max_tokens, timeout=timeout, use_cache=use_cache, **extra)
    except Exception as e:
        if (provider or PROVIDER) == "scripted" or os.environ.get("LLM_FALLBACK") != "scripted":
            raise
        from openai.types.chat import ChatCompletion
        FALLBACK_USED += 1
        print(f"   provider failed ({type(e).__name__}); answered by the scripted stand-in")
        kw = {k: v for k, v in dict(tools=tools, response_format=response_format, max_tokens=max_tokens, **extra).items()
              if v is not None}
        t0 = time.perf_counter()
        resp = ChatCompletion.model_validate(scripted_reply(messages, model="scripted-stand-in", **kw))
        LEDGER.add(resp, time.perf_counter() - t0, False)
        return resp


def text(resp: Any) -> str:
    """The text of a Chat Completions response ('' when it only calls tools)."""
    return resp.choices[0].message.content or ""


# ------------------------------------------------------------------ a local OpenAI-compatible server (Lab 1.2)
_servers: dict[int, Any] = {}


def serve_local(port: int = 8765) -> str:
    """Start the course's stand-in model behind an OpenAI-compatible HTTP API on localhost, in a background thread.

    It speaks the same protocol as Ollama, llama.cpp server or vLLM, so `complete(..., provider="local")` reaches it
    exactly as it would reach them. Nothing is downloaded. Returns the base URL."""
    if port in _servers:
        return f"http://127.0.0.1:{port}/v1"
    global Request  # FastAPI resolves the handler's annotations among this module's globals
    import uvicorn
    from fastapi import FastAPI, Request

    app = FastAPI()

    @app.get("/v1/models")
    def models():
        return {"object": "list", "data": [{"id": "moeen-stand-in", "object": "model", "owned_by": "moeen"}]}

    @app.post("/v1/chat/completions")
    async def chat(request: Request):
        body = await request.json()
        out = scripted_reply(body["messages"], model=body.get("model", "moeen-stand-in"),
                             tools=body.get("tools"), response_format=body.get("response_format"))
        out["usage"].pop("prompt_tokens_details", None)
        out["system_fingerprint"] = "local"
        return out

    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning"))
    th = threading.Thread(target=server.run, daemon=True)
    th.start()
    for _ in range(100):
        if server.started:
            break
        time.sleep(0.05)
    _servers[port] = server
    return f"http://127.0.0.1:{port}/v1"


# ------------------------------------------------------------------ a simulated slow endpoint (Lab 1.4)
class EndpointError(Exception):
    """An error from the simulated endpoint, with an HTTP-like status code."""

    def __init__(self, status: int, message: str):
        super().__init__(f"{status}: {message}")
        self.status = status


class SlowEndpoint:
    """A stand-in for a model API that is slow or failing in a planned way, so retries can be tested without a model.

    plan: one entry per call, in order: a number of seconds to wait before answering, or an int status code to fail
    with (429, 500, 503, 400). Calls past the end of the plan answer at once. `stream()` yields the answer word by
    word with `word_delay` seconds between words."""

    def __init__(self, plan: list, name: str = "primary", answer: str = "Purchase request PR-1001 is waiting for the finance manager."):
        self.plan, self.name, self.answer, self.calls = list(plan), name, answer, 0

    def __call__(self, prompt: str, timeout: float) -> str:
        step = self.plan[self.calls] if self.calls < len(self.plan) else 0.0
        self.calls += 1
        if isinstance(step, int) and step >= 400:
            raise EndpointError(step, {429: "rate limited", 400: "bad request"}.get(step, "server error"))
        wait = float(step)
        if wait > timeout:
            time.sleep(timeout)
            raise TimeoutError(f"{self.name} did not answer within {timeout} s")
        time.sleep(wait)
        return f"[{self.name}] {self.answer}"

    def stream(self, prompt: str, first_token_delay: float = 0.6, word_delay: float = 0.05) -> Iterator[str]:
        time.sleep(first_token_delay)
        for w in self.answer.split(" "):
            yield w + " "
            time.sleep(word_delay)


# ================================================================== the scripted stand-in model
def scripted_reply(messages: list[dict], model: str = "scripted-stand-in", **kw) -> dict:
    """Rules that imitate a model on Moeen's requests (standin.py). Not a model: used for offline tests only."""
    import standin

    return standin.reply(messages, model=model, **kw)
