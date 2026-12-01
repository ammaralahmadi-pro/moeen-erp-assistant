"""rules.py: Rawasi's written rules as code (Day 2: "a rule written in a policy is code, not a judgement for the model").

Every decision Moeen reports is made here, the same way every time, and every reason names the handbook section it
comes from, so the reply can cite it. The model never decides an approval, a match or an entitlement.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date, timedelta

from schemas import ExpenseClaim, Invoice, Letter, LeaveRequest, MeetingBooking, PurchaseRequest, SupportTicket, TaskRequest

DEPARTMENT_COST_CENTRE = {"IT": "CC-IT", "Marketing": "CC-MKT", "Finance": "CC-FIN", "HR": "CC-HR",
                          "Operations": "CC-OPS", "Sales": "CC-SAL", "Executive": "CC-OPS"}
FINANCE_MANAGER = "E1002"


@dataclass
class Decision:
    status: str                                   # submitted | needs_exception | returned | rejected | on_hold | approved_for_payment
    reasons: list[dict] = field(default_factory=list)  # {"rule": "H01.1", "en": "...", "ar": "..."}
    facts: dict = field(default_factory=dict)     # the numbers the reply may quote

    def because(self, rule: str, en: str, ar: str) -> "Decision":
        self.reasons.append({"rule": rule, "en": en, "ar": ar})
        return self

    @property
    def rules(self) -> list[str]:
        return sorted({r["rule"] for r in self.reasons})


def sar(x: float) -> str:
    return f"{x:,.2f}".rstrip("0").rstrip(".")


# ------------------------------------------------------------------ H01 purchase requests
def approval_level(amount: float) -> tuple[str, int]:
    """(approver, quotations needed) for an amount in SAR: H01.1 and H01.2."""
    if amount <= 10_000:
        return "line_manager", 1
    if amount <= 50_000:
        return "finance_manager", 2
    return "procurement_committee_and_ceo", 3


APPROVER_TEXT = {"line_manager": ("your line manager", "مديرك المباشر"),
                 "finance_manager": ("the finance manager", "المدير المالي"),
                 "procurement_committee_and_ceo": ("the procurement committee and the chief executive",
                                                   "لجنة المشتريات والرئيس التنفيذي")}


def purchase_decision(req: PurchaseRequest, budget: dict, vendor: dict | None) -> Decision:
    approver, needed = approval_level(req.estimated_total)
    d = Decision("submitted", facts={"amount": req.estimated_total, "approver": approver, "quotes_needed": needed,
                                     "cost_centre": budget["cost_centre"], "available": budget["available"]})
    if vendor and vendor["status"] == "blocked":
        d.status = "returned"
        d.because("H01.4", f"supplier {vendor['name_en']} is blocked; choose an active supplier",
                  f"المورد {vendor['name_ar']} موقوف؛ اختر موردًا نشطًا")
    if req.estimated_total > budget["available"]:
        d.status = "returned"
        short = req.estimated_total - budget["available"]
        d.facts["shortfall"] = short
        d.because("H01.3", f"{budget['cost_centre']} has {sar(budget['available'])} SAR available, "
                           f"{sar(short)} SAR short of the request",
                  f"المتاح في {budget['cost_centre']} {sar(budget['available'])} ريال، والعجز {sar(short)} ريال")
    if d.status == "submitted":
        en, ar = APPROVER_TEXT[approver]
        d.because("H01.1", f"{sar(req.estimated_total)} SAR is approved by {en}",
                  f"مبلغ {sar(req.estimated_total)} ريال يعتمده {ar}")
        if req.quotes < needed:
            d.because("H01.2", f"attach {needed} quotation{'s' if needed > 1 else ''} (you mentioned {req.quotes})",
                      f"أرفق {'3 عروض أسعار' if needed > 2 else 'عرضي سعر' if needed == 2 else 'عرض سعر واحد'} "
                      f"(ذكرت {req.quotes})")
    return d


# ------------------------------------------------------------------ H02 supplier invoices
def invoice_decision(inv: Invoice, po: dict, receipt: dict, vendor: dict) -> Decision:
    terms = vendor.get("payment_terms_days", 30)
    due = inv.invoice_date + timedelta(days=terms)
    d = Decision("approved_for_payment", facts={"po": po["id"], "vendor": vendor["id"], "due": due.isoformat(),
                                                "total": inv.total})
    if inv.iban and inv.iban != vendor["iban"]:
        d.status = "on_hold"
        d.because("H02.4", "the IBAN on the invoice differs from the supplier's record; finance will confirm it with "
                           "the supplier by phone", "الآيبان في الفاتورة يختلف عن سجل المورد؛ سيتحقق الفريق المالي هاتفيًا")
    if vendor["status"] == "blocked":
        d.status = "on_hold"
        d.because("H01.4", f"supplier {vendor['name_en']} is blocked", f"المورد {vendor['name_ar']} موقوف")
    returned = []
    po_lines = {l["item"].lower(): l for l in po["lines"]}
    rec_lines = {l["item"].lower(): l for l in receipt["lines"]}
    for line in inv.lines:
        key = line.item.lower().rstrip("s") if line.item.lower() not in po_lines else line.item.lower()
        pl, rl = po_lines.get(key), rec_lines.get(key)
        if pl is None:
            returned.append(("H02.1", f"{line.item} is not on {po['id']}", f"الصنف {line.item} غير موجود في {po['id']}"))
            continue
        if line.qty > (rl["qty"] if rl else 0):
            returned.append(("H02.1", f"{line.item}: invoiced {line.qty}, received {rl['qty'] if rl else 0}",
                             f"{line.item}: مفوتر {line.qty} والمستلم {rl['qty'] if rl else 0}"))
        if abs(line.unit_price - pl["unit_price"]) > 0.02 * pl["unit_price"]:
            returned.append(("H02.1", f"{line.item}: unit price {sar(line.unit_price)} against {sar(pl['unit_price'])} "
                                      f"on the order (more than 2%)",
                             f"{line.item}: سعر الوحدة {sar(line.unit_price)} مقابل {sar(pl['unit_price'])} في أمر الشراء "
                             f"(أكثر من 2%)"))
    lines_sum = sum(l.qty * l.unit_price for l in inv.lines)
    if abs(inv.subtotal - lines_sum) > 1 or abs(inv.vat - 0.15 * inv.subtotal) > 1 or \
            abs(inv.total - inv.subtotal - inv.vat) > 1:
        returned.append(("H02.2", f"tax or totals do not add up: 15% of {sar(inv.subtotal)} is "
                                  f"{sar(0.15 * inv.subtotal)}, invoice says VAT {sar(inv.vat)} and total {sar(inv.total)}",
                         f"الضريبة أو الإجمالي غير صحيح: 15% من {sar(inv.subtotal)} تساوي {sar(0.15 * inv.subtotal)}، "
                         f"والفاتورة تذكر {sar(inv.vat)} وإجمالي {sar(inv.total)}"))
    for rule, en, ar in returned:
        d.because(rule, en, ar)
    if returned and d.status != "on_hold":
        d.status = "returned"
    if d.status == "approved_for_payment":
        d.because("H02.3", f"matched; payment due on {due.isoformat()} ({terms} days)",
                  f"مطابقة؛ موعد الدفع {due.isoformat()} ({terms} يومًا)")
    return d


# ------------------------------------------------------------------ H03 leave
def working_days(start: date, end: date) -> int:
    """Days from start to end inclusive, Sunday to Thursday (H03.1)."""
    return sum((start + timedelta(days=i)).weekday() not in (4, 5) for i in range((end - start).days + 1))


def entitlement(joined: date, on: date) -> int:
    five_years = date(joined.year + 5, joined.month, min(joined.day, 28))
    return 30 if on >= five_years else 21


def leave_decision(req: LeaveRequest, employee: dict, today: date) -> Decision:
    days = working_days(req.start, req.end)
    d = Decision("submitted", facts={"days": days, "leave_type": req.leave_type})
    if days == 0:
        return Decision("rejected", facts=d.facts).because(
            "H03.1", "those dates hold no working days", "لا تتضمن هذه التواريخ أيام عمل")
    if req.leave_type == "annual":
        ent = entitlement(date.fromisoformat(employee["joined"]), req.start)
        balance = ent - employee["annual_used_2026"]
        d.facts.update(entitlement=ent, balance=balance)
        if days > balance:
            d.status = "rejected"
            d.because("H03.1", f"{days} working days asked, {balance} left of {ent}",
                      f"طلبت {days} أيام عمل والمتبقي {balance} من {ent}")
        else:
            d.because("H03.1", f"{days} working days; {balance - days} will remain of {ent}",
                      f"{days} أيام عمل؛ سيتبقى {balance - days} من {ent}")
            notice = (req.start - today).days
            if notice < 7:
                d.status = "needs_exception"
                d.because("H03.2", f"{notice} days' notice, under 7: your line manager must approve it as an exception",
                          f"الإشعار {notice} أيام وهو أقل من 7: يحتاج موافقة مديرك المباشر استثناءً")
    elif req.leave_type == "emergency":
        left = 5 - employee["emergency_used_2026"]
        d.facts.update(balance=left)
        if days > left:
            d.status = "rejected"
            d.because("H03.3", f"{days} days asked, {left} emergency days left this year",
                      f"طلبت {days} أيام والمتبقي من الإجازة الاضطرارية {left}")
        else:
            d.because("H03.3", f"{days} emergency days; not taken from the annual balance",
                      f"{days} أيام اضطرارية؛ لا تُخصم من رصيدك السنوي")
    else:  # sick
        if days > 1:
            due = req.end + timedelta(days=3)
            d.facts["report_due"] = due.isoformat()
            d.because("H03.4", f"upload a medical report by {due.isoformat()}" if not req.has_medical_report
                      else "medical report noted", f"ارفع التقرير الطبي قبل {due.isoformat()}"
                      if not req.has_medical_report else "تم تسجيل التقرير الطبي")
        else:
            d.because("H03.4", "one day of sick leave needs no medical report", "يوم واحد لا يحتاج تقريرًا طبيًا")
    return d


# ------------------------------------------------------------------ H04 expense claims
CAPS = {"meal": (150, 250, 400), "hotel": (600, 900, 1_200), "taxi": (200, 200, 200)}


def band(grade: int) -> int:
    return 0 if grade <= 5 else 1 if grade <= 9 else 2


def expense_decision(claim: ExpenseClaim, employee: dict, today: date) -> Decision:
    d = Decision("submitted", facts={"amount": claim.amount, "category": claim.category})
    age = (today - claim.expense_date).days
    if age < 0:
        return Decision("rejected", facts=d.facts).because(
            "H04.3", "the expense date is in the future", "تاريخ المصروف في المستقبل")
    if age > 30:
        d.status = "rejected"
        d.because("H04.3", f"the expense is {age} days old; claims are accepted within 30 days",
                  f"عمر المصروف {age} يومًا؛ تُقبل المطالبة خلال 30 يومًا")
    if claim.amount > 100 and not claim.has_receipt:
        d.status = "rejected"
        d.because("H04.2", f"{sar(claim.amount)} SAR is above 100 SAR and needs a receipt",
                  f"مبلغ {sar(claim.amount)} ريال يزيد على 100 ريال ويحتاج إيصالًا")
    if d.status == "rejected":
        return d
    if claim.category in CAPS:
        units = (claim.nights or 1) if claim.category == "hotel" else 1
        cap = CAPS[claim.category][band(employee["grade"])] * units
        approved = min(claim.amount, cap)
        d.facts.update(cap=cap, approved=approved)
        if approved < claim.amount:
            d.because("H04.1", f"capped at {sar(cap)} SAR for grade {employee['grade']}; {sar(approved)} SAR will be paid",
                      f"السقف {sar(cap)} ريال للدرجة {employee['grade']}؛ سيُصرف {sar(approved)} ريال")
        else:
            d.because("H04.1", f"within the {sar(cap)} SAR cap for grade {employee['grade']}",
                      f"ضمن السقف {sar(cap)} ريال للدرجة {employee['grade']}")
    else:
        d.facts["approved"] = claim.amount
        d.because("H04.1", "no set cap for this category; your line manager reviews it",
                  "لا يوجد سقف محدد لهذه الفئة؛ يراجعها مديرك المباشر")
    return d


def add_working_days(start: date, n: int) -> date:
    d = start
    while n > 0:
        d += timedelta(days=1)
        n -= d.weekday() not in (4, 5)
    return d


# ------------------------------------------------------------------ H05 IT support
PRIORITY = {"department": (1, "4 hours", "4 ساعات", 0), "one_user": (2, "1 working day", "يوم عمل واحد", 1),
            "request": (3, "3 working days", "3 أيام عمل", 3)}


def support_decision(req: SupportTicket, today: date) -> Decision:
    p, en, ar, days = PRIORITY[req.scope]
    d = Decision("submitted", facts={"priority": p, "resolve_within": en,
                                     "resolve_by": (add_working_days(today, days) if days else today).isoformat()})
    d.because("H05.1", f"priority {p}, resolved within {en}", f"الأولوية {p}، وتُحل خلال {ar}")
    if re.search(r"password|كلمة (?:ال)?مرور|كلمة السر", req.issue, re.I):
        d.because("H05.2", "IT staff never ask for your password; reset it in the self-service portal",
                  "لا يطلب الدعم الفني كلمة المرور أبدًا؛ أعد تهيئتها من بوابة الخدمة الذاتية")
    return d


# ------------------------------------------------------------------ H06 meeting rooms
def _minutes(clock: str) -> int:
    h, m = clock.split(":")
    return int(h) * 60 + int(m)


def _clock(minutes: int) -> str:
    return f"{minutes // 60:02d}:{minutes % 60:02d}"


def meeting_decision(req: MeetingBooking, rooms: list[dict], today: date) -> Decision:
    start, end = _minutes(req.start), _minutes(req.start) + req.duration_minutes
    d = Decision("submitted", facts={"date": req.date.isoformat(), "start": req.start, "end": _clock(end),
                                     "attendees": req.attendees})
    if req.date < today:
        return Decision("rejected", facts=d.facts).because("H06.1", "that date has passed", "هذا التاريخ مضى")
    if req.date.weekday() in (4, 5):
        d.status = "rejected"
        d.because("H06.1", "rooms are booked Sunday to Thursday", "تُحجز القاعات من الأحد إلى الخميس")
    if start < 8 * 60 or end > 16 * 60:
        d.status = "rejected"
        d.because("H06.1", f"{req.start} to {_clock(end)} is outside 08:00 to 16:00",
                  f"من {req.start} إلى {_clock(end)} خارج الفترة 08:00 إلى 16:00")
    if req.duration_minutes > 120:
        d.status = "rejected"
        d.because("H06.1", "a booking is at most 2 hours", "مدة الحجز ساعتان على الأكثر")
    if d.status == "rejected":
        return d
    fits = [r for r in sorted(rooms, key=lambda r: r["capacity"]) if r["capacity"] >= req.attendees]
    free = [r for r in fits if not any(_minutes(b["start"]) < end and start < _minutes(b["end"]) for b in r["bookings"])]
    if not free:
        d.status = "rejected"
        why = "no room holds" if not fits else "every room that holds"
        d.because("H06.1", f"{why} {req.attendees} people{' is booked then' if fits else ''}",
                  f"{'لا توجد قاعة تتسع' if not fits else 'كل القاعات التي تتسع'} لـ {req.attendees} "
                  f"{'' if not fits else 'محجوزة في هذا الوقت'}".strip())
        return d
    room = free[0]
    d.facts.update(room=room["id"])
    d.because("H06.1", f"{room['name_en']} (seats {room['capacity']}), {req.start} to {_clock(end)}",
              f"{room['name_ar']} (تتسع {room['capacity']})، من {req.start} إلى {_clock(end)}")
    return d


# ------------------------------------------------------------------ H07 tasks
def task_decision(req: TaskRequest, sender: str, today: date) -> Decision:
    owner = req.owner or sender
    d = Decision("submitted", facts={"owner": owner, "due": req.due.isoformat()})
    if req.due < today:
        return Decision("rejected", facts=d.facts).because(
            "H07.1", "the due date is in the past", "تاريخ الاستحقاق في الماضي")
    escalate = req.due + timedelta(days=3)
    d.facts["escalates_after"] = escalate.isoformat()
    return d.because("H07.2", f"due {req.due.isoformat()}; escalated to the line manager if still open after "
                               f"{escalate.isoformat()}",
                     f"الاستحقاق {req.due.isoformat()}؛ وتُصعَّد للمدير المباشر إن بقيت مفتوحة بعد {escalate.isoformat()}")


# ------------------------------------------------------------------ H08 correspondence
def letter_decision(req: Letter, today: date) -> Decision:
    d = Decision("registered", facts={"direction": req.direction})
    d.because("H08.1", f"registered today, {today.isoformat()}", f"قُيِّد اليوم {today.isoformat()}")
    if req.direction == "IN" and req.needs_reply:
        due = add_working_days(today, 5)
        d.facts["reply_by"] = due.isoformat()
        d.because("H08.2", f"reply by {due.isoformat()} (5 working days)", f"الرد قبل {due.isoformat()} (5 أيام عمل)")
    if req.confidential:
        d.facts["route_to"] = "head_of_department"
        d.because("H08.3", "confidential: routed only to the head of the addressed department",
                  "سري: يُحال إلى مدير الإدارة المعنية فقط")
    return d
