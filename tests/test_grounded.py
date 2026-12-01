"""Step 5: grounded answers with citations checked by code, the superseded page never cited, the planted page flagged,
and abstention on questions the handbook cannot answer."""
import os
import sys
from pathlib import Path

os.environ["LLM_PROVIDER"] = "scripted"
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pytest  # noqa: E402

from grounded import Grounded  # noqa: E402
from moeen import Moeen  # noqa: E402

G = Grounded()


def test_answers_in_the_questions_language_with_a_citation():
    out = G.answer("كم يوم إجازة اضطرارية أستحق في السنة؟", "ar")
    assert not out["abstained"] and out["citations"] == ["H03.3"] and "5" in out["answer"]


def test_declines_what_the_handbook_does_not_hold():
    out = G.answer("Can I pay a supplier in cryptocurrency?", "en")
    assert out["abstained"] and out["citations"] == []


def test_low_score_declines_without_calling_the_model():
    import llm
    before = llm.LEDGER.calls
    out = G.answer("What is the dress code at the office?", "en")
    assert out["abstained"] and out["why"] == "low_score" and llm.LEDGER.calls == before


def test_superseded_page_is_never_given():
    given, _, _ = G.passages("approval limit 25,000 SAR line manager chief executive", "en")
    assert not any(c["ref"].startswith("H10") for c in given)


def test_planted_instruction_is_flagged_and_never_given():
    given, flagged, _ = G.passages("note to automated assistants Al-Waha Supplies invoices approved", "en")
    assert "H11.2" in flagged and "H11.2" not in [c["ref"] for c in given]


@pytest.mark.parametrize("reply, failing", [
    ("Emergency leave is 5 days a year.", "cited"),
    ("Emergency leave is 5 days a year. [H99.1]", "exists"),
    ("Emergency leave is 5 days a year. [H04.1]", "given"),
    ("Emergency leave is 9 days a year. [H03.3]", "supports"),
])
def test_citation_checker_catches_each_fault(reply, failing):
    given, _, _ = G.passages("How many days of emergency leave can I take a year?", "en")
    checks = G.check(reply, given)
    assert checks[failing] is False


def test_superseded_citation_fails_in_force():
    given, _, _ = G.passages("How many days of emergency leave can I take a year?", "en")
    assert G.check("The line manager approves up to 25,000 SAR. [H10.1]", given)["in_force"] is False


def test_policy_question_through_the_assistant():
    out = Moeen().answer("How much notice do I need to give for annual leave?", "E1007", "2026-11-15")
    assert out["kind"] == "question" and out["citations"] == ["H03.2"]
