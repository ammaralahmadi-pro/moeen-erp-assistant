"""Screens of the ERP for the web UI: one view per module, built from the in-memory ERP.

Reads only; the writes go through Moeen.submit (rules.py) and approvals.py. Nothing here returns IBANs, grades or other
personal identifiers. Records created by a form or by the assistant (`erp.created`) show up in the matching module.
"""
from __future__ import annotations

import approvals as A
from moeen import STATUS_TEXT

MODULES = [  # (key, Arabic title)
    ("purchasing", "الشراء"),
    ("invoices", "الفواتير"),
    ("leave", "الإجازات"),
    ("expenses", "المصروفات"),
    ("it", "الدعم الفني"),
    ("rooms", "القاعات"),
    ("tasks", "المهام"),
    ("letters", "الصادر والوارد"),
]
TITLES = dict(MODULES)
KIND = {"purchasing": "purchase_request", "invoices": "invoice", "leave": "leave_request",
        "expenses": "expense_claim", "it": "ticket", "rooms": "booking", "tasks": "task", "letters": "letter"}
KIND_TITLE = {"purchase_request": "طلب شراء", "invoice": "فاتورة", "leave_request": "طلب إجازة",
              "expense_claim": "مطالبة مصروفات", "ticket": "تذكرة دعم فني", "booking": "حجز قاعة",
              "task": "مهمة", "letter": "مراسلة"}
CREATED_TITLE = {"purchasing": "طلبات الشراء", "invoices": "الفواتير المسجّلة", "leave": "طلبات الإجازة",
                 "expenses": "مطالبات المصروفات", "it": "تذاكر الدعم الفني", "rooms": "الحجوزات الجديدة",
                 "tasks": "المهام الجديدة", "letters": "المراسلات المسجّلة"}
STATUS_AR = {k: v[1] for k, v in STATUS_TEXT.items()}
LABELS = {"item": "الصنف", "quantity": "الكمية", "estimated_total": "الإجمالي التقديري", "cost_centre": "مركز التكلفة",
          "vendor": "المورد", "quotes": "عروض الأسعار", "invoice_number": "رقم الفاتورة", "po": "أمر الشراء",
          "invoice_date": "تاريخ الفاتورة", "subtotal": "قبل الضريبة", "vat": "الضريبة", "total": "الإجمالي",
          "leave_type": "نوع الإجازة", "start": "من", "end": "إلى", "has_medical_report": "تقرير طبي",
          "category": "الفئة", "amount": "المبلغ", "expense_date": "تاريخ المصروف", "has_receipt": "إيصال",
          "nights": "الليالي", "issue": "المشكلة", "scope": "النطاق", "date": "التاريخ", "duration_minutes": "المدة (دقيقة)",
          "attendees": "الحضور", "title": "العنوان", "owner": "المسؤول", "due": "الاستحقاق", "direction": "الاتجاه",
          "party": "الجهة", "subject": "الموضوع", "confidential": "سري", "needs_reply": "يحتاج رد", "room": "القاعة",
          "priority": "الأولوية"}
HIDE = {"id", "employee", "employee_id", "rules", "reasons", "facts", "module", "decision", "citations", "review",
        "status", "request", "iban", "lines", "state", "owner"}


def _money(x: float) -> str:
    return f"{x:,.0f}"


def _name(erp, eid: str | None) -> str:
    e = erp.employees.get(eid or "")
    return e["name_ar"] if e else (eid or "-")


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
        return "نعم" if v else "لا"
    if isinstance(v, float) and v.is_integer():
        return f"{int(v):,}"
    return str(v)


def _details(rec: dict) -> str:
    return "، ".join(f"{LABELS.get(k, k)}: {_fmt(v)}" for k, v in _flat(rec).items())[:150]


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


COLS = [["id", "الرقم"], ["employee", "مقدّم الطلب"], ["details", "التفاصيل"], ["status", "القرار", "status"],
        ["approval", "الاعتماد", "approval"]]


def _created(erp, module: str, viewer: str | None) -> dict:
    kind = KIND[module]
    rows = [_row(erp, kind, r, viewer) for r in reversed(erp.created.get(kind, []))]
    cols = COLS if kind in A.NEEDS_REVIEW else COLS[:4]
    if kind == "task":
        cols = COLS[:3] + [["state", "الإنجاز", "state"]]
    return {"title": CREATED_TITLE[module], "columns": cols, "rows": rows, "filter": "status",
            "empty": "ما فيه سجلات بعد. أضف من الزر أو اطلب من مُعين وتظهر هنا."}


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
        return {"summary": [["بانتظار اعتمادك", len(rows)]],
                "tables": [{"title": "طلبات تنتظر اعتمادك", "rows": rows,
                            "columns": [["id", "الرقم"], ["kind", "النوع"], ["employee", "مقدّم الطلب"],
                                        ["details", "التفاصيل"], ["status", "القرار", "status"]],
                            "empty": "ما عندك طلبات تنتظر اعتمادك."}]}
    if module == "purchasing":
        ccs = [{"id": c["id"], "budget": _money(c["budget"]), "spent": _money(c["spent"]),
                "committed": _money(c["committed"]), "left": _money(c["budget"] - c["spent"] - c["committed"])}
               for c in erp.cost_centres.values()]
        pos = [{"_rid": p["id"], "id": p["id"], "vendor": erp.vendors[p["vendor"]]["name_ar"], "cc": p["cost_centre"],
                "issued": p["issued"], "total": _money(_po_total(p)), "lines": len(p["lines"])}
               for p in erp.pos.values()]
        return {"summary": [["أوامر الشراء", len(pos)], ["الموردون", len(erp.vendors)],
                            ["طلبات شراء جديدة", len(erp.created.get("purchase_request", []))]],
                "tables": [
                    _created(erp, module, viewer),
                    {"title": "أوامر الشراء", "rows": pos,
                     "columns": [["id", "الأمر"], ["vendor", "المورد"], ["cc", "مركز التكلفة"], ["issued", "التاريخ"],
                                 ["total", "الإجمالي (ريال)"]]},
                    {"title": "ميزانيات مراكز التكلفة", "rows": ccs,
                     "columns": [["id", "المركز"], ["budget", "الميزانية"], ["spent", "المصروف"],
                                 ["committed", "الملتزم به"], ["left", "المتبقي"]]}]}
    if module == "invoices":
        rows = []
        for p in erp.pos.values():
            r = erp.receipts.get(p["id"])
            ordered = sum(l["qty"] for l in p["lines"])
            got = sum(l["qty"] for l in r["lines"]) if r else 0
            state = "لا استلام" if not r else ("مطابق" if got == ordered else "ناقص")
            rows.append({"_rid": p["id"], "id": p["id"], "vendor": erp.vendors[p["vendor"]]["name_ar"],
                         "ordered": ordered, "got": got, "match": state,
                         "terms": f'{erp.vendors[p["vendor"]]["payment_terms_days"]} يوم'})
        ok = sum(1 for r in rows if r["match"] == "مطابق")
        return {"summary": [["مطابقة للاستلام", ok], ["تحتاج مراجعة", len(rows) - ok],
                            ["فواتير مسجّلة", len(erp.created.get("invoice", []))]],
                "tables": [_created(erp, module, viewer),
                           {"title": "مطابقة أمر الشراء مع الاستلام", "rows": rows,
                            "columns": [["id", "الأمر"], ["vendor", "المورد"], ["ordered", "المطلوب"],
                                        ["got", "المستلم"], ["match", "الحالة"], ["terms", "مهلة السداد"]]}]}
    if module == "leave":
        rows = [{"id": e["id"], "name": e["name_ar"], "dep": e["department"], "annual": e["annual_used_2026"],
                 "emergency": e["emergency_used_2026"], "joined": e["joined"]} for e in erp.employees.values()]
        return {"summary": [["الموظفون", len(rows)], ["إجازات مستخدمة (سنوية)", sum(r["annual"] for r in rows)],
                            ["طلبات جديدة", len(erp.created.get("leave_request", []))]],
                "tables": [_created(erp, module, viewer),
                           {"title": "أرصدة الإجازات 2026", "rows": rows,
                            "columns": [["id", "الرقم"], ["name", "الموظف"], ["dep", "القسم"],
                                        ["annual", "سنوية مستخدمة"], ["emergency", "اضطرارية مستخدمة"],
                                        ["joined", "تاريخ الالتحاق"]]}]}
    if module in ("expenses", "it"):
        t = _created(erp, module, viewer)
        return {"summary": [["السجلات", len(t["rows"])],
                            ["بانتظار الاعتماد", sum(1 for r in t["rows"] if r["approval"] == "pending")]],
                "tables": [t]}
    if module == "rooms":
        rows = []
        for r in erp.rooms.values():
            for b in r["bookings"]:
                rows.append({"room": r["name_ar"], "cap": r["capacity"], "date": b["date"],
                             "time": f'{b["start"]} - {b["end"]}'})
        rooms = [{"id": r["id"], "name": r["name_ar"], "cap": r["capacity"], "n": len(r["bookings"])}
                 for r in erp.rooms.values()]
        return {"summary": [["القاعات", len(rooms)], ["حجوزات قائمة", len(rows)],
                            ["حجوزات جديدة", len(erp.created.get("booking", []))]],
                "tables": [_created(erp, module, viewer),
                           {"title": "القاعات", "rows": rooms,
                            "columns": [["id", "الرقم"], ["name", "القاعة"], ["cap", "السعة"], ["n", "الحجوزات"]]},
                           {"title": "الحجوزات القائمة", "rows": sorted(rows, key=lambda r: (r["date"], r["time"])),
                            "columns": [["room", "القاعة"], ["date", "التاريخ"], ["time", "الوقت"]]}]}
    if module == "tasks":
        rows = [{"_rid": t["id"], "id": t["id"], "title": t["title"], "owner": _name(erp, t["owner"]),
                 "due": t["due"] + (" (متأخرة)" if t["state"] == "open" and t["due"] < today else ""),
                 "late": t["state"] == "open" and t["due"] < today,
                 "state": t["state"], "can_complete": t["state"] == "open" and viewer == t["owner"]}
                for t in erp.tasks.values()]
        late = sum(1 for r in rows if r["late"])
        return {"summary": [["مهام مفتوحة", sum(1 for r in rows if r["state"] == "open")], ["متأخرة", late],
                            ["مهام جديدة", len(erp.created.get("task", []))]],
                "tables": [_created(erp, module, viewer),
                           {"title": "المهام", "rows": rows, "filter": "state",
                            "columns": [["id", "الرقم"], ["title", "المهمة"], ["owner", "المسؤول"],
                                        ["due", "الاستحقاق"], ["state", "الحالة", "state"]]}]}
    if module == "letters":
        c = erp.db["correspondence"]
        t = _created(erp, module, viewer)
        return {"summary": [["الوارد هذا العام", c["IN"]], ["الصادر هذا العام", c["OUT"]],
                            ["مسجّلة اليوم", len(t["rows"])]], "tables": [t]}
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
            fields.append(["بند", f'{ln["item"]} × {ln["qty"]} بسعر {ln["unit_price"]}'])
        if rec.get("owner"):
            fields.append(["المسؤول", _name(erp, rec["owner"])])
        review = rec.get("review")
        return {**blank, "id": rec["id"], "kind": KIND_TITLE[kind], "employee": _name(erp, rec.get("employee")),
                "status": rec.get("status"), "status_ar": STATUS_AR.get(rec.get("status"), ""),
                "fields": fields, "rules": [{"rule": r["rule"], "text": r["ar"]} for r in rec.get("reasons", [])],
                "approver": {"name": _name(erp, appr[0]), "role": A.ROLE[appr[1]]} if appr else None,
                "review": {"action": review["action"], "by": _name(erp, review["by"]), "note": review["note"],
                           "on": review["on"]} if review else None,
                "can_review": bool(appr and viewer == appr[0] and not review),
                "can_complete": kind == "task" and rec.get("state") != "done" and viewer == rec.get("owner"),
                "done": rec.get("state") == "done"}
    if record_id in erp.pos:
        p = erp.pos[record_id]
        r = erp.receipts.get(record_id)
        fields = [["المورد", erp.vendors[p["vendor"]]["name_ar"]], ["مركز التكلفة", p["cost_centre"]],
                  ["التاريخ", p["issued"]], ["الإجمالي", _money(_po_total(p)) + " ريال"]]
        recv = {x["item"]: x["qty"] for x in (r["lines"] if r else [])}
        for ln in p["lines"]:
            fields.append(["بند", f'{ln["item"]} × {ln["qty"]} بسعر {ln["unit_price"]:,.0f} (مستلم {recv.get(ln["item"], 0)})'])
        return {**blank, "id": record_id, "kind": "أمر شراء", "fields": fields}
    if record_id in erp.tasks:
        t = erp.tasks[record_id]
        return {**blank, "id": record_id, "kind": "مهمة", "done": t["state"] == "done",
                "fields": [["المهمة", t["title"]], ["المسؤول", _name(erp, t["owner"])], ["الاستحقاق", t["due"]],
                           ["الحالة", "منجزة" if t["state"] == "done" else "مفتوحة"]],
                "can_complete": t["state"] == "open" and viewer == t["owner"]}
    return None
