"""Read-only screens of the ERP for the web UI: one view per module, built from the in-memory ERP.

Nothing here writes, and nothing returns IBANs or other personal identifiers. Records the assistant creates
(`erp.created`) show up in the matching module, so the screen changes after Moeen submits a request."""
from __future__ import annotations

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
SKIP = {"id"}


def _money(x: float) -> str:
    return f"{x:,.0f}"


def _name(erp, eid: str | None) -> str:
    e = erp.employees.get(eid or "")
    return e["name_ar"] if e else (eid or "-")


HIDE = {"id", "employee", "employee_id", "rules", "module", "decision", "citations"}
LABELS = {"issue": "المشكلة", "status": "الحالة", "amount": "المبلغ", "title": "العنوان", "date": "التاريخ",
          "direction": "الاتجاه", "subject": "الموضوع", "room": "القاعة", "start": "من", "end": "إلى"}


def _flat(rec: dict) -> dict:
    out = {}
    for k, v in rec.items():
        if k == "request" and isinstance(v, dict):
            out.update(_flat(v))
        elif k not in HIDE and not isinstance(v, (dict, list)) and v not in (None, ""):
            out[k] = v
    return out


def _details(rec: dict) -> str:
    return "، ".join(f"{LABELS.get(k, k)}: {v}" for k, v in _flat(rec).items())[:160]


def _created(erp, kind: str, title: str) -> dict:
    rows = [{"id": r["id"], "employee": _name(erp, r.get("employee") or r.get("employee_id")), "details": _details(r)}
            for r in erp.created.get(kind, [])]
    return {"title": title, "columns": [["id", "الرقم"], ["employee", "الموظف"], ["details", "التفاصيل"]],
            "rows": rows, "empty": "ما فيه سجلات جديدة. اطلب من مُعين وتظهر هنا."}


def _po_total(po: dict) -> float:
    return sum(l["qty"] * l["unit_price"] for l in po["lines"])


def view(erp, module: str) -> dict | None:
    today = erp.db["today"]
    if module == "purchasing":
        ccs = [{"id": c["id"], "budget": _money(c["budget"]), "spent": _money(c["spent"]),
                "committed": _money(c["committed"]), "left": _money(c["budget"] - c["spent"] - c["committed"])}
               for c in erp.cost_centres.values()]
        pos = [{"id": p["id"], "vendor": erp.vendors[p["vendor"]]["name_ar"], "cc": p["cost_centre"],
                "issued": p["issued"], "total": _money(_po_total(p)), "lines": len(p["lines"])}
               for p in erp.pos.values()]
        return {"summary": [["أوامر الشراء", len(pos)], ["الموردون", len(erp.vendors)],
                            ["طلبات شراء جديدة", len(erp.created.get("purchase_request", []))]],
                "tables": [
                    {"title": "أوامر الشراء", "rows": pos,
                     "columns": [["id", "الأمر"], ["vendor", "المورد"], ["cc", "مركز التكلفة"], ["issued", "التاريخ"],
                                 ["total", "الإجمالي (ريال)"]]},
                    {"title": "ميزانيات مراكز التكلفة", "rows": ccs,
                     "columns": [["id", "المركز"], ["budget", "الميزانية"], ["spent", "المصروف"],
                                 ["committed", "الملتزم به"], ["left", "المتبقي"]]},
                    _created(erp, "purchase_request", "طلبات الشراء من مُعين")]}
    if module == "invoices":
        rows = []
        for p in erp.pos.values():
            r = erp.receipts.get(p["id"])
            ordered = sum(l["qty"] for l in p["lines"])
            got = sum(l["qty"] for l in r["lines"]) if r else 0
            state = "لا استلام" if not r else ("مطابق" if got == ordered else "ناقص")
            rows.append({"id": p["id"], "vendor": erp.vendors[p["vendor"]]["name_ar"], "ordered": ordered,
                         "got": got, "state": state,
                         "terms": f'{erp.vendors[p["vendor"]]["payment_terms_days"]} يوم'})
        ok = sum(1 for r in rows if r["state"] == "مطابق")
        return {"summary": [["مطابقة للاستلام", ok], ["تحتاج مراجعة", len(rows) - ok],
                            ["فواتير مسجّلة", len(erp.created.get("invoice", []))]],
                "tables": [{"title": "مطابقة أمر الشراء مع الاستلام", "rows": rows,
                            "columns": [["id", "الأمر"], ["vendor", "المورد"], ["ordered", "المطلوب"],
                                        ["got", "المستلم"], ["state", "الحالة"], ["terms", "مهلة السداد"]]},
                           _created(erp, "invoice", "الفواتير من مُعين")]}
    if module == "leave":
        rows = [{"id": e["id"], "name": e["name_ar"], "dep": e["department"], "annual": e["annual_used_2026"],
                 "emergency": e["emergency_used_2026"], "joined": e["joined"]} for e in erp.employees.values()]
        return {"summary": [["الموظفون", len(rows)], ["إجازات مستخدمة (سنوية)", sum(r["annual"] for r in rows)],
                            ["طلبات جديدة", len(erp.created.get("leave_request", []))]],
                "tables": [{"title": "أرصدة الإجازات 2026", "rows": rows,
                            "columns": [["id", "الرقم"], ["name", "الموظف"], ["dep", "القسم"],
                                        ["annual", "سنوية مستخدمة"], ["emergency", "اضطرارية مستخدمة"],
                                        ["joined", "تاريخ الالتحاق"]]},
                           _created(erp, "leave_request", "طلبات الإجازة من مُعين")]}
    if module == "expenses":
        c = _created(erp, "expense_claim", "مطالبات المصروفات من مُعين")
        return {"summary": [["مطالبات جديدة", len(c["rows"])]], "tables": [c]}
    if module == "it":
        c = _created(erp, "ticket", "تذاكر الدعم الفني من مُعين")
        return {"summary": [["تذاكر جديدة", len(c["rows"])]], "tables": [c]}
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
                "tables": [{"title": "القاعات", "rows": rooms,
                            "columns": [["id", "الرقم"], ["name", "القاعة"], ["cap", "السعة"], ["n", "الحجوزات"]]},
                           {"title": "الحجوزات القائمة", "rows": sorted(rows, key=lambda r: (r["date"], r["time"])),
                            "columns": [["room", "القاعة"], ["date", "التاريخ"], ["time", "الوقت"]]},
                           _created(erp, "booking", "الحجوزات من مُعين")]}
    if module == "tasks":
        rows = [{"id": t["id"], "title": t["title"], "owner": _name(erp, t["owner"]), "due": t["due"],
                 "state": t["state"] + (" (متأخرة)" if t["state"] == "open" and t["due"] < today else "")}
                for t in erp.tasks.values()]
        late = sum(1 for r in rows if "متأخرة" in r["state"])
        return {"summary": [["مهام مفتوحة", sum(1 for t in erp.tasks.values() if t["state"] == "open")],
                            ["متأخرة", late], ["مهام جديدة", len(erp.created.get("task", []))]],
                "tables": [{"title": "المهام", "rows": rows,
                            "columns": [["id", "الرقم"], ["title", "المهمة"], ["owner", "المسؤول"],
                                        ["due", "الاستحقاق"], ["state", "الحالة"]]},
                           _created(erp, "task", "المهام من مُعين")]}
    if module == "letters":
        c = erp.db["correspondence"]
        rows = [{"id": r["id"], "details": _details({k: v for k, v in r.items() if k != "id"})}
                for r in erp.created.get("letter", [])]
        return {"summary": [["الوارد هذا العام", c["IN"]], ["الصادر هذا العام", c["OUT"]],
                            ["مسجّلة اليوم", len(rows)]],
                "tables": [{"title": "المراسلات المسجّلة من مُعين", "rows": rows,
                            "columns": [["id", "رقم القيد"], ["details", "التفاصيل"]],
                            "empty": "ما فيه مراسلات جديدة. اطلب من مُعين تسجيل وارد أو صادر."}]}
    return None


def overview(erp) -> list[dict]:
    out = []
    for key, title in MODULES:
        v = view(erp, key)
        out.append({"key": key, "title": title, "summary": v["summary"]})
    return out
