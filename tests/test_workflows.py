"""Step 4: the workflows end to end on the scripted stand-in: tools validated, ERP errors and a timeout handled."""
import os
import sys
from pathlib import Path

os.environ["LLM_PROVIDER"] = "scripted"
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import erp as E  # noqa: E402
from moeen import Moeen  # noqa: E402
from tools import Toolbox  # noqa: E402

R = "2026-11-15"


def test_purchase_request_is_submitted_with_the_approver_and_cited():
    out = Moeen().answer("أبي أطلب 5 لابتوبات بقيمة 25 ألف على CC-IT", "E1007", R)
    assert out["record_id"] == "PR-1001" and out["decision"]["facts"]["approver"] == "finance_manager"
    assert "H01.1" in out["citations"] and "[H01.1]" in out["answer"]


def test_cost_centre_defaults_to_the_employees_department():
    out = Moeen().answer("I need to buy 2 chairs for 1,200 SAR", "E1011", R)  # Sales: CC-SAL has 1,500
    assert out["decision"]["facts"]["cost_centre"] == "CC-SAL" and out["decision"]["status"] == "submitted"


def test_printers_from_a_blocked_supplier_are_a_purchase_and_returned():
    out = Moeen().answer("I need to buy 2 printers for 3000 SAR from Red Sea Logistics", "E1005", R)
    assert out["kind"] == "purchase_request" and out["decision"]["status"] == "returned" and "H01.4" in out["citations"]


def test_hotel_claim_is_capped():
    out = Moeen().answer("Hotel in Jeddah 2 nights 2,100 SAR on 10 November", "E1004", R)
    assert out["decision"]["facts"]["approved"] == 1_800


def test_invoice_with_a_new_iban_is_held():
    out = Moeen().answer("Invoice INV-90 from Al-Waha Supplies, PO-5004, dated 12 November 2026. Safety helmet x 100 "
                         "@ 85. Subtotal 8500, VAT 1275, Total 9775. IBAN SA1111 2222 3333 4444 5555 66", "E1009", R)
    assert out["decision"]["status"] == "on_hold" and "H02.4" in out["citations"]


def test_rejected_requests_are_not_stored():
    m = Moeen()
    m.answer("Taxi to the client 120 SAR today, no receipt", "E1007", R)
    assert not m.svc.created.get("expense_claim")


def test_tool_rejects_bad_arguments_with_a_message():
    res = Toolbox().call("get_budget", {"cost_centre": "it"})
    assert res["error"].startswith("invalid arguments: cost_centre")


def test_tool_rejects_broken_json():
    assert "not valid JSON" in Toolbox().call("get_purchase_order", '{"po": "PO-5001"')["error"]


def test_unknown_purchase_order_is_an_error_the_model_can_act_on():
    assert "send one of PO-5001" in Toolbox().call("get_purchase_order", {"po": "PO-9999"})["error"]


def test_slow_erp_times_out_and_queues_for_a_person():
    m = Moeen(svc=E.ERP(slow=("budget",), slow_seconds=0.5))
    m.TOOL_TIMEOUT = 0.1
    out = m.answer("أبي أطلب 5 لابتوبات بقيمة 25 ألف على CC-IT", "E1007", R)
    assert "tool_timeout" in out["flags"] and out["record_id"] is None and len(m.human_queue) == 1
