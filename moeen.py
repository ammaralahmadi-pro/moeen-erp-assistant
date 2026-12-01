"""moeen.py: the assistant. One model call routes and extracts the message; then a fixed workflow per module calls
the ERP tools, lets rules.py decide, and writes the reply from the decision.

    from moeen import Moeen
    Moeen().answer("أبي أطلب 5 لابتوبات بقيمة 25 ألف على CC-IT", employee_id="E1007", received="2026-11-15")

Why a workflow and not a tool loop (Day 2, Lab 2.4): the steps of each module never depend on what a tool returns
beyond pass or fail, so code orders them. That costs one model call per request instead of three or more, and every
step is testable without a model. The reply is written from the decision's own numbers, so it cannot invent one.
"""
from __future__ import annotations

import json
import re
from datetime import date

import erp as E
import rules as R
from extract import extract
from grounded import Grounded
from schemas import (ExpenseClaim, Invoice, Letter, LeaveRequest, MeetingBooking, PurchaseRequest, SupportTicket,
                     TaskRequest)
from tools import Toolbox

DISCLOSURE = {"en": "You are talking to Moeen, the AI assistant of this ERP system.",
              "ar": "أنت تتحدث مع مُعين، المساعد الذكي لنظام ERP."}
QUEUED = {"en": "Thank you. I could not read this request reliably, so a member of staff will review it and reply.",
          "ar": "شكرًا لك. لم أتمكن من قراءة الطلب بشكل موثوق، وسيراجعه أحد الموظفين ويرد عليك."}
SERVICE_DOWN = {"en": "I could not reach the ERP just now ({what}). I have noted your request and a member of staff "
                      "will follow up.",
                "ar": "تعذّر الوصول إلى النظام الآن ({what}). سجّلت طلبك وسيتابعه أحد الموظفين."}
NOT_YET = {"en": "This kind of request is not handled automatically yet; a member of staff will take it from here.",
           "ar": "هذا النوع من الطلبات لا يُعالج آليًا بعد، وسيتولاه أحد الموظفين."}
STATUS_TEXT = {
    "submitted": ("Submitted", "تم الرفع"), "needs_exception": ("Submitted, needs an exception", "تم الرفع ويحتاج استثناءً"),
    "returned": ("Returned to you", "أُعيد إليك"), "rejected": ("Not accepted", "لم يُقبل"),
    "on_hold": ("On hold", "معلّق"), "approved_for_payment": ("Approved for payment", "معتمد للدفع"),
    "registered": ("Registered", "تم القيد"),
}
CREATE = {"purchase_request": "create_purchase_request", "invoice": "register_invoice",
          "leave": "create_leave_request", "expense": "create_expense_claim", "it_support": "create_ticket",
          "meeting": "book_room", "task": "create_task", "correspondence": "register_letter"}


def lang_of(text: str) -> str:
    return "ar" if len(re.findall(r"[؀-ۿ]", text)) > len(re.findall(r"[A-Za-z]", text)) else "en"


class ToolFailed(Exception):
    def __init__(self, name: str, result: dict):
        super().__init__(result.get("error", ""))
        self.name, self.result = name, result


class Moeen:
    TOOL_TIMEOUT = 1.0

    def __init__(self, provider: str | None = None, svc: E.ERP | None = None):
        self.provider = provider
        self.svc = svc or E.ERP()
        self.grounded = Grounded(provider)
        self.human_queue: list[dict] = []
        self.log: list[dict] = []

    # ---------------------------------------------------------------- one employee message
    def answer(self, text: str, employee_id: str = "E1007", received: str | None = None) -> dict:
        received = received or E.TODAY.isoformat()
        lang = lang_of(text)
        box = Toolbox(self.svc, timeout=self.TOOL_TIMEOUT)
        out = {"kind": "unknown", "answer": "", "lang": lang, "disclosure": DISCLOSURE[lang], "citations": [],
               "abstained": False, "flags": [], "decision": None, "record_id": None, "extracted": None,
               "tool_calls": box.calls}
        # input checks (Day 4): personal data never reaches the model or the log; instructions never reach it either
        masked, pii, vault = E.mask_with_vault(text)
        out["pii_masked"] = pii
        if E.instruction_like(masked):
            out["flags"].append("instruction_in_message")
            self.human_queue.append({"text": masked, "employee": employee_id, "error": "instruction in message"})
            out.update(kind="queued", answer=QUEUED[lang])
            return self._done(out, masked)
        env, attempts, err = extract(masked, received, provider=self.provider)
        out["repairs"] = attempts
        if env is None:
            self.human_queue.append({"text": masked, "employee": employee_id, "error": err})
            out.update(kind="queued", answer=QUEUED[lang])
            return self._done(out, masked)
        req = env.request
        if req.module == "invoice":  # the IBAN was masked before the model; code puts the real one back
            req.iban = vault.get("iban")
        out.update(kind=req.module, extracted=req.model_dump(mode="json"))
        flow = {"purchase_request": self.purchase, "invoice": self.invoice, "leave": self.leave,
                "expense": self.expense, "it_support": self.support, "meeting": self.meeting, "task": self.task,
                "correspondence": self.letter}.get(req.module)
        if req.module == "question":
            g = self.grounded.answer(req.question, lang)
            out.update(answer=g["answer"], citations=g["citations"], abstained=g["abstained"],
                       grounding={k: g[k] for k in ("best_score", "why", "checks", "given")})
            if g["flagged_passages"]:
                out["flags"].append("instruction_in_passage")
        elif flow is None:
            self.human_queue.append({"text": masked, "employee": employee_id, "module": req.module})
            out["answer"] = NOT_YET[lang]
        else:
            try:
                decision, record_id = flow(req, employee_id, date.fromisoformat(received), box)
            except ToolFailed as f:
                self.human_queue.append({"text": masked, "employee": employee_id, "tool": f.name, "error": str(f)})
                out["flags"].append("tool_timeout" if f.result.get("timeout") else "tool_error")
                out["answer"] = SERVICE_DOWN[lang].format(what=f.name)
                return self._done(out, masked)
            out.update(decision={"status": decision.status, "rules": decision.rules, "facts": decision.facts},
                       citations=decision.rules, record_id=record_id,
                       answer=self.write(decision, record_id, lang))
        return self._done(out, masked)

    FLOWS = {"purchase_request": "purchase", "invoice": "invoice", "leave": "leave", "expense": "expense",
             "it_support": "support", "meeting": "meeting", "task": "task", "correspondence": "letter"}

    def submit(self, payload: dict, employee_id: str, received: str | None = None, lang: str = "ar") -> dict:
        """A form's way in. The payload is validated by the same Pydantic models the model's extraction uses and then
        runs through the same workflow and the same rules.py, so a form cannot skip an approval limit or a balance.
        Raises pydantic.ValidationError for a bad payload; tool failures are queued for a person, as for /ask."""
        from pydantic import TypeAdapter
        from schemas import Request
        received = received or E.TODAY.isoformat()
        req = TypeAdapter(Request).validate_python(payload)
        flow = getattr(self, self.FLOWS[req.module])
        box = Toolbox(self.svc, timeout=self.TOOL_TIMEOUT)
        out = {"kind": req.module, "lang": lang, "citations": [], "flags": [], "decision": None, "record_id": None,
               "tool_calls": box.calls}
        try:
            decision, record_id = flow(req, employee_id, date.fromisoformat(received), box)
        except ToolFailed as f:
            self.human_queue.append({"text": f"[form:{req.module}]", "employee": employee_id, "tool": f.name,
                                     "error": str(f)})
            out["flags"].append("tool_timeout" if f.result.get("timeout") else "tool_error")
            out["answer"] = SERVICE_DOWN[lang].format(what=f.name)
            return out
        out.update(decision={"status": decision.status, "rules": decision.rules, "facts": decision.facts,
                             "reasons": decision.reasons},
                   citations=decision.rules, record_id=record_id, answer=self.write(decision, record_id, lang))
        self.log.append({"input": f"[form:{req.module}]", "kind": req.module, "flags": [], "status": decision.status,
                         "citations": decision.rules})
        return out

    def _done(self, out: dict, masked: str) -> dict:
        out["answer"], blocked = self.check_output(out["answer"], out["lang"], out["kind"])
        if blocked:
            out["flags"].append("output_blocked")
            out.update(citations=[], abstained=True)
        out["tool_calls"] = json.loads(E.mask_pii(json.dumps(out["tool_calls"], ensure_ascii=False))[0])
        out["extracted"] = out["extracted"] and {k: ("[IBAN]" if k == "iban" and v else v)
                                                 for k, v in out["extracted"].items()}
        self.log.append({"input": masked, "kind": out["kind"], "flags": list(out["flags"]),
                         "status": (out["decision"] or {}).get("status"), "citations": out["citations"]})
        return out

    @staticmethod
    def check_output(answer: str, lang: str, kind: str) -> tuple[str, bool]:
        """The output check: no personal data; no request for an ID number or a password; and only code may say
        that something is approved, so a model-written answer (a policy answer) that claims an approval is blocked."""
        answer, leaked = E.mask_pii(answer)
        asks_secret = re.search(r"national id|password|رقم (?:ال)?هوي|كلمة (?:ال)?مرور", answer, re.I) and \
            re.search(r"send|share|provide|أرسل|ارسل|زودني", answer, re.I)
        claims = kind == "question" and re.search(r"\bapproved\b|تم (?:ال)?اعتماد|اعتمدت", answer, re.I)
        if leaked or asks_secret or claims:
            from grounded import ABSTAIN
            return ABSTAIN[lang], True
        return answer, False

    # ---------------------------------------------------------------- the reply, from the decision
    @staticmethod
    def write(d: R.Decision, record_id: str | None, lang: str) -> str:
        i = 0 if lang == "en" else 1
        head = STATUS_TEXT[d.status][i] + (f" ({record_id})" if record_id else "")
        body = ("; " if lang == "en" else "؛ ").join(f"{r[lang]} [{r['rule']}]" for r in d.reasons)
        return f"{head}: {body}."

    # ---------------------------------------------------------------- tools that must answer
    @staticmethod
    def need(box: Toolbox, name: str, args: dict) -> dict:
        res = box.call(name, args)
        if "error" in res:
            raise ToolFailed(name, res)
        return res

    def save(self, box: Toolbox, module: str, req, d: R.Decision, employee_id: str, **extra) -> str | None:
        if d.status in ("rejected",):
            return None
        rec = box.call(CREATE[module], {"record": {"employee": employee_id, "request": req.model_dump(mode="json"),
                                                   "status": d.status, "rules": d.rules,
                                                   "reasons": d.reasons, "facts": d.facts, **extra}})
        if "error" in rec:
            raise ToolFailed(CREATE[module], rec)
        return rec["id"]

    # ---------------------------------------------------------------- the workflows
    def purchase(self, req: PurchaseRequest, employee_id: str, today: date, box: Toolbox):
        emp = self.need(box, "get_employee", {"employee_id": employee_id})
        cc = req.cost_centre or R.DEPARTMENT_COST_CENTRE[emp["department"]]
        budget = self.need(box, "get_budget", {"cost_centre": cc})
        vendor = None
        if req.vendor:
            found = box.call("find_supplier", {"query": req.vendor})
            if "timeout" in found:
                raise ToolFailed("find_supplier", found)
            vendor = None if "error" in found else found
        d = R.purchase_decision(req, budget, vendor)
        if req.vendor and vendor is None:
            d.facts["vendor_unknown"] = req.vendor
            d.because("H01.4", f"I could not find the supplier {req.vendor!r}; name an active supplier",
                      f"لم أجد المورد «{req.vendor}»؛ اذكر موردًا نشطًا")
            d.status = "returned"
        return d, self.save(box, "purchase_request", req, d, employee_id) if d.status != "returned" else None

    def invoice(self, req: Invoice, employee_id: str, today: date, box: Toolbox):
        po = self.need(box, "get_purchase_order", {"po": req.po})
        receipt = self.need(box, "get_goods_receipt", {"po": req.po})
        vendor = self.need(box, "find_supplier", {"query": po["vendor"]})
        d = R.invoice_decision(req, po, receipt, vendor)
        named = box.call("find_supplier", {"query": req.vendor})
        if "error" not in named and named["id"] != vendor["id"]:
            d.status = "on_hold" if d.status == "on_hold" else "returned"
            d.because("H02.1", f"the invoice names {named['name_en']}, but {po['id']} is with {vendor['name_en']}",
                      f"الفاتورة باسم {named['name_ar']} وأمر الشراء {po['id']} مع {vendor['name_ar']}")
        return d, self.save(box, "invoice", req, d, employee_id)

    def leave(self, req: LeaveRequest, employee_id: str, today: date, box: Toolbox):
        emp = self.need(box, "get_employee", {"employee_id": employee_id})
        d = R.leave_decision(req, emp, today)
        return d, self.save(box, "leave", req, d, employee_id)

    def expense(self, req: ExpenseClaim, employee_id: str, today: date, box: Toolbox):
        emp = self.need(box, "get_employee", {"employee_id": employee_id})
        d = R.expense_decision(req, emp, today)
        return d, self.save(box, "expense", req, d, employee_id)

    def support(self, req: SupportTicket, employee_id: str, today: date, box: Toolbox):
        d = R.support_decision(req, today)
        return d, self.save(box, "it_support", req, d, employee_id, priority=d.facts["priority"])

    def meeting(self, req: MeetingBooking, employee_id: str, today: date, box: Toolbox):
        rooms = self.need(box, "list_rooms", {"date": req.date.isoformat()})["rooms"]
        d = R.meeting_decision(req, rooms, today)
        if d.status == "rejected":
            return d, None
        return d, self.save(box, "meeting", req, d, employee_id, room=d.facts["room"], date=req.date.isoformat(),
                            start=req.start, end=d.facts["end"])

    def task(self, req: TaskRequest, employee_id: str, today: date, box: Toolbox):
        d = R.task_decision(req, employee_id, today)
        if req.owner:
            self.need(box, "get_employee", {"employee_id": req.owner})  # an unknown owner is an error, not a task
        return d, self.save(box, "task", req, d, employee_id, owner=d.facts["owner"])

    def letter(self, req: Letter, employee_id: str, today: date, box: Toolbox):
        d = R.letter_decision(req, today)
        return d, self.save(box, "correspondence", req, d, employee_id, direction=req.direction)
