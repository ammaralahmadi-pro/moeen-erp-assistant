"""Public-demo safety nets: scripted fallback when the real provider fails, and the optional rate limit."""
import os
import sys
from pathlib import Path

os.environ["LLM_PROVIDER"] = "scripted"
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

import llm  # noqa: E402
import service  # noqa: E402

MSG = [{"role": "user", "content": "مرحبا"}]


def boom(*a, **k):
    raise RuntimeError("quota exhausted")


def test_fallback_off_by_default(monkeypatch):
    monkeypatch.delenv("LLM_FALLBACK", raising=False)
    monkeypatch.setattr(llm, "_complete", boom)
    with pytest.raises(RuntimeError):
        llm.complete(MSG, provider="gemini")


def test_fallback_answers_with_stand_in(monkeypatch):
    monkeypatch.setenv("LLM_FALLBACK", "scripted")
    monkeypatch.setattr(llm, "_complete", boom)
    before = llm.FALLBACK_USED
    resp = llm.complete(MSG, provider="gemini")
    assert resp.choices
    assert llm.FALLBACK_USED == before + 1


def test_health_reports_fallback_count():
    c = TestClient(service.make_app(service.Settings(provider="scripted", model="scripted-stand-in")))
    assert "fallback_used" in c.get("/health").json()


def test_rate_limit(monkeypatch):
    monkeypatch.setenv("MOEEN_RATE_PER_MIN", "2")
    c = TestClient(service.make_app(service.Settings(provider="scripted", model="scripted-stand-in")))
    body = {"text": "كم رصيد إجازتي؟", "employee_id": "E1007"}
    codes = [c.post("/ask", json=body).status_code for _ in range(3)]
    assert codes[:2] == [200, 200] and codes[2] == 429
