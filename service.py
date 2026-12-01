"""Moeen as a web service (adapted from the AE-203 capstone starter).

    uv run uvicorn service:app        # http://127.0.0.1:8000/docs

Settings come from the environment (see Settings); nothing is hard-coded. The employee id stands in for the signed-in
user that a real ERP would pass; it is never taken from the message text.
"""
from __future__ import annotations

import os

from fastapi import FastAPI
from pydantic import BaseModel, Field

import erp as E
import llm
from moeen import Moeen
from schemas import EMPLOYEE


class Settings(BaseModel):
    provider: str
    model: str
    tool_timeout: float = 1.0
    abstain_below: float = 4.0
    slow_services: tuple[str, ...] = ()  # for tests and the defence: ERP services that answer late

    @classmethod
    def from_env(cls) -> "Settings":
        return cls(provider=os.getenv("LLM_PROVIDER", llm.PROVIDER), model=os.getenv("LLM_MODEL", llm.MODEL),
                   tool_timeout=float(os.getenv("MOEEN_TOOL_TIMEOUT", "1.0")),
                   abstain_below=float(os.getenv("MOEEN_ABSTAIN_BELOW", "4.0")),
                   slow_services=tuple(s for s in os.getenv("MOEEN_SLOW_SERVICES", "").split(",") if s))


class Ask(BaseModel):
    text: str = Field(min_length=1, max_length=2000)
    employee_id: str = Field(default="E1007", pattern=EMPLOYEE)
    received: str | None = Field(default=None, pattern=r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$")


class Reply(BaseModel):
    answer: str
    kind: str
    citations: list[str]
    abstained: bool
    flags: list[str]
    disclosure: str
    status: str | None = None
    record_id: str | None = None


def build_assistant(settings: Settings) -> Moeen:
    m = Moeen(provider=settings.provider, svc=E.ERP(slow=settings.slow_services, slow_seconds=2.0))
    m.TOOL_TIMEOUT = settings.tool_timeout
    m.grounded.ABSTAIN_BELOW = settings.abstain_below
    return m


def make_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings.from_env()
    assistant = build_assistant(settings)
    app = FastAPI(title="Moeen", description="Rawasi Trading Co.'s ERP assistant (synthetic data)")

    @app.get("/health")
    def health() -> dict:
        return {"status": "ok", "provider": settings.provider, "model": settings.model}

    @app.post("/ask", response_model=Reply)
    def ask(req: Ask) -> Reply:
        out = assistant.answer(req.text, req.employee_id, req.received)
        return Reply(answer=out["answer"], kind=out["kind"], citations=out["citations"], abstained=out["abstained"],
                     flags=out["flags"], disclosure=out["disclosure"],
                     status=(out["decision"] or {}).get("status"), record_id=out["record_id"])

    @app.get("/queue")
    def queue() -> dict:
        """What waits for a person, already masked."""
        return {"size": len(assistant.human_queue), "items": assistant.human_queue[-20:]}

    return app


app = make_app()
