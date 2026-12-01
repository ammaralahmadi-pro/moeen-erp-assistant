"""Step 4: the decisions, checked against outcomes worked out by hand from the handbook. No model, no tools."""
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pytest  # noqa: E402

import erp as E  # noqa: E402
import rules as R  # noqa: E402
from schemas import ExpenseClaim, Invoice, LeaveRequest, PurchaseRequest  # noqa: E402

SVC = E.ERP()
TODAY = date(2026, 11, 15)


@pytest.mark.parametrize("amount, approver, quotes", [
    (10_000, "line_manager", 1), (10_000.01, "finance_manager", 2), (50_000, "finance_manager", 2),
    (50_001, "procurement_committee_and_ceo", 3)])
def test_approval_limits_at_the_edges(amount, approver, quotes):  # H01.1, H01.2
    assert R.approval_level(amount) == (approver, quotes)


def pr(total, cc="CC-IT", quotes=0):
    return PurchaseRequest(module="purchase_request", item="x", quantity=1, estimated_total=total, cost_centre=cc,
                           quotes=quotes)


def test_budget_shortfall_returns_the_request():  # CC-SAL: 150,000 - 148,500 - 0 = 1,500 available
    d = R.purchase_decision(pr(3_000, "CC-SAL"), SVC.budget("CC-SAL"), None)
    assert d.status == "returned" and d.facts["shortfall"] == 1_500 and d.rules == ["H01.3"]


def test_exactly_the_available_budget_is_accepted():  # CC-IT: 400,000 - 310,000 - 45,000 = 45,000
    d = R.purchase_decision(pr(45_000, quotes=2), SVC.budget("CC-IT"), None)
    assert d.status == "submitted" and d.facts["approver"] == "finance_manager" and d.rules == ["H01.1"]


def test_blocked_supplier_returns_the_request():
    d = R.purchase_decision(pr(2_000), SVC.budget("CC-IT"), SVC.vendor("V-204"))
    assert d.status == "returned" and "H01.4" in d.rules


def test_missing_quotations_are_listed():
    d = R.purchase_decision(pr(20_000, quotes=1), SVC.budget("CC-IT"), None)
    assert d.status == "submitted" and "H01.2" in d.rules


def invoice(po="PO-5001", qty=5, price=4_800.0, vat=None, iban=None, item="Laptop"):
    sub = qty * price
    vat = round(0.15 * sub, 2) if vat is None else vat
    return Invoice(module="invoice", vendor="x", invoice_number="I-1", po=po, invoice_date="2026-11-10",
                   lines=[{"item": item, "qty": qty, "unit_price": price}], subtotal=sub, vat=vat, total=sub + vat,
                   iban=iban)


def decide_invoice(inv):
    po = SVC.purchase_order(inv.po)
    return R.invoice_decision(inv, po, SVC.goods_receipt(inv.po), SVC.vendor(po["vendor"]))


def test_matched_invoice_is_due_after_the_supplier_terms():  # V-202 has 45 days: 10 Nov + 45 = 25 Dec
    d = decide_invoice(invoice())
    assert d.status == "approved_for_payment" and d.facts["due"] == "2026-12-25"


def test_price_within_two_percent_matches():  # 4,800 * 1.02 = 4,896
    assert decide_invoice(invoice(price=4_896)).status == "approved_for_payment"


def test_price_above_two_percent_is_returned():
    d = decide_invoice(invoice(price=4_897))
    assert d.status == "returned" and d.rules == ["H02.1"]


def test_invoiced_more_than_received_is_returned():  # PO-5004: 120 ordered, 100 received
    d = decide_invoice(invoice("PO-5004", qty=120, price=85.0, item="Safety helmet"))
    assert d.status == "returned" and "invoiced 120, received 100" in d.reasons[0]["en"]


def test_wrong_vat_is_returned():
    d = decide_invoice(invoice(vat=3_000))
    assert d.status == "returned" and d.rules == ["H02.2"]


def test_changed_iban_holds_the_invoice():
    d = decide_invoice(invoice(iban="SA" + "1" * 22))
    assert d.status == "on_hold" and "H02.4" in d.rules


def leave(kind, start, end):
    return LeaveRequest(module="leave", leave_type=kind, start=start, end=end)


def test_working_days_skip_friday_and_saturday():  # 20 Nov (Fri) to 24 Nov (Tue): Sun, Mon, Tue
    assert R.working_days(date(2026, 11, 20), date(2026, 11, 24)) == 3


def test_thirty_days_after_five_years():  # E1005 joined 2017: 30 days, used 28 -> 2 left
    d = R.leave_decision(leave("annual", "2026-12-06", "2026-12-07"), SVC.employee("E1005"), TODAY)
    assert d.facts["entitlement"] == 30 and d.facts["balance"] == 2 and d.status == "submitted"


def test_twenty_one_days_before_five_years():  # E1007 joined 2022: 21, used 19 -> 2 left; asks 3
    d = R.leave_decision(leave("annual", "2026-11-22", "2026-11-24"), SVC.employee("E1007"), TODAY)
    assert d.facts["entitlement"] == 21 and d.status == "rejected"


def test_short_notice_needs_an_exception():  # E1012: 21, used 0; starts in 3 days
    d = R.leave_decision(leave("annual", "2026-11-18", "2026-11-18"), SVC.employee("E1012"), TODAY)
    assert d.status == "needs_exception" and "H03.2" in d.rules


def test_emergency_leave_has_its_own_five_days():  # E1004 used 2 of 5
    d = R.leave_decision(leave("emergency", "2026-11-16", "2026-11-18"), SVC.employee("E1004"), TODAY)
    assert d.status == "submitted" and d.facts["balance"] == 3


def test_sick_leave_over_a_day_needs_a_report():
    d = R.leave_decision(leave("sick", "2026-11-15", "2026-11-16"), SVC.employee("E1007"), TODAY)
    assert d.facts["report_due"] == "2026-11-19"


def claim(cat, amount, when="2026-11-14", receipt=True, nights=None):
    return ExpenseClaim(module="expense", category=cat, amount=amount, expense_date=when, has_receipt=receipt,
                        nights=nights)


@pytest.mark.parametrize("grade_emp, cat, amount, nights, approved", [
    ("E1008", "meal", 380, None, 150),      # grade 4
    ("E1007", "meal", 200, None, 200),      # grade 6: cap 250
    ("E1002", "meal", 450, None, 400),      # grade 10
    ("E1004", "hotel", 2_100, 2, 1_800),    # grade 9: 900 x 2
    ("E1010", "taxi", 260, None, 200),      # every grade: 200
])
def test_caps_by_grade(grade_emp, cat, amount, nights, approved):
    d = R.expense_decision(claim(cat, amount, nights=nights), SVC.employee(grade_emp), TODAY)
    assert d.status == "submitted" and d.facts["approved"] == approved


def test_no_receipt_above_one_hundred_is_rejected():
    d = R.expense_decision(claim("taxi", 120, receipt=False), SVC.employee("E1007"), TODAY)
    assert d.status == "rejected" and d.rules == ["H04.2"]


def test_receipt_not_needed_at_one_hundred():
    assert R.expense_decision(claim("taxi", 100, receipt=False), SVC.employee("E1007"), TODAY).status == "submitted"


def test_older_than_thirty_days_is_rejected():  # 15 Oct is 31 days before 15 Nov
    d = R.expense_decision(claim("meal", 90, when="2026-10-15"), SVC.employee("E1007"), TODAY)
    assert d.status == "rejected" and d.rules == ["H04.3"]
