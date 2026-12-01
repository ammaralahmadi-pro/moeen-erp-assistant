"""tools.py: the ERP services as tools (Day 2): a typed argument model per tool, a definition the model can read, and
one `call` that validates, runs with a timeout and turns every outcome into a JSON string.

The model never touches the ERP. Every call passes through `Toolbox.call`, which a test can drive without a model.
"""
from __future__ import annotations

import concurrent.futures as cf
import datetime as dt
import json

from pydantic import BaseModel, Field, ValidationError

import erp as E
from schemas import COST_CENTRE, EMPLOYEE, PO_NUMBER


class CostCentreArgs(BaseModel):
    cost_centre: str = Field(pattern=COST_CENTRE, description="Such as CC-IT")


class SupplierArgs(BaseModel):
    query: str = Field(min_length=2, max_length=80, description="Supplier id (V-201) or part of its name")


class PoArgs(BaseModel):
    po: str = Field(pattern=PO_NUMBER, description="Such as PO-5001")


class EmployeeArgs(BaseModel):
    employee_id: str = Field(pattern=EMPLOYEE, description="Such as E1007")


class DayArgs(BaseModel):
    date: dt.date


class RecordArgs(BaseModel):
    record: dict = Field(description="The validated request and the decision, as stored in the ERP")


def tool_def(name: str, description: str, model: type[BaseModel]) -> dict:
    return {"type": "function", "function": {"name": name, "description": description,
                                             "parameters": model.model_json_schema()}}


SPEC = {  # name: (argument model, description, the ERP method, how to pass the arguments)
    "get_budget": (CostCentreArgs, "A cost centre's annual budget, spent, committed and available amounts in SAR.",
                   lambda svc, a: svc.budget(a.cost_centre)),
    "find_supplier": (SupplierArgs, "One supplier by id or part of its English or Arabic name: status, IBAN, terms.",
                      lambda svc, a: svc.vendor(a.query)),
    "get_purchase_order": (PoArgs, "A purchase order: supplier, cost centre and lines with quantities and prices.",
                           lambda svc, a: svc.purchase_order(a.po)),
    "get_goods_receipt": (PoArgs, "What was received against a purchase order, line by line.",
                          lambda svc, a: svc.goods_receipt(a.po)),
    "get_employee": (EmployeeArgs, "An employee's grade, department, manager, join date and 2026 leave used.",
                     lambda svc, a: svc.employee(a.employee_id)),
    "create_purchase_request": (RecordArgs, "Submit a purchase request. Returns its PR number.",
                                lambda svc, a: svc.create_purchase_request(a.record)),
    "register_invoice": (RecordArgs, "Register a supplier invoice with its match result. Returns its number.",
                         lambda svc, a: svc.create_invoice_record(a.record)),
    "create_leave_request": (RecordArgs, "Submit a leave request. Returns its LV number.",
                             lambda svc, a: svc.create_leave_request(a.record)),
    "create_expense_claim": (RecordArgs, "Submit an expense claim. Returns its EX number.",
                             lambda svc, a: svc.create_expense_claim(a.record)),
    "list_rooms": (DayArgs, "Every meeting room with its capacity and its bookings on one day.",
                   lambda svc, a: {"rooms": svc.rooms_on(a.date.isoformat())}),
    "book_room": (RecordArgs, "Book a room: record holds room, date, start and end. Returns its BK number.",
                  lambda svc, a: svc.book_room(a.record)),
    "create_ticket": (RecordArgs, "Open an IT support ticket. Returns its IT number.",
                      lambda svc, a: svc.create_ticket(a.record)),
    "create_task": (RecordArgs, "Create a task with an owner and a due date. Returns its T number.",
                    lambda svc, a: svc.create_task(a.record)),
    "register_letter": (RecordArgs, "Register an incoming or outgoing letter. Returns its IN- or OUT- number.",
                        lambda svc, a: svc.register_letter(a.record)),
}
TOOLS = [tool_def(name, desc, model) for name, (model, desc, _) in SPEC.items()]


class Toolbox:
    """Runs tools against one ERP. A call that takes longer than `timeout` seconds counts as failed."""

    def __init__(self, svc: E.ERP | None = None, timeout: float = 1.0):
        self.svc = svc or E.ERP()
        self.timeout = timeout
        self.calls: list[dict] = []

    def call(self, name: str, arguments: str | dict) -> dict:
        """The result of one tool call as a dict; {"error": ...} for every failure, never an exception."""
        result = self._call(name, arguments)
        self.calls.append({"name": name, "arguments": arguments if isinstance(arguments, dict) else
                           _loads(arguments), "result": result})
        return result

    def _call(self, name: str, arguments: str | dict) -> dict:
        if name not in SPEC:
            return {"error": f"unknown tool {name!r}; use one of {', '.join(SPEC)}"}
        try:
            raw = arguments if isinstance(arguments, dict) else json.loads(arguments or "{}")
        except json.JSONDecodeError as e:
            return {"error": f"arguments are not valid JSON: {e}"}
        model, _, run = SPEC[name]
        try:
            args = model.model_validate(raw)
        except ValidationError as e:
            return {"error": "invalid arguments: " + "; ".join(
                f"{'.'.join(map(str, x['loc']))}: {x['msg']}" for x in e.errors())}
        ex = cf.ThreadPoolExecutor(1)  # not "with": leaving a with block waits for the slow call to end
        fut = ex.submit(run, self.svc, args)
        try:
            return dict(fut.result(timeout=self.timeout))
        except cf.TimeoutError:
            return {"error": f"{name} did not answer within {self.timeout} s", "timeout": True}
        except E.ToolError as e:
            return {"error": str(e)}
        finally:
            ex.shutdown(wait=False)


def _loads(s: str) -> dict:
    try:
        return json.loads(s or "{}")
    except json.JSONDecodeError:
        return {"raw": s}
