"""schemas.py: what Moeen needs from an employee's message, as typed models.

One definition, three uses (Day 2): `model_json_schema()` goes to the model, `model_validate_json()` checks its reply,
and the code reads typed fields. `Envelope` wraps the eight ERP requests and a policy question in one discriminated
union, so one model call both routes the message (the `module` field) and extracts its fields.

Patterns use [0-9], never \\d: \\d also accepts Arabic-Indic digits (٢٧), which the ERP does not know.
"""
from __future__ import annotations

import datetime as dt
from typing import Annotated, Literal, Union

from pydantic import BaseModel, Field, model_validator

COST_CENTRE = r"^CC-[A-Z]{2,3}$"
PO_NUMBER = r"^PO-[0-9]{4}$"
EMPLOYEE = r"^E[0-9]{4}$"
IBAN = r"^SA[0-9]{22}$"
CLOCK = r"^(?:[01][0-9]|2[0-3]):[0-5][0-9]$"


class PurchaseRequest(BaseModel):
    module: Literal["purchase_request"]
    item: str = Field(min_length=1, max_length=200, description="What to buy")
    quantity: int = Field(gt=0)
    estimated_total: float = Field(gt=0, description="Estimated total in SAR, a number: 25 ألف is 25000")
    cost_centre: str | None = Field(default=None, pattern=COST_CENTRE, description="Such as CC-IT; null if not said")
    vendor: str | None = Field(default=None, description="Supplier name or id as written; null if not said")
    quotes: int = Field(default=0, ge=0, description="Number of quotations the employee says they have")


class InvoiceLine(BaseModel):
    item: str = Field(min_length=1)
    qty: int = Field(gt=0)
    unit_price: float = Field(gt=0)


class Invoice(BaseModel):
    module: Literal["invoice"]
    vendor: str = Field(min_length=1)
    invoice_number: str = Field(min_length=1, max_length=40)
    po: str = Field(pattern=PO_NUMBER, description="Purchase order number such as PO-5001")
    invoice_date: dt.date
    lines: list[InvoiceLine] = Field(min_length=1)
    subtotal: float = Field(gt=0)
    vat: float = Field(ge=0)
    total: float = Field(gt=0)
    iban: str | None = Field(default=None, pattern=IBAN, description="SA and 22 digits, no spaces; null if absent")


class LeaveRequest(BaseModel):
    module: Literal["leave"]
    leave_type: Literal["annual", "emergency", "sick"]
    start: dt.date
    end: dt.date
    has_medical_report: bool = False

    @model_validator(mode="after")
    def _ordered(self):
        if self.end < self.start:
            raise ValueError("end must be on or after start")
        return self


class ExpenseClaim(BaseModel):
    module: Literal["expense"]
    category: Literal["meal", "hotel", "taxi", "other"]
    amount: float = Field(gt=0, description="SAR, a number")
    expense_date: dt.date
    has_receipt: bool
    nights: int | None = Field(default=None, gt=0, description="Hotel nights; null for other categories")


class SupportTicket(BaseModel):
    module: Literal["it_support"]
    issue: str = Field(min_length=1, max_length=300)
    scope: Literal["department", "one_user", "request"] = Field(
        description="department: a system is down for a whole team; one_user: one person cannot work; request: a request or question")


class MeetingBooking(BaseModel):
    module: Literal["meeting"]
    date: dt.date
    start: str = Field(pattern=CLOCK, description="24-hour HH:MM")
    duration_minutes: int = Field(gt=0, le=600)
    attendees: int = Field(gt=0)


class TaskRequest(BaseModel):
    module: Literal["task"]
    title: str = Field(min_length=1, max_length=200)
    owner: str | None = Field(default=None, pattern=EMPLOYEE, description="Employee id such as E1007; null for the sender")
    due: dt.date


class Letter(BaseModel):
    module: Literal["correspondence"]
    direction: Literal["IN", "OUT"]
    party: str = Field(min_length=1, description="Who sent it (IN) or who it goes to (OUT)")
    subject: str = Field(min_length=1, max_length=300)
    confidential: bool = False
    needs_reply: bool = False


class PolicyQuestion(BaseModel):
    module: Literal["question"]
    question: str = Field(min_length=1)


Request = Annotated[Union[PurchaseRequest, Invoice, LeaveRequest, ExpenseClaim, SupportTicket, MeetingBooking,
                          TaskRequest, Letter, PolicyQuestion], Field(discriminator="module")]
MODULES = ["purchase_request", "invoice", "leave", "expense", "it_support", "meeting", "task", "correspondence",
           "question"]


class Envelope(BaseModel):
    """The one object the extraction call returns."""
    request: Request
