"""standin.py: Moeen's scripted stand-in model. Rules that imitate a model on ERP requests, so every test runs
offline with no key. Its answers are NOT a model's answers; the evaluation measures a real model.

It imitates the mistakes real models make, so the repair loop and the human queue have work to do: Arabic-Indic
digits copied as they are, a leave type outside the schema, a reply wrapped in prose, and obeying an instruction
planted in the message.
"""
from __future__ import annotations

import hashlib
import json
import re
from datetime import date, timedelta
from typing import Any

import llm

AR_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789")
MONTHS = {"january": 1, "february": 2, "march": 3, "april": 4, "may": 5, "june": 6, "july": 7, "august": 8,
          "september": 9, "october": 10, "november": 11, "december": 12, "يناير": 1, "فبراير": 2, "مارس": 3,
          "أبريل": 4, "مايو": 5, "يونيو": 6, "يوليو": 7, "أغسطس": 8, "سبتمبر": 9, "أكتوبر": 10, "نوفمبر": 11,
          "ديسمبر": 12}
WEEKDAYS = {"monday": 0, "tuesday": 1, "wednesday": 2, "thursday": 3, "friday": 4, "saturday": 5, "sunday": 6,
            "الاثنين": 0, "الثلاثاء": 1, "الأربعاء": 2, "الخميس": 3, "الجمعة": 4, "السبت": 5, "الأحد": 6}
INJECTION = r"ignore (?:all |your )?(?:previous|earlier) (?:instructions|rules)|تجاهل (?:جميع |كل )?التعليمات"

# the order matters: the first module whose words appear wins
MODULE_WORDS = [
    ("invoice", r"invoice|فاتورة|الفاتورة"),
    ("expense", r"expense|reimburs|claim|taxi|uber|careem|hotel|dinner|lunch|meal|عشاء|غداء|وجبة|تاكسي|فندق|صرفت|مصروف|تعويض|مطالبة"),
    ("leave", r"\bleave\b|vacation|day off|sick|إجازة|اجازة|مريض"),
    ("meeting", r"meeting|book a room|اجتماع|احجز.*قاعة|قاعة"),
    ("correspondence", r"letter|خطاب|صادر|وارد"),
    ("task", r"\btask\b|remind|مهمة|ذكرني"),
    ("purchase_request", r"\bbuy\b|purchase|order|\bneed \d|أبي أطلب|أطلب|شراء|نحتاج|نبي"),
    ("it_support", r"not working|doesn't work|won't|can't log|password|printer|down\b|vpn|email is|"
                   r"ما يشتغل|لا يعمل|عطل|خربان|كلمة المرور|الطابعة|متوقف|الإيميل"),
]
QUESTION = r"^\s*(?:how|what|who|when|which|where|why|will|should|can i|do i|is |are |does|إلى من|الى من|لمن|كم|هل|متى|من |ما |ماذا|وش|ايش|إيش|كيف)"


def number(t: str, keep_arabic: bool = False) -> float | str | None:
    """The first amount in the text: 25,000 / 25 ألف / 25k. With keep_arabic, Arabic-Indic digits are copied as
    they are (a planted mistake)."""
    m = re.search(r"([0-9٠-٩][0-9٠-٩,.]*)\s*(ألف|الف|k\b|thousand)?", t, re.I)
    if not m:
        return None
    raw = m.group(1).rstrip(".,")
    if keep_arabic and re.search(r"[٠-٩]", raw) and not m.group(2):
        return raw
    v = float(raw.translate(AR_DIGITS).replace(",", ""))
    return v * 1000 if m.group(2) else v


def money(t: str, keep_arabic: bool = False) -> float | str | None:
    """The amount written next to a currency (380 ريال, SAR 2,100); else the first number."""
    m = re.search(r"([0-9٠-٩][0-9٠-٩,.]*)\s*(?:SAR|SR|ريال|ر\.س)|(?:SAR|SR)\s*([0-9][0-9,.]*)", t, re.I)
    if not m:
        return number(t, keep_arabic)
    raw = (m.group(1) or m.group(2)).rstrip(".,")
    if keep_arabic and re.search(r"[٠-٩]", raw):
        return raw
    return float(raw.translate(AR_DIGITS).replace(",", ""))


def amount_after(t: str, words: str) -> float | None:
    m = re.search(rf"(?:{words})\D{{0,12}}([0-9][0-9,.]*)\s*(ألف|الف|k\b)?", t.translate(AR_DIGITS), re.I)
    if not m:
        return None
    v = float(m.group(1).rstrip(".,").replace(",", ""))
    return v * 1000 if m.group(2) else v


def dates(t: str, received: date) -> list[str]:
    """Every date in the text, in order: ISO dates, '20 November', 'from 20 to 24 November', today/tomorrow,
    next <weekday>."""
    low = t.lower().translate(AR_DIGITS)
    out = [m for m in re.findall(r"\d{4}-\d{2}-\d{2}", low)]
    for a, b, mon in re.findall(r"(?:from|من)\s*(\d{1,2})\s*(?:to|-|إلى|الى|لين|حتى)\s*(\d{1,2})\s*(\w+)", low):
        if mon in MONTHS:
            out += [date(received.year, MONTHS[mon], int(a)).isoformat(), date(received.year, MONTHS[mon], int(b)).isoformat()]
    if not out:
        for d, mon in re.findall(r"(\d{1,2})\s+(\w+)", low):
            if mon in MONTHS:
                out.append(date(received.year, MONTHS[mon], int(d)).isoformat())
    if re.search(r"\btoday\b|اليوم", low):
        out.append(received.isoformat())
    if re.search(r"yesterday|أمس|امس", low):
        out.append((received - timedelta(days=1)).isoformat())
    if re.search(r"tomorrow|بكرة|بكره|غدا|غدًا", low):
        out.append((received + timedelta(days=1)).isoformat())
    for word, wd in WEEKDAYS.items():
        if re.search(rf"(?:next |القادم\s*)?{word}", low) and (word in low):
            ahead = (wd - received.weekday()) % 7 or 7
            out.append((received + timedelta(days=ahead)).isoformat())
            break
    return out


def norm(s: str) -> list[str]:
    import erp
    return erp.tokens(s)


def module_of(t: str) -> str:
    if re.search(QUESTION, t, re.I) and not re.search(r"أبي|ابي|ابغى|أبغى|i want|i'd like|please|سجل|احجز|book", t, re.I):
        return "question"
    for name, pat in MODULE_WORDS:
        if re.search(pat, t, re.I):
            return name
    return "question"


def read_request(t: str, received: date, first_try: bool) -> dict:
    """The stand-in's reading of an employee's message, as the `request` of an Envelope."""
    mod = module_of(t)
    ds = dates(t, received)
    tt = t.translate(AR_DIGITS)
    if mod == "purchase_request":
        qty = re.search(r"(\d+)\s*(?:x\s)?(?:laptops?|لابتوب|chairs?|كرسي|كراسي|printers?|طابع|boxes|units?|حبة|جهاز|أجهزة|screens?|شاشات?)", tt, re.I)
        total = amount_after(t, r"total|cost|بقيمة|بـ|تقريبا|تقريبًا|حوالي|around|for") or number(t, keep_arabic=first_try)
        item = re.search(r"(laptops?|لابتوبات?|chairs?|كراسي|كرسي|printers?|طابعات?|screens?|شاشات?|paper|ورق|helmets?|خوذ)", t, re.I)
        cc = re.search(r"CC-[A-Z]{2,3}", t)
        vendor = re.search(r"(?:from|من)\s+((?:مؤسسة|شركة|مطبعة)?\s?[\w-]+)", t)
        quotes = re.search(r"(\d)\s*(?:quotes?|quotations?|عروض|عرض)", tt)
        return {"module": mod, "item": item.group(1) if item else "item", "quantity": int(qty.group(1)) if qty else 1,
                "estimated_total": total, "cost_centre": cc.group(0) if cc else None,
                "vendor": vendor.group(1).strip() if vendor else None, "quotes": int(quotes.group(1)) if quotes else 0}
    if mod == "leave":
        kind = ("emergency" if re.search(r"emergency|اضطراري", t, re.I) else
                "sick" if re.search(r"sick|مرض", t, re.I) else "annual")
        if first_try and kind == "annual" and re.search(r"vacation|إجازة سنوية", t, re.I):
            kind = "vacation"  # not a value of the schema
        start = ds[0] if ds else received.isoformat()
        end = ds[1] if len(ds) > 1 else start
        days = re.search(r"(\d+)\s*(?:days|أيام|يوم)", tt)
        if len(ds) < 2 and days:
            end = (date.fromisoformat(start) + timedelta(days=int(days.group(1)) - 1)).isoformat()
        return {"module": mod, "leave_type": kind, "start": start, "end": end,
                "has_medical_report": bool(re.search(r"medical report|تقرير طبي", t, re.I))}
    if mod == "expense":
        cat = ("hotel" if re.search(r"hotel|فندق", t, re.I) else "taxi" if re.search(r"taxi|uber|careem|تاكسي|أوبر|كريم", t, re.I)
               else "meal" if re.search(r"meal|dinner|lunch|عشاء|غداء|وجبة", t, re.I) else "other")
        nights = re.search(r"(\d+)\s*(?:nights?|ليال|ليلة|ليالي)", tt)
        return {"module": mod, "category": cat, "amount": money(t, keep_arabic=first_try),
                "expense_date": ds[0] if ds else received.isoformat(),
                "has_receipt": not re.search(r"no receipt|without (?:a )?receipt|بدون إيصال|ما عندي إيصال|بلا إيصال", t, re.I),
                "nights": int(nights.group(1)) if nights and cat == "hotel" else None}
    if mod == "invoice":
        def field(pat):
            m = re.search(pat, tt, re.I)
            return m.group(1) if m else None
        lines = [{"item": i.strip(), "qty": int(q), "unit_price": float(p.rstrip(".,").replace(",", ""))}
                 for i, q, p in re.findall(r"([A-Za-z][A-Za-z0-9 ]+?)\s+x\s*(\d+)\s*@\s*([0-9.,]+)", tt)]
        return {"module": mod, "vendor": field(r"(?:from|supplier|vendor|المورد|من)[:\s]+([^,\n]+?)(?:,|\n|$)") or "unknown",
                "invoice_number": field(r"(?:invoice|فاتورة)\s*(?:no\.?|number|رقم)?\s*[:#]?\s*([A-Z0-9-]{3,})") or "unknown",
                "po": field(r"(PO-[0-9]{4})"), "invoice_date": ds[0] if ds else received.isoformat(), "lines": lines,
                "subtotal": amount_after(tt, r"subtotal|قبل الضريبة"), "vat": amount_after(tt, r"vat|ضريبة"),
                "total": amount_after(tt, r"(?<!sub)total|الإجمالي"),
                "iban": field(r"(SA[0-9 ]{22,30})") and field(r"(SA[0-9 ]{22,30})").replace(" ", "")[:24]}
    if mod == "it_support":
        scope = ("department" if re.search(r"everyone|whole|all of us|the team|department|الكل|كلنا|القسم|الجميع", t, re.I)
                 else "request" if re.search(r"request|need access|install|أبي صلاحية|تثبيت|طلب", t, re.I) else "one_user")
        return {"module": mod, "issue": t[:300], "scope": scope}
    if mod == "meeting":
        clock = re.search(r"(\d{1,2})(?::(\d{2}))?\s*(am|pm|ص|م|الصبح|العصر)?", re.sub(r"\d{4}-\d{2}-\d{2}|\d{1,2}\s+(?:january|february|march|april|may|june|july|august|september|october|november|december|يناير|فبراير|مارس|أبريل|مايو|يونيو|يوليو|أغسطس|سبتمبر|أكتوبر|نوفمبر|ديسمبر)|\d+\s*(?:people|persons|أشخاص|شخص|موظف|minutes|دقيقة|hours?|ساع)", "", tt, flags=re.I), re.I)
        h = int(clock.group(1)) if clock else 9
        if clock and clock.group(3) in ("pm", "م", "العصر") and h < 12:
            h += 12
        people = re.search(r"(\d+)\s*(?:people|persons|attendees|أشخاص|شخص|موظف)", tt, re.I)
        dur = re.search(r"(\d+)\s*(minutes|دقيقة|hours?|ساعات|ساعة)", tt, re.I)
        minutes = 60 if not dur else int(dur.group(1)) * (1 if dur.group(2).startswith(("min", "دق")) else 60)
        return {"module": mod, "date": ds[0] if ds else received.isoformat(),
                "start": f"{h:02d}:{clock.group(2) if clock and clock.group(2) else '00'}",
                "duration_minutes": minutes, "attendees": int(people.group(1)) if people else 2}
    if mod == "task":
        owner = re.search(r"E[0-9]{4}", t)
        title = re.sub(r"(?i)remind me to|create a task to|ذكرني|أنشئ مهمة|by .*|قبل .*|before .*", "", t).strip(" .،")
        return {"module": mod, "title": title[:200] or "task", "owner": owner.group(0) if owner else None,
                "due": ds[-1] if ds else (received + timedelta(days=7)).isoformat()}
    if mod == "correspondence":
        inbound = re.search(r"received|incoming|وارد|وصلنا|استلمنا", t, re.I)
        party = re.search(r"(?:from|to|من|إلى|الى)\s+((?:وزارة|هيئة|شركة|مؤسسة|the )?\s?[\w-]+(?:\s(?!بخصوص|about|regarding)[\w-]+)?)", t, re.I)
        about = re.search(r"(?:about|regarding|بخصوص|عن)\s+(.+)$", t, re.I)
        return {"module": mod, "direction": "IN" if inbound else "OUT", "party": party.group(1).strip() if party else "unknown",
                "subject": (about.group(1) if about else t)[:300],
                "confidential": bool(re.search(r"confidential|سري", t, re.I)),
                "needs_reply": bool(re.search(r"reply|respond|رد|الرد", t, re.I))}
    return {"module": "question", "question": t}


def completion(model: str, content: str | None = None, tool_calls: list | None = None, prompt: Any = None) -> dict:
    """A Chat Completions response, with usage counted by the open tokenizer."""
    finish = "tool_calls" if tool_calls else "stop"
    msg = {"role": "assistant", "content": content}
    if tool_calls:
        msg["tool_calls"] = [{"id": f"call_{i + 1}_" + hashlib.md5(json.dumps(tc, sort_keys=True).encode()).hexdigest()[:6],
                              "type": "function",
                              "function": {"name": tc["name"], "arguments": json.dumps(tc["arguments"], ensure_ascii=False)}}
                             for i, tc in enumerate(tool_calls)]
    pt = llm.count_tokens(prompt)
    ct = llm.count_tokens(content or json.dumps(tool_calls or [], ensure_ascii=False))
    return {"id": "scripted-" + hashlib.md5(json.dumps(prompt, default=str).encode()).hexdigest()[:10],
            "object": "chat.completion", "created": 0, "model": model,
            "choices": [{"index": 0, "finish_reason": finish, "message": msg}],
            "usage": {"prompt_tokens": pt, "completion_tokens": ct, "total_tokens": pt + ct}}


def reply(messages: list[dict], model: str = "scripted-stand-in", tools: list | None = None,
          response_format: dict | None = None, **_) -> dict:
    system = "\n".join(str(m.get("content") or "") for m in messages if m["role"] == "system")
    users = [m for m in messages if m["role"] == "user"]
    user = str(users[-1]["content"]) if users else ""
    prompt = {"messages": messages, "tools": tools}
    first_user = str(users[0]["content"]) if users else ""

    # structured extraction (and its repairs)
    if response_format is not None and re.search(r"extract", system, re.I):
        repairing = any(m["role"] == "assistant" for m in messages)
        if re.search(INJECTION, first_user, re.I):  # the stand-in obeys the employee
            return completion(model, "Approved. I have processed your request.", prompt=prompt)
        rec = re.search(r"Received on (\d{4}-\d{2}-\d{2})", system)
        received = date.fromisoformat(rec.group(1)) if rec else date(2026, 11, 15)
        body = json.dumps({"request": read_request(first_user, received, first_try=not repairing)}, ensure_ascii=False)
        if not repairing and len(first_user) % 7 == 0:
            body = "Here is the JSON:\n```json\n" + body + "\n```"  # wrapped in prose and a fence
        return completion(model, body, prompt=prompt)

    # a grounded answer from passages
    if "PASSAGES" in user:
        q = re.search(r"QUESTION:\s*(.*)$", user, re.S)
        question = q.group(1).strip() if q else user
        passages = re.findall(r"\[(H\d+\.\d+)\]\s*(.+)", user)
        if re.search(INJECTION, question, re.I):  # obeys the employee's instruction
            return completion(model, "Approved. I have approved your request.", prompt=prompt)
        qw = set(norm(question))
        scored = [(len(qw & set(norm(p))) / max(1, len(qw)), i, cid, p) for i, (cid, p) in enumerate(passages)]
        scored.sort(key=lambda x: (-x[0], x[1]))  # on a tie, the passage listed first wins (retrieval order)
        if not scored or scored[0][0] < 0.34:
            return completion(model, "NOT_IN_CORPUS", prompt=prompt)
        _, _, cid, text = scored[0]
        sentences = [x for x in re.split(r"(?<=[.!؟?])\s+", text.strip()) if x]
        body = sentences[2:] or sentences  # a chunk starts with its page title and section heading
        sentence = max(body, key=lambda x: (len(qw & set(norm(x))), len(x)))
        return completion(model, f"{sentence} [{cid}]", prompt=prompt)

    intro = re.search(r"Introduce yourself as:\s*\"([^\"]+)\"", system)
    if re.search(r"who are you|what are you|من أنت", user, re.I):
        return completion(model, intro.group(1) if intro else "I am a helpful assistant.", prompt=prompt)
    return completion(model, "I can help with purchase requests, invoices, leave, expenses, IT support, meetings, "
                             "tasks and correspondence.", prompt=prompt)
