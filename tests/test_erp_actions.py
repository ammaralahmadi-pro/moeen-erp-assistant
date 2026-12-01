"""Forms and approvals: every action runs through the same rules as a message to Moeen. Scripted stand-in, offline."""
import os
import sys
from pathlib import Path

os.environ["LLM_PROVIDER"] = "scripted"
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

import service  # noqa: E402


@pytest.fixture
def c():
    return TestClient(service.make_app(service.Settings(provider="scripted", model="scripted-stand-in")))


def sub(c, module, who, **fields):
    return c.post(f"/erp/{module}/submit", json={"employee_id": who, "fields": fields})


def review(c, rid, who, action="approve", note=""):
    return c.post(f"/erp/record/{rid}/review", json={"employee_id": who, "action": action, "note": note})


# ---------------------------------------------------------------- forms cannot skip the rules
def test_a_form_cannot_exceed_the_budget(c):
    r = sub(c, "purchasing", "E1007", item="Server", quantity=1, estimated_total=900000, quotes=3)
    assert r.status_code == 200 and r.json()["status"] == "returned" and r.json()["record_id"] is None
    assert "H01.3" in r.json()["citations"]
    assert c.get("/erp/purchasing").json()["tables"][0]["rows"] == []


def test_a_form_cannot_take_more_leave_than_the_balance(c):
    r = sub(c, "leave", "E1007", leave_type="annual", start="2026-12-01", end="2027-03-30")
    assert r.json()["status"] == "rejected" and "H03.1" in r.json()["citations"] and r.json()["record_id"] is None


def test_a_form_gets_the_same_decision_as_the_assistant(c):
    via_form = sub(c, "it", "E1007", issue="الطابعة لا تعمل", scope="one_user").json()
    via_chat = c.post("/ask", json={"text": "عندي مشكلة الطابعة لا تعمل", "employee_id": "E1007"}).json()
    assert via_form["status"] == via_chat["status"] == "submitted"
    assert via_form["citations"] == via_chat["citations"]


@pytest.mark.parametrize("module,fields", [
    ("purchasing", {"item": "x", "quantity": 0, "estimated_total": 10}),
    ("leave", {"leave_type": "vacation", "start": "2026-12-01", "end": "2026-12-02"}),
    ("expenses", {"category": "meal", "amount": -5, "expense_date": "2026-11-14", "has_receipt": True}),
    ("rooms", {"date": "2026-11-18", "start": "9am", "duration_minutes": 60, "attendees": 4}),
    ("tasks", {"title": "", "due": "2026-11-30"}),
    ("letters", {"direction": "SIDEWAYS", "party": "a", "subject": "b"}),
])
def test_bad_form_input_is_a_422_naming_the_field(c, module, fields):
    r = sub(c, module, "E1007", **fields)
    assert r.status_code == 422 and r.json()["detail"][0]["field"]


def test_form_rejects_unknown_employee_and_module(c):
    assert sub(c, "leave", "E9999", leave_type="annual", start="2026-12-20", end="2026-12-21").status_code == 404
    assert sub(c, "payroll", "E1007").status_code == 404


def test_the_module_field_in_fields_cannot_change_the_workflow(c):
    r = c.post("/erp/it/submit", json={"employee_id": "E1007", "fields": {
        "issue": "x", "scope": "request", "module": "purchase_request"}})
    assert r.status_code == 200 and r.json()["record_id"].startswith("IT-")


# ---------------------------------------------------------------- approvals
def make_purchase(c, total=24000, who="E1007"):
    r = sub(c, "purchasing", who, item="Laptop", quantity=5, estimated_total=total, quotes=3).json()
    assert r["status"] == "submitted", r
    return r["record_id"]


def test_only_the_named_approver_can_approve(c):
    rid = make_purchase(c, 24000)                      # H01.1: above 10,000 -> the finance manager (E1002)
    assert review(c, rid, "E1007").status_code == 403  # the requester
    assert review(c, rid, "E1003").status_code == 403  # their line manager is not the approver for this amount
    ok = review(c, rid, "E1002")
    assert ok.status_code == 200 and ok.json()["review"]["action"] == "approve"
    assert review(c, rid, "E1002").status_code == 409  # already reviewed


def test_small_purchase_goes_to_the_line_manager(c):
    rid = make_purchase(c, 5000)
    assert review(c, rid, "E1002").status_code == 403
    assert review(c, rid, "E1003").status_code == 200


def test_a_mid_size_purchase_names_the_finance_manager(c):
    rid = make_purchase(c, 40000)  # within the IT budget: above 10,000 and up to 50,000 is the finance manager
    assert c.get(f"/erp/record/{rid}").json()["approver"]["name"] == "Nora Al-Mutairi"


def test_rejection_needs_a_reason_and_is_kept(c):
    rid = make_purchase(c, 5000)
    assert review(c, rid, "E1003", "reject").status_code == 400
    r = review(c, rid, "E1003", "reject", "العرض غير مكتمل")
    assert r.status_code == 200 and r.json()["review"]["note"] == "العرض غير مكتمل"
    assert c.get("/erp/purchasing").json()["tables"][0]["rows"][0]["approval"] == "rejected"


def test_leave_goes_to_the_line_manager(c):
    r = sub(c, "leave", "E1007", leave_type="annual", start="2026-12-20", end="2026-12-20").json()
    assert r["status"] == "submitted"
    assert review(c, r["record_id"], "E1003").status_code == 200


def test_unknown_record_and_bad_action(c):
    assert review(c, "PR-9999", "E1002").status_code == 404
    assert c.post("/erp/record/PR-1/review", json={"employee_id": "E1002", "action": "maybe"}).status_code == 422


def test_inbox_lists_what_waits_for_me_and_empties_after_review(c):
    rid = make_purchase(c, 24000)
    assert c.get("/erp?as=E1002").json()["inbox"] == 1 and c.get("/erp?as=E1007").json()["inbox"] == 0
    row = c.get("/erp/inbox?as=E1002").json()["tables"][0]["rows"][0]
    assert row["id"] == rid and row["can_review"] is True
    review(c, rid, "E1002")
    assert c.get("/erp?as=E1002").json()["inbox"] == 0


# ---------------------------------------------------------------- tasks
def test_only_the_owner_completes_a_task(c):
    assert c.post("/erp/record/T-302/complete", json={"employee_id": "E1002"}).status_code == 403
    ok = c.post("/erp/record/T-302/complete", json={"employee_id": "E1007"})
    assert ok.status_code == 200 and ok.json()["done"] is True
    tasks = c.get("/erp/tasks?as=E1007").json()["tables"][1]["rows"]
    assert [t["state"] for t in tasks if t["id"] == "T-302"] == ["done"]


def test_a_new_task_can_be_completed_by_its_owner(c):
    rid = sub(c, "tasks", "E1007", title="مراجعة العقد", due="2026-11-30").json()["record_id"]
    assert c.post(f"/erp/record/{rid}/complete", json={"employee_id": "E1003"}).status_code == 403
    assert c.post(f"/erp/record/{rid}/complete", json={"employee_id": "E1007"}).json()["done"] is True


# ---------------------------------------------------------------- the rest of the plumbing
def test_record_detail_shows_the_cited_rules(c):
    rid = make_purchase(c, 24000)
    d = c.get(f"/erp/record/{rid}?as=E1002").json()
    assert d["rules"][0]["rule"] == "H01.1" and d["can_review"] is True
    assert c.get("/erp/record/PO-5001").json()["kind"] == "Purchase order"
    assert c.get("/erp/record/ZZ-1").status_code == 404


def test_meta_has_no_iban_or_grade(c):
    t = c.get("/erp/meta").text
    assert "SA" not in "".join(ch for ch in t if ch.isdigit()) and "iban" not in t.lower() and "grade" not in t.lower()
    assert c.get("/erp/meta").json()["today"]


def test_form_submits_are_logged_as_form_without_text(c):
    sub(c, "it", "E1007", issue="كلمة سرية في الرسالة", scope="request")
    e = c.get("/logs").json()["items"][-1]
    assert e["via"] == "form" and e["kind"] == "it_support" and "كلمة سرية" not in str(e)


def test_room_form_picks_a_room_by_the_rules(c):
    r = sub(c, "rooms", "E1007", date="2026-11-18", start="09:00", duration_minutes=60, attendees=10).json()
    assert r["status"] == "submitted" and "H06.1" in r["citations"]
    r2 = sub(c, "rooms", "E1007", date="2026-11-18", start="09:00", duration_minutes=60, attendees=99).json()
    assert r2["status"] == "rejected"


# ---------------------------------------------------------------- what the page can click through (static checks)
def test_every_module_has_a_working_form_wired_to_submit(c):
    js = c.get("/static/erp.js").text
    for module in ("purchasing", "invoices", "leave", "expenses", "it", "rooms", "tasks", "letters"):
        assert f" {module}:()=>[" in js and f"{module}:" in js
    assert '"./erp/"+mod+"/submit"' in js and "employee_id:S.id" in js
    for needed in ("doReview", "doComplete", "openDrawer", "toast(", "askReject", "setInterval"):
        assert needed in js


def test_form_field_names_match_the_server_models(c):
    """Each form's field names must be fields of the Pydantic model the server validates them with."""
    import re
    import schemas
    js = c.get("/static/erp.js").text
    model = {"purchasing": schemas.PurchaseRequest, "invoices": schemas.Invoice, "leave": schemas.LeaveRequest,
             "expenses": schemas.ExpenseClaim, "it": schemas.SupportTicket, "rooms": schemas.MeetingBooking,
             "tasks": schemas.TaskRequest, "letters": schemas.Letter}
    block = js[js.index("const FORMS={"):js.index("function field(f)")]
    forms = dict(re.findall(r"\n (\w+):\(\)=>\[(.*?)(?=\n \w+:\(\)=>\[|\n\};)", block, re.S))
    assert set(forms) == set(model)
    for module, cls in model.items():
        names = [n for n in re.findall(r'\{n:"([a-z_]+)"', forms[module]) if not n.startswith("_")]
        assert names and set(names) <= set(cls.model_fields) | {"lines", "subtotal", "vat", "total"}, (module, names)


def test_the_page_escapes_text_it_shows(c):
    """The UI writes server text with textContent / createTextNode, never innerHTML."""
    for path in ("/static/erp.js", "/static/chat.js", "/static/app.js"):
        assert "innerHTML" not in c.get(path).text


def test_a_hostile_issue_text_is_stored_as_plain_text(c):
    r = sub(c, "it", "E1007", issue="<img src=x onerror=alert(1)>", scope="request")
    assert r.status_code == 200
    d = c.get(f"/erp/record/{r.json()['record_id']}").json()
    assert "<img" in str(d["fields"])    # returned as data; the page shows it with textContent
