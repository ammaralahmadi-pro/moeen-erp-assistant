"""Moeen as a web service (adapted from the AE-203 capstone starter).

    uv run uvicorn service:app        # http://127.0.0.1:8000/docs

Settings come from the environment (see Settings); nothing is hard-coded. The employee id stands in for the signed-in
user that a real ERP would pass; it is never taken from the message text.
"""
from __future__ import annotations

import collections
import json
import logging
import os
import time
import uuid
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

import erp as E
import llm
from moeen import Moeen
from schemas import EMPLOYEE


log = logging.getLogger("moeen")
STATIC = Path(__file__).resolve().parent / "static"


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


class Register(BaseModel):
    name_ar: str = Field(min_length=2, max_length=60)
    department: str = Field(default="عام", min_length=1, max_length=40)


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
    # One line per request: what happened, never the message text (it may hold personal data).
    # Kept in memory for /logs, and appended to MOEEN_LOG_FILE when that is set.
    recent: collections.deque = collections.deque(maxlen=200)
    log_file = os.getenv("MOEEN_LOG_FILE")

    def record(entry: dict) -> None:
        recent.append(entry)
        log.info(json.dumps(entry, ensure_ascii=False))
        if log_file:
            with open(log_file, "a", encoding="utf-8") as f:
                f.write(json.dumps(entry, ensure_ascii=False) + "\n")

    app.mount("/static", StaticFiles(directory=STATIC), name="static")

    def page(name: str):
        def view() -> FileResponse:
            return FileResponse(STATIC / name, media_type="text/html; charset=utf-8")
        return view

    for path, name in (("/", "index.html"), ("/login", "login.html"), ("/queue-page", "queue.html"),
                       ("/logs-page", "logs.html"), ("/about", "about.html")):
        app.add_api_route(path, page(name), methods=["GET"], include_in_schema=False)

    @app.get("/employees")
    def employees() -> dict:
        """Names for the demo sign-in list. Synthetic data; no grade, manager or leave balances."""
        return {"items": [{"id": e["id"], "name_ar": e["name_ar"], "department": e["department"]}
                          for e in assistant.svc.employees.values()]}

    @app.post("/register")
    def register(req: Register) -> dict:
        """Demo sign-up: adds a low-grade employee to the in-memory ERP so /ask works for them. No password."""
        emps = assistant.svc.employees
        if len(emps) >= 60:
            raise HTTPException(status_code=429, detail="demo registration limit reached")
        new_id = f"E{2000 + len(emps)}"
        emps[new_id] = {"id": new_id, "name_en": new_id, "name_ar": req.name_ar.strip(), "grade": 3,
                        "department": req.department.strip(), "manager": "E1001", "joined": "2026-01-01",
                        "annual_used_2026": 0, "emergency_used_2026": 0}
        return {"id": new_id, "name_ar": req.name_ar.strip(), "department": req.department.strip()}

    @app.get("/logs")
    def logs(limit: int = 50) -> dict:
        items = list(recent)[-max(1, min(limit, 200)):]
        return {"size": len(recent), "items": items}

    @app.get("/health")
    def health() -> dict:
        return {"status": "ok", "provider": settings.provider, "model": settings.model}

    @app.post("/ask", response_model=Reply)
    def ask(req: Ask) -> Reply:
        t0 = time.perf_counter()
        rid = uuid.uuid4().hex[:8]
        try:
            out = assistant.answer(req.text, req.employee_id, req.received)
        except Exception as e:
            record({"id": rid, "ts": time.strftime("%Y-%m-%dT%H:%M:%S"), "employee": req.employee_id,
                    "error": type(e).__name__, "ms": round((time.perf_counter() - t0) * 1000)})
            raise
        record({"id": rid, "ts": time.strftime("%Y-%m-%dT%H:%M:%S"), "employee": req.employee_id,
                "kind": out["kind"], "status": (out["decision"] or {}).get("status"),
                "abstained": out["abstained"], "citations": out["citations"], "flags": out["flags"],
                "chars": len(req.text), "ms": round((time.perf_counter() - t0) * 1000)})
        return Reply(answer=out["answer"], kind=out["kind"], citations=out["citations"], abstained=out["abstained"],
                     flags=out["flags"], disclosure=out["disclosure"],
                     status=(out["decision"] or {}).get("status"), record_id=out["record_id"])

    @app.get("/queue")
    def queue() -> dict:
        """What waits for a person, already masked."""
        return {"size": len(assistant.human_queue), "items": assistant.human_queue[-20:]}

    return app


app = make_app()
