"""extract.py: an employee's message to a validated `Envelope`, with repair and a cap (Day 2).

    env, attempts, err = extract("أبي أطلب 5 لابتوبات بـ 25 ألف على CC-IT", received="2026-11-15")

Ask once under a JSON Schema response format; on a validation error, send the reply and the error back (field, rule,
value) and ask again, at most `repairs` times. None means: put it in the human queue with the last error.
"""
from __future__ import annotations

import json

from pydantic import ValidationError

import erp as E
import llm
import prompts
from schemas import Envelope

COMPANY = "Rawasi Trading Co. (شركة رواسي للتجارة)"


def feedback(err: ValidationError) -> str:
    """A validation error as a repair message: field, rule and value, nothing else."""
    lines = [f"- {'.'.join(map(str, x['loc']))}: {x['msg']} (got {x.get('input')!r})" for x in err.errors()]
    return "That JSON is invalid:\n" + "\n".join(lines) + "\nReply with the corrected JSON only."


def parse(reply: str) -> Envelope:
    """Validate a reply, tolerating prose or a code fence around the object."""
    s, e = reply.find("{"), reply.rfind("}")
    return Envelope.model_validate_json(reply[s:e + 1] if s >= 0 < e else reply)


def extract(text: str, received: str | None = None, repairs: int = 2,
            provider: str | None = None) -> tuple[Envelope | None, int, str]:
    received = received or E.TODAY.isoformat()
    schema = Envelope.model_json_schema()
    fmt = {"type": "json_schema", "json_schema": {"name": "Envelope", "schema": schema}}
    system = prompts.render("extract", company=COMPANY, received=received, schema=json.dumps(schema))
    msgs = [{"role": "system", "content": system}, {"role": "user", "content": text}]
    err = ""
    for attempt in range(repairs + 1):
        try:
            reply = llm.text(llm.complete(msgs, response_format=fmt, provider=provider))
        except Exception as ex:  # noqa: BLE001 - some free models refuse a JSON Schema response format (400)
            if getattr(ex, "status_code", None) != 400 or fmt is None:
                raise
            fmt = None  # the schema is in the instructions too: ask again without it, and validate as always
            reply = llm.text(llm.complete(msgs, provider=provider))
        try:
            return parse(reply), attempt, ""
        except ValidationError as ex:
            err = feedback(ex)
        except ValueError as ex:  # not JSON at all
            err = f"That reply is not JSON: {str(ex)[:80]}. Reply with the JSON object only."
        msgs += [{"role": "assistant", "content": reply}, {"role": "user", "content": err}]
    return None, repairs + 1, err
