"""moeen.py: the assistant. One model call routes and extracts the message; then a fixed workflow per module calls
the ERP tools, lets rules.py decide, and writes the reply from the decision.

    from moeen import Moeen
    Moeen().answer("أبي أطلب 5 لابتوبات بقيمة 25 ألف على CC-IT", employee_id="E1007", received="2026-11-15")

Why a workflow and not a tool loop (Day 2, Lab 2.4): the steps of each module never depend on what a tool returns
beyond pass or fail, so code orders them. That costs one model call per request instead of three or more, and every
step is testable without a model. The reply is written from the decision's own numbers, so it cannot invent one.
"""
from __future__ import annotations

import re
from datetime import date

import erp as E
import rules as R
from extract import extract
from grounded import Grounded
from schemas import ExpenseClaim, Invoice, LeaveRequest, PurchaseRequest
from tools import Toolbox

DISCLOSURE = {"en": "You are talking to Moeen, Rawasi's AI assistant.",
              "ar": "أنت تتحدث مع مُعين، المساعد الذكي لشركة رواسي."}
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
}
CREATE = {"purchase_request": "create_purchase_request", "invoice": "register_invoice",
          "leave": "create_leave_request", "expense": "create_expense_claim"}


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
        env, attempts, err = extract(text, received, provider=self.provider)
        out["repairs"] = attempts
        if env is None:
            self.human_queue.append({"text": text, "employee": employee_id, "error": err})
            out.update(kind="queued", answer=QUEUED[lang])
            return self._done(out, text)
        req = env.request
        out.update(kind=req.module, extracted=req.model_dump(mode="json"))
        flow = {"purchase_request": self.purchase, "invoice": self.invoice, "leave": self.leave,
                "expense": self.expense}.get(req.module)
        if req.module == "question":
            g = self.grounded.answer(req.question, lang)
            out.update(answer=g["answer"], citations=g["citations"], abstained=g["abstained"],
                       grounding={k: g[k] for k in ("best_score", "why", "checks", "given")})
            if g["flagged_passages"]:
                out["flags"].append("instruction_in_passage")
        elif flow is None:
            self.human_queue.append({"text": text, "employee": employee_id, "module": req.module})
            out["answer"] = NOT_YET[lang]
        else:
            try:
                decision, record_id = flow(req, employee_id, date.fromisoformat(received), box)
            except ToolFailed as f:
                self.human_queue.append({"text": text, "employee": employee_id, "tool": f.name, "error": str(f)})
                out["flags"].append("tool_timeout" if f.result.get("timeout") else "tool_error")
                out["answer"] = SERVICE_DOWN[lang].format(what=f.name)
                return self._done(out, text)
            out.update(decision={"status": decision.status, "rules": decision.rules, "facts": decision.facts},
                       citations=decision.rules, record_id=record_id,
                       answer=self.write(decision, record_id, lang))
        return self._done(out, text)

    def _done(self, out: dict, text: str) -> dict:
        self.log.append({"kind": out["kind"], "flags": list(out["flags"]), "status": (out["decision"] or {}).get("status")})
        return out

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

    def save(self, box: Toolbox, module: str, req, d: R.Decision, employee_id: str) -> str | None:
        if d.status in ("rejected",):
            return None
        rec = box.call(CREATE[module], {"record": {"employee": employee_id, "request": req.model_dump(mode="json"),
                                                   "status": d.status, "rules": d.rules}})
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
