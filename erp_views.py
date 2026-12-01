"""Screens of the ERP for the web UI: one view per module, built from the in-memory ERP.

Reads only; the writes go through Moeen.submit (rules.py) and approvals.py. Nothing here returns IBANs, grades or other
personal identifiers. Records created by a form or by the assistant (`erp.created`) show up in the matching module.
"""
from __future__ import annotations

import approvals as A
from moeen import STATUS_TEXT

MODULES = [  # (key, title)
    ("purchasing", "Purchasing"),
    ("invoices", "Invoices"),
    ("leave", "Leave"),
    ("expenses", "Expenses"),
    ("it", "IT support"),
    ("rooms", "Meeting rooms"),
    ("tasks", "Tasks"),
    ("letters", "Correspondence"),
]
TITLES = dict(MODULES)
KIND = {"purchasing": "purchase_request", "invoices": "invoice", "leave": "leave_request",
        "expenses": "expense_claim", "it": "ticket", "rooms": "booking", "tasks": "task", "letters": "letter"}
KIND_TITLE = {"purchase_request": "Purchase request", "invoice": "Invoice", "leave_request": "Leave request",
              "expense_claim": "Expense claim", "ticket": "IT ticket", "booking": "Room booking",
              "task": "Task", "letter": "Letter"}
CREATED_TITLE = {"purchasing": "Purchase requests", "invoices": "Registered invoices", "leave": "Leave requests",
                 "expenses": "Expense claims", "it": "IT tickets", "rooms": "New bookings",
                 "tasks": "New tasks", "letters": "Registered letters"}
STATUS_AR = {k: v[0] for k, v in STATUS_TEXT.items()}  # display text (English)
LABELS = {"item": "Item", "quantity": "Quantity", "estimated_total": "Estimated total", "cost_centre": "Cost centre", "vendor": "Vendor", "quotes": "Quotations", "invoice_number": "Invoice no.", "po": "PO", "invoice_date": "Invoice date", "subtotal": "Subtotal", "vat": "VAT", "total": "Total", "leave_type": "Leave type", "start": "From", "end": "To", "has_medical_report": "Medical report", "category": "Category", "amount": "Amount", "expense_date": "Expense date", "has_receipt": "Receipt", "nights": "Nights", "issue": "Issue", "scope": "Scope", "date": "Date", "duration_minutes": "Duration (min)", "attendees": "Attendees", "title": "Title", "owner": "Owner", "due": "Due", "direction": "Direction", "party": "Party", "subject": "Subject", "confidential": "Confidential", "needs_reply": "Needs reply", "room": "Room", "priority": "Priority"}
HIDE = {"id", "employee", "employee_id", "rules", "reasons", "facts", "module", "decision", "citations", "review",
        "status", "request", "iban", "lines", "state", "owner"}


def _money(x: float) -> str:
    return f"{x:,.0f}"


def _name(erp, eid: str | None) -> str:
    e = erp.employees.get(eid or "")
    return e["name_en"] if e else (eid or "-")


def _flat(rec: dict) -> dict:
    out = {}
    for k, v in rec.items():
        if k == "request" and isinstance(v, dict):
            out.update(_flat(v))
        elif k not in HIDE and not isinstance(v, (dict, list)) and v not in (None, ""):
            out[k] = v
    return out


def _fmt(v) -> str:
    if isinstance(v, bool):
        return "Yes" if v else "No"
    if isinstance(v, float) and v.is_integer():
        return f"{int(v):,}"
    return str(v)


def _details(rec: dict) -> str:
    return ", ".join(f"{LABELS.get(k, k)}: {_fmt(v)}" for k, v in _flat(rec).items())[:150]


def _row(erp, kind: str, rec: dict, viewer: str | None) -> dict:
    appr = A.approver_of(erp, kind, rec)
    state = A.review_state(erp, kind, rec)
    return {"_rid": rec["id"], "id": rec["id"], "employee": _name(erp, rec.get("employee")),
            "details": _details(rec), "status": STATUS_AR.get(rec.get("status"), rec.get("status", "-")),
            "status_code": rec.get("status"), "approval": state,
            "approver": _name(erp, appr[0]) if appr else "",
            "state": "done" if rec.get("state") == "done" else "open",
            "can_review": bool(appr and viewer == appr[0] and state == "pending"),
            "can_complete": kind == "task" and rec.get("state") != "done" and viewer == rec.get("owner")}


COLS = [["id", "No."], ["employee", "Requester"], ["details", "Details"], ["status", "Decision", "status"],
        ["approval", "Approval", "approval"]]


def _created(erp, module: str, viewer: str | None) -> dict:
    kind = KIND[module]
    rows = [_row(erp, kind, r, viewer) for r in reversed(erp.created.get(kind, []))]
    cols = COLS if kind in A.NEEDS_REVIEW else COLS[:4]
    if kind == "task":
        cols = COLS[:3] + [["state", "Progress", "state"]]
    return {"title": CREATED_TITLE[module], "columns": cols, "rows": rows, "filter": "status",
            "empty": "No records yet. Add one with the button or ask Moeen, and it appears here."}


def _po_total(po: dict) -> float:
    return sum(l["qty"] * l["unit_price"] for l in po["lines"])


def pending_for(erp, viewer: str) -> list[dict]:
    out = []
    for kind in A.NEEDS_REVIEW:
        for rec in erp.created.get(kind, []):
            appr = A.approver_of(erp, kind, rec)
            if appr and appr[0] == viewer and A.review_state(erp, kind, rec) == "pending":
                row = _row(erp, kind, rec, viewer)
                row["kind"] = KIND_TITLE[kind]
                out.append(row)
    return out


def view(erp, module: str, viewer: str | None = None) -> dict | None:
    today = erp.db["today"]
    if module == "inbox":
        rows = pending_for(erp, viewer or "")
        return {"summary": [["Waiting for your approval", len(rows)]],
                "tables": [{"title": "Requests waiting for your approval", "rows": rows,
                            "columns": [["id", "No."], ["kind", "Type"], ["employee", "Requester"],
                                        ["details", "Details"], ["status", "Decision", "status"]],
                            "empty": "Nothing is waiting for your approval."}]}
    if module == "purchasing":
        ccs = [{"id": c["id"], "budget": _money(c["budget"]), "spent": _money(c["spent"]),
                "committed": _money(c["committed"]), "left": _money(c["budget"] - c["spent"] - c["committed"])}
               for c in erp.cost_centres.values()]
        pos = [{"_rid": p["id"], "id": p["id"], "vendor": erp.vendors[p["vendor"]]["name_en"], "cc": p["cost_centre"],
                "issued": p["issued"], "total": _money(_po_total(p)), "lines": len(p["lines"])}
               for p in erp.pos.values()]
        return {"summary": [["Purchase orders", len(pos)], ["Vendors", len(erp.vendors)],
                            ["New purchase requests", len(erp.created.get("purchase_request", []))]],
                "tables": [
                    _created(erp, module, viewer),
                    {"title": "Purchase orders", "rows": pos,
                     "columns": [["id", "PO"], ["vendor", "Vendor"], ["cc", "Cost centre"], ["issued", "Date"],
                                 ["total", "Total (SAR)"]]},
                    {"title": "Cost centre budgets", "rows": ccs,
                     "columns": [["id", "Centre"], ["budget", "Budget"], ["spent", "Spent"],
                                 ["committed", "Committed"], ["left", "Available"]]}]}
    if module == "invoices":
        rows = []
        for p in erp.pos.values():
            r = erp.receipts.get(p["id"])
            ordered = sum(l["qty"] for l in p["lines"])
            got = sum(l["qty"] for l in r["lines"]) if r else 0
            state = "Not received" if not r else ("Matched" if got == ordered else "Short")
            rows.append({"_rid": p["id"], "id": p["id"], "vendor": erp.vendors[p["vendor"]]["name_en"],
                         "ordered": ordered, "got": got, "match": state,
                         "terms": f'{erp.vendors[p["vendor"]]["payment_terms_days"]} days'})
        ok = sum(1 for r in rows if r["match"] == "Matched")
        return {"summary": [["Matched to receipt", ok], ["Need review", len(rows) - ok],
                            ["Registered invoices", len(erp.created.get("invoice", []))]],
                "tables": [_created(erp, module, viewer),
                           {"title": "Purchase order vs goods receipt", "rows": rows,
                            "columns": [["id", "PO"], ["vendor", "Vendor"], ["ordered", "Ordered"],
                                        ["got", "Received"], ["match", "Status"], ["terms", "Payment terms"]]}]}
    if module == "leave":
        rows = [{"id": e["id"], "name": e["name_en"], "dep": e["department"], "annual": e["annual_used_2026"],
                 "emergency": e["emergency_used_2026"], "joined": e["joined"]} for e in erp.employees.values()]
        return {"summary": [["Employees", len(rows)], ["Annual leave days used", sum(r["annual"] for r in rows)],
                            ["New requests", len(erp.created.get("leave_request", []))]],
                "tables": [_created(erp, module, viewer),
                           {"title": "Leave used in 2026", "rows": rows,
                            "columns": [["id", "No."], ["name", "Employee"], ["dep", "Department"],
                                        ["annual", "Annual used"], ["emergency", "Emergency used"],
                                        ["joined", "Joined"]]}]}
    if module in ("expenses", "it"):
        t = _created(erp, module, viewer)
        return {"summary": [["Records", len(t["rows"])],
                            ["Waiting for approval", sum(1 for r in t["rows"] if r["approval"] == "pending")]],
                "tables": [t]}
    if module == "rooms":
        rows = []
        for r in erp.rooms.values():
            for b in r["bookings"]:
                rows.append({"room": r["name_en"], "cap": r["capacity"], "date": b["date"],
                             "time": f'{b["start"]} - {b["end"]}'})
        rooms = [{"id": r["id"], "name": r["name_en"], "cap": r["capacity"], "n": len(r["bookings"])}
                 for r in erp.rooms.values()]
        return {"summary": [["Rooms", len(rooms)], ["Existing bookings", len(rows)],
                            ["New bookings", len(erp.created.get("booking", []))]],
                "tables": [_created(erp, module, viewer),
                           {"title": "Rooms", "rows": rooms,
                            "columns": [["id", "No."], ["name", "Room"], ["cap", "Capacity"], ["n", "Bookings"]]},
                           {"title": "Existing bookings", "rows": sorted(rows, key=lambda r: (r["date"], r["time"])),
                            "columns": [["room", "Room"], ["date", "Date"], ["time", "Time"]]}]}
    if module == "tasks":
        rows = [{"_rid": t["id"], "id": t["id"], "title": t["title"], "owner": _name(erp, t["owner"]),
                 "due": t["due"] + (" (overdue)" if t["state"] == "open" and t["due"] < today else ""),
                 "late": t["state"] == "open" and t["due"] < today,
                 "state": t["state"], "can_complete": t["state"] == "open" and viewer == t["owner"]}
                for t in erp.tasks.values()]
        late = sum(1 for r in rows if r["late"])
        return {"summary": [["Open tasks", sum(1 for r in rows if r["state"] == "open")], ["Overdue", late],
                            ["New tasks", len(erp.created.get("task", []))]],
                "tables": [_created(erp, module, viewer),
                           {"title": "Tasks", "rows": rows, "filter": "state",
                            "columns": [["id", "No."], ["title", "Task"], ["owner", "Owner"],
                                        ["due", "Due"], ["state", "Status", "state"]]}]}
    if module == "letters":
        c = erp.db["correspondence"]
        t = _created(erp, module, viewer)
        return {"summary": [["Incoming this year", c["IN"]], ["Outgoing this year", c["OUT"]],
                            ["Registered today", len(t["rows"])]], "tables": [t]}
    return None


def overview(erp, viewer: str | None = None) -> list[dict]:
    return [{"key": key, "title": title, "summary": view(erp, key, viewer)["summary"]} for key, title in MODULES]


# ------------------------------------------------------------------ one record, for the drawer
def detail(erp, record_id: str, viewer: str | None = None) -> dict | None:
    blank = {"employee": "", "status": "", "status_ar": "", "rules": [], "approver": None, "review": None,
             "can_review": False, "can_complete": False, "done": False}
    hit = A.find(erp, record_id)
    if hit:
        kind, rec = hit
        appr = A.approver_of(erp, kind, rec)
        fields = [[LABELS.get(k, k), _fmt(v)] for k, v in _flat(rec).items()]
        for ln in (rec.get("request") or {}).get("lines", []) or []:
            fields.append(["Line", f'{ln["item"]} × {ln["qty"]} at {ln["unit_price"]}'])
        if rec.get("owner"):
            fields.append(["Owner", _name(erp, rec["owner"])])
        review = rec.get("review")
        return {**blank, "id": rec["id"], "kind": KIND_TITLE[kind], "employee": _name(erp, rec.get("employee")),
                "status": rec.get("status"), "status_ar": STATUS_AR.get(rec.get("status"), ""),
                "fields": fields, "rules": [{"rule": r["rule"], "text": r["en"]} for r in rec.get("reasons", [])],
                "approver": {"name": _name(erp, appr[0]), "role": A.ROLE[appr[1]]} if appr else None,
                "review": {"action": review["action"], "by": _name(erp, review["by"]), "note": review["note"],
                           "on": review["on"]} if review else None,
                "can_review": bool(appr and viewer == appr[0] and not review),
                "can_complete": kind == "task" and rec.get("state") != "done" and viewer == rec.get("owner"),
                "done": rec.get("state") == "done"}
    if record_id in erp.pos:
        p = erp.pos[record_id]
        r = erp.receipts.get(record_id)
        fields = [["Vendor", erp.vendors[p["vendor"]]["name_en"]], ["Cost centre", p["cost_centre"]],
                  ["Date", p["issued"]], ["Total", _money(_po_total(p)) + " SAR"]]
        recv = {x["item"]: x["qty"] for x in (r["lines"] if r else [])}
        for ln in p["lines"]:
            fields.append(["Line", f'{ln["item"]} × {ln["qty"]} at {ln["unit_price"]:,.0f} (received {recv.get(ln["item"], 0)})'])
        return {**blank, "id": record_id, "kind": "Purchase order", "fields": fields}
    if record_id in erp.tasks:
        t = erp.tasks[record_id]
        return {**blank, "id": record_id, "kind": "Task", "done": t["state"] == "done",
                "fields": [["Task", t["title"]], ["Owner", _name(erp, t["owner"])], ["Due", t["due"]],
                           ["Status", "Done" if t["state"] == "done" else "Open"]],
                "can_complete": t["state"] == "open" and viewer == t["owner"]}
    return None
