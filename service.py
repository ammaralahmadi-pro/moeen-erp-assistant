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

from fastapi import FastAPI, HTTPException, Query, Request
from pydantic import ValidationError
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

import erp as E
import approvals
import erp_views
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


MODULE_OF = {"purchasing": "purchase_request", "invoices": "invoice", "leave": "leave", "expenses": "expense",
             "it": "it_support", "rooms": "meeting", "tasks": "task", "letters": "correspondence"}


class Submit(BaseModel):
    employee_id: str = Field(pattern=EMPLOYEE)
    fields: dict = Field(default_factory=dict)


class ReviewReq(BaseModel):
    employee_id: str = Field(pattern=EMPLOYEE)
    action: str = Field(pattern="^(approve|reject)$")
    note: str = Field(default="", max_length=300)


class Actor(BaseModel):
    employee_id: str = Field(pattern=EMPLOYEE)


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
    app = FastAPI(title="Moeen", description="Enterprise ERP assistant (synthetic data)")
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

    def viewer(as_: str | None) -> str | None:
        return as_ if as_ and as_ in assistant.svc.employees else None

    def known(eid: str) -> str:
        if eid not in assistant.svc.employees:
            raise HTTPException(status_code=404, detail="unknown employee")
        return eid

    @app.get("/erp")
    def erp_overview(as_: str | None = Query(default=None, alias="as")) -> dict:
        """Dashboard numbers for the 8 modules, and how many records wait for this employee's approval."""
        who = viewer(as_)
        return {"company": assistant.svc.db["company_ar"], "today": assistant.svc.db["today"],
                "modules": erp_views.overview(assistant.svc, who),
                "inbox": len(erp_views.pending_for(assistant.svc, who)) if who else 0}

    @app.get("/erp/meta")
    def erp_meta() -> dict:
        """What the forms need: today's date and the lists to choose from (no IBANs, no grades)."""
        svc = assistant.svc
        return {"today": svc.db["today"],
                "employees": [{"id": e["id"], "name_ar": e["name_ar"], "name_en": e["name_en"]} for e in svc.employees.values()],
                "cost_centres": list(svc.cost_centres), "pos": list(svc.pos),
                "vendors": [{"id": v["id"], "name_ar": v["name_ar"], "name_en": v["name_en"]} for v in svc.vendors.values()],
                "rooms": [{"id": r["id"], "name_ar": r["name_ar"], "name_en": r["name_en"], "capacity": r["capacity"]} for r in svc.rooms.values()]}

    @app.get("/erp/record/{record_id}")
    def erp_record(record_id: str, as_: str | None = Query(default=None, alias="as")) -> dict:
        d = erp_views.detail(assistant.svc, record_id, viewer(as_))
        if d is None:
            raise HTTPException(status_code=404, detail="unknown record")
        return d

    @app.post("/erp/record/{record_id}/review")
    def erp_review(record_id: str, req: ReviewReq) -> dict:
        """Approve or reject. Only the approver the rules name can; the requester cannot approve their own."""
        known(req.employee_id)
        try:
            approvals.review(assistant.svc, record_id, req.employee_id, req.action, req.note)
        except approvals.ReviewError as e:
            raise HTTPException(status_code=e.code, detail=str(e))
        record({"id": uuid.uuid4().hex[:8], "ts": time.strftime("%Y-%m-%dT%H:%M:%S"), "employee": req.employee_id,
                "kind": "review", "status": req.action, "abstained": False, "citations": [], "flags": [],
                "via": "form", "ms": 0})
        return erp_views.detail(assistant.svc, record_id, req.employee_id)

    @app.post("/erp/record/{record_id}/complete")
    def erp_complete(record_id: str, req: Actor) -> dict:
        known(req.employee_id)
        try:
            approvals.complete_task(assistant.svc, record_id, req.employee_id)
        except approvals.ReviewError as e:
            raise HTTPException(status_code=e.code, detail=str(e))
        return erp_views.detail(assistant.svc, record_id, req.employee_id)

    @app.post("/erp/{module}/submit")
    def erp_submit(module: str, req: Submit) -> dict:
        """A form. Same models, same workflow and same rules.py as a message to the assistant."""
        if module not in MODULE_OF:
            raise HTTPException(status_code=404, detail="unknown module")
        known(req.employee_id)
        t0 = time.perf_counter()
        try:
            out = assistant.submit({**req.fields, "module": MODULE_OF[module]}, req.employee_id, lang="en")
        except ValidationError as e:
            raise HTTPException(status_code=422, detail=[{"field": ".".join(str(x) for x in err["loc"][1:]) or "request",
                                                          "message": err["msg"]} for err in e.errors()])
        dec = out["decision"] or {}
        record({"id": uuid.uuid4().hex[:8], "ts": time.strftime("%Y-%m-%dT%H:%M:%S"), "employee": req.employee_id,
                "kind": out["kind"], "status": dec.get("status"), "abstained": False, "citations": out["citations"],
                "flags": out["flags"], "via": "form", "ms": round((time.perf_counter() - t0) * 1000)})
        return {"answer": out["answer"], "status": dec.get("status"), "record_id": out["record_id"],
                "citations": out["citations"], "flags": out["flags"],
                "reasons": [{"rule": r["rule"], "text": r["en"]} for r in dec.get("reasons", [])]}

    @app.get("/erp/{module}")
    def erp_module(module: str, as_: str | None = Query(default=None, alias="as")) -> dict:
        v = erp_views.view(assistant.svc, module, viewer(as_))
        if v is None:
            raise HTTPException(status_code=404, detail="unknown module")
        return {"key": module, "title": erp_views.TITLES.get(module, "صندوق الاعتماد"), **v}

    @app.get("/employees")
    def employees() -> dict:
        """Names for the demo sign-in list. Synthetic data; no grade, manager or leave balances."""
        return {"items": [{"id": e["id"], "name_ar": e["name_ar"], "name_en": e["name_en"], "department": e["department"]}
                          for e in assistant.svc.employees.values()]}

    @app.get("/logs")
    def logs(limit: int = 50) -> dict:
        items = list(recent)[-max(1, min(limit, 200)):]
        return {"size": len(recent), "items": items}

    @app.get("/health")
    def health() -> dict:
        return {"status": "ok", "provider": settings.provider, "model": settings.model,
                "fallback_used": llm.FALLBACK_USED}

    per_minute = int(os.getenv("MOEEN_RATE_PER_MIN", "0"))   # 0 = off
    hits: dict[str, collections.deque] = {}

    def limited(request: Request) -> None:
        if per_minute <= 0:
            return
        who = (request.headers.get("x-forwarded-for") or (request.client.host if request.client else "?")).split(",")[0].strip()
        q = hits.setdefault(who, collections.deque())
        now = time.monotonic()
        while q and now - q[0] > 60:
            q.popleft()
        if len(q) >= per_minute:
            raise HTTPException(status_code=429, detail="كثرت الطلبات، حاول بعد دقيقة")
        q.append(now)

    @app.post("/ask", response_model=Reply)
    def ask(req: Ask, request: Request) -> Reply:
        limited(request)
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
                "chars": len(req.text), "via": "assistant", "ms": round((time.perf_counter() - t0) * 1000)})
        return Reply(answer=out["answer"], kind=out["kind"], citations=out["citations"], abstained=out["abstained"],
                     flags=out["flags"], disclosure=out["disclosure"],
                     status=(out["decision"] or {}).get("status"), record_id=out["record_id"])

    @app.get("/queue")
    def queue() -> dict:
        """What waits for a person, already masked."""
        return {"size": len(assistant.human_queue), "items": assistant.human_queue[-20:]}

    return app


app = make_app()
