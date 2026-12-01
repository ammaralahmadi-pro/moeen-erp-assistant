"""Phase 2: IT support, meeting rooms, tasks and correspondence, with outcomes worked out by hand."""
import os
import sys
from datetime import date
from pathlib import Path

os.environ["LLM_PROVIDER"] = "scripted"
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pytest  # noqa: E402

import erp as E  # noqa: E402
import rules as R  # noqa: E402
from moeen import Moeen  # noqa: E402
from schemas import Letter, MeetingBooking, SupportTicket, TaskRequest  # noqa: E402

TODAY = date(2026, 11, 15)  # a Sunday
ROOMS = E.ERP().rooms_on("2026-11-16")


@pytest.mark.parametrize("scope, priority, by", [("department", 1, "2026-11-15"), ("one_user", 2, "2026-11-16"),
                                                 ("request", 3, "2026-11-18")])
def test_priorities_and_resolve_dates(scope, priority, by):
    d = R.support_decision(SupportTicket(module="it_support", issue="x", scope=scope), TODAY)
    assert d.facts["priority"] == priority and d.facts["resolve_by"] == by


def test_working_days_jump_the_weekend():  # Thursday 19 Nov + 1 working day = Sunday 22 Nov
    assert R.add_working_days(date(2026, 11, 19), 1) == date(2026, 11, 22)


def meet(start, minutes, people, day="2026-11-16"):
    return MeetingBooking(module="meeting", date=day, start=start, duration_minutes=minutes, attendees=people)


def test_smallest_free_room_that_fits():  # R-01 (6) is booked 09:00-10:00 on 16 Nov; R-02 (12) is free
    assert R.meeting_decision(meet("09:00", 60, 4), ROOMS, TODAY).facts["room"] == "R-02"


def test_back_to_back_is_not_a_clash():  # R-01 is free from 10:00
    assert R.meeting_decision(meet("10:00", 30, 4), ROOMS, TODAY).facts["room"] == "R-01"


@pytest.mark.parametrize("m", [meet("15:00", 120, 4), meet("09:00", 150, 4), meet("09:00", 60, 4, "2026-11-20"),
                               meet("09:00", 60, 40)])
def test_rejected_bookings(m):
    assert R.meeting_decision(m, E.ERP().rooms_on(m.date.isoformat()), TODAY).status == "rejected"


def test_task_in_the_past_is_rejected_and_escalation_is_three_days_after_due():
    assert R.task_decision(TaskRequest(module="task", title="x", due="2026-11-10"), "E1007", TODAY).status == "rejected"
    d = R.task_decision(TaskRequest(module="task", title="x", due="2026-11-30"), "E1007", TODAY)
    assert d.facts["escalates_after"] == "2026-12-03" and d.facts["owner"] == "E1007"


def test_incoming_confidential_letter():
    d = R.letter_decision(Letter(module="correspondence", direction="IN", party="x", subject="y", confidential=True,
                                 needs_reply=True), TODAY)
    assert d.facts["reply_by"] == "2026-11-22" and d.facts["route_to"] == "head_of_department"


def test_letters_get_the_next_number_of_the_year():
    m = Moeen()
    a = m.answer("وصلنا خطاب وارد من وزارة التجارة بخصوص تجديد السجل", "E1007", "2026-11-15")
    b = m.answer("Send an outgoing letter to Jazeera Tech Solutions about the contract renewal", "E1007", "2026-11-15")
    assert a["record_id"] == "IN-2026-0042" and b["record_id"] == "OUT-2026-0088"


def test_a_room_booked_now_is_taken_for_the_next_request():
    m = Moeen()
    first = m.answer("Book a room tomorrow at 13:00 for 20 people for 1 hour", "E1007", "2026-11-15")
    second = m.answer("Book a room tomorrow at 13:00 for 20 people for 1 hour", "E1007", "2026-11-15")
    assert first["decision"]["facts"]["room"] == "R-03" and second["decision"]["status"] == "rejected"


def test_task_for_an_unknown_owner_is_a_tool_error():
    out = Moeen().answer("Create a task for E9999 to update the brochure by 25 November", "E1007", "2026-11-15")
    assert "tool_error" in out["flags"]
