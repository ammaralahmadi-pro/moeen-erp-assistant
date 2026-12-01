"""approvals.py: who must approve a record, and the review itself. Rules in code, never in the screen.

A form or Moeen submits a request and `rules.py` sets its status. Here the approver is decided from the same rules
(`approval_level` for purchases, the line manager for leave and expenses, the finance manager for held invoices),
and only that person can approve or reject it. The requester cannot approve their own record.
"""
from __future__ import annotations

import erp as E
import rules as R

# the record kinds in `erp.created` that wait for an approval, and the statuses that mean "waiting"
NEEDS_REVIEW = {"purchase_request", "leave_request", "expense_claim", "invoice"}
WAITING = {"submitted", "needs_exception", "on_hold"}
CEO = "E1001"
ROLE = {"line_manager": "Line manager", "finance_manager": "Finance manager",
        "procurement_committee_and_ceo": "Chief executive (and procurement committee)"}


class ReviewError(Exception):
    def __init__(self, message: str, code: int = 400):
        super().__init__(message)
        self.code = code


def find(erp: E.ERP, record_id: str) -> tuple[str, dict] | None:
    for kind, rows in erp.created.items():
        for rec in rows:
            if rec["id"] == record_id:
                return kind, rec
    return None


def approver_of(erp: E.ERP, kind: str, rec: dict) -> tuple[str, str] | None:
    """(employee id, role) of the person who approves this record, or None if it needs no approval."""
    if kind not in NEEDS_REVIEW or rec.get("status") not in WAITING:
        return None
    emp = erp.employees.get(rec.get("employee", ""), {})
    manager = emp.get("manager") or CEO
    if kind == "purchase_request":
        role, _ = R.approval_level(float(rec["request"]["estimated_total"]))
        who = {"line_manager": manager, "finance_manager": R.FINANCE_MANAGER,
               "procurement_committee_and_ceo": CEO}[role]
    elif kind == "expense_claim" and rec["status"] == "needs_exception":
        role, who = "finance_manager", R.FINANCE_MANAGER
    elif kind == "invoice":
        role, who = "finance_manager", R.FINANCE_MANAGER
    else:
        role, who = "line_manager", manager
    if who == rec.get("employee"):  # nobody approves their own request: go one level up
        who, role = (CEO, "procurement_committee_and_ceo") if who != CEO else (R.FINANCE_MANAGER, "finance_manager")
    return who, role


def review_state(erp: E.ERP, kind: str, rec: dict) -> str:
    if rec.get("review"):
        return "approved" if rec["review"]["action"] == "approve" else "rejected"
    return "pending" if approver_of(erp, kind, rec) else "none"


def review(erp: E.ERP, record_id: str, actor: str, action: str, note: str = "") -> dict:
    if action not in ("approve", "reject"):
        raise ReviewError("unknown action")
    hit = find(erp, record_id)
    if hit is None:
        raise ReviewError("record not found", 404)
    kind, rec = hit
    if rec.get("review"):
        raise ReviewError("this record was already reviewed", 409)
    who = approver_of(erp, kind, rec)
    if who is None:
        raise ReviewError("this record does not wait for an approval", 409)
    if actor != who[0]:
        raise ReviewError(f"only {erp.employees[who[0]]['name_en']} ({ROLE[who[1]]}) can review this record", 403)
    if action == "reject" and len(note.strip()) < 3:
        raise ReviewError("a rejection needs a reason")
    rec["review"] = {"action": action, "by": actor, "note": note.strip()[:300], "on": E.TODAY.isoformat()}
    return rec


def complete_task(erp: E.ERP, task_id: str, actor: str) -> dict:
    """Seed tasks live in erp.tasks, tasks made today in erp.created['task']. Only the owner closes a task."""
    seed = erp.tasks.get(task_id)
    if seed is not None:
        if seed["owner"] != actor:
            raise ReviewError("only the task owner can complete it", 403)
        seed["state"] = "done"
        return seed
    hit = find(erp, task_id)
    if hit is None or hit[0] != "task":
        raise ReviewError("task not found", 404)
    rec = hit[1]
    if rec.get("owner", rec.get("employee")) != actor:
        raise ReviewError("only the task owner can complete it", 403)
    rec["state"] = "done"
    return rec
