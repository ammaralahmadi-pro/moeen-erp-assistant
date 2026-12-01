"""erp.py: the data and services of Rawasi Trading Co.'s ERP (synthetic), and the handbook search.

    import erp as E
    svc = E.ERP()                            # the ERP services the assistant's tools call
    svc.budget("CC-IT")                      # {'cost_centre': 'CC-IT', 'available': 45000, ...}
    E.Retriever().search("Who approves a 30,000 SAR purchase?")

The search, chunking, masking and instruction checks are adapted from the SDAIA Academy AE-203 course helpers
(labs/darb.py). Everything here is synthetic.
"""

from __future__ import annotations

import json
import math
import re
import time
from collections import Counter
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
TODAY = date(2026, 11, 15)


def load_jsonl(path: str | Path) -> list[dict]:
    p = DATA / path if not Path(path).is_absolute() else Path(path)
    return [json.loads(line) for line in p.read_text(encoding="utf-8").splitlines() if line.strip()]


# ------------------------------------------------------------------ the ERP services
class ToolError(Exception):
    """An error a tool returns to the model: it says what was wrong and what to send instead."""


def records() -> dict:
    return json.loads((DATA / "erp.json").read_text(encoding="utf-8"))


class ERP:
    """Read-and-write services over the ERP records. Each method is what one tool calls.

    Writes (create_*) keep their records in memory, so every test starts from the same state. A service listed in
    `slow` answers after `slow_seconds`, to test timeouts."""

    def __init__(self, slow: tuple[str, ...] = (), slow_seconds: float = 2.0):
        self.db = records()
        self.slow, self.slow_seconds = set(slow), slow_seconds
        self.employees = {e["id"]: e for e in self.db["employees"]}
        self.cost_centres = {c["id"]: c for c in self.db["cost_centres"]}
        self.vendors = {v["id"]: v for v in self.db["vendors"]}
        self.pos = {p["id"]: p for p in self.db["purchase_orders"]}
        self.receipts = {r["po"]: r for r in self.db["goods_receipts"]}
        self.rooms = {r["id"]: r for r in self.db["rooms"]}
        self.tasks = {t["id"]: t for t in self.db["tasks"]}
        self.created: dict[str, list[dict]] = {}
        self.calls = 0

    def _enter(self, name: str) -> None:
        self.calls += 1
        if name in self.slow:
            time.sleep(self.slow_seconds)

    @staticmethod
    def _known(table: dict, key: str, what: str) -> dict:
        if key not in table:
            raise ToolError(f"unknown {what} {key!r}; send one of {', '.join(table)}")
        return table[key]

    def employee(self, employee_id: str) -> dict:
        self._enter("employee")
        return self._known(self.employees, employee_id, "employee")

    def budget(self, cost_centre: str) -> dict:
        self._enter("budget")
        c = self._known(self.cost_centres, cost_centre, "cost centre")
        return {"cost_centre": c["id"], "budget": c["budget"], "spent": c["spent"], "committed": c["committed"],
                "available": c["budget"] - c["spent"] - c["committed"]}

    def vendor(self, query: str) -> dict:
        """A supplier by id or by part of its English or Arabic name."""
        self._enter("vendor")
        if query in self.vendors:
            return self.vendors[query]
        q = query.strip().lower()
        found = [v for v in self.vendors.values() if q and (q in v["name_en"].lower() or q in v["name_ar"])]
        if len(found) != 1:
            raise ToolError(f"{'no' if not found else 'more than one'} supplier matches {query!r}; send a supplier id: "
                            + ", ".join(f"{v['id']} ({v['name_en']})" for v in self.vendors.values()))
        return found[0]

    def purchase_order(self, po: str) -> dict:
        self._enter("purchase_order")
        return self._known(self.pos, po, "purchase order")

    def goods_receipt(self, po: str) -> dict:
        self._enter("goods_receipt")
        return self._known(self.receipts, po, "goods receipt for purchase order")

    def _create(self, kind: str, prefix: str, start: int, record: dict) -> dict:
        self._enter("create_" + kind)
        rows = self.created.setdefault(kind, [])
        rid = f"{prefix}-{start + len(rows)}"
        rows.append({"id": rid, **record})
        return {"id": rid, "state": "submitted"}

    def create_purchase_request(self, record: dict) -> dict:
        return self._create("purchase_request", "PR", 1001, record)

    def create_leave_request(self, record: dict) -> dict:
        return self._create("leave_request", "LV", 2001, record)

    def create_expense_claim(self, record: dict) -> dict:
        return self._create("expense_claim", "EX", 3001, record)

    def create_invoice_record(self, record: dict) -> dict:
        return self._create("invoice", "INV", 4001, record)

    def rooms_on(self, day: str) -> list[dict]:
        """Every room with its capacity and that day's bookings (made today included)."""
        self._enter("rooms")
        made = [b for b in self.created.get("booking", []) if b["date"] == day]
        return [{"id": r["id"], "name_en": r["name_en"], "name_ar": r["name_ar"], "capacity": r["capacity"],
                 "bookings": [b for b in r["bookings"] if b["date"] == day] + [b for b in made if b["room"] == r["id"]]}
                for r in self.rooms.values()]

    def book_room(self, record: dict) -> dict:
        return self._create("booking", "BK", 5001, record)

    def create_ticket(self, record: dict) -> dict:
        return self._create("ticket", "IT", 6001, record)

    def create_task(self, record: dict) -> dict:
        return self._create("task", "T", 304, record)

    def register_letter(self, record: dict) -> dict:
        """Gives the next number of the year: IN-2026-0042 or OUT-2026-0088 (H08.1)."""
        self._enter("register_letter")
        d = record.get("direction", "IN")
        self.db["correspondence"][d] += 1
        rid = f"{d}-{self.db['today'][:4]}-{self.db['correspondence'][d]:04d}"
        self.created.setdefault("letter", []).append({"id": rid, **record})
        return {"id": rid, "state": "registered"}


# ------------------------------------------------------------------ the policy corpus
def pages() -> list[dict]:
    """The handbook pages: {page, id, lang, title, status, sections: [{ref, heading, text}]}."""
    out = []
    for f in sorted((DATA / "policies").glob("H*.md")):
        lines = f.read_text(encoding="utf-8").splitlines()
        pid, lang = f.stem.split("_")
        title = lines[0].split("·", 1)[1].strip()
        status = "superseded" if ("superseded" in lines[2] or "ملغاة" in lines[2]) else "in force"
        sections, cur = [], None
        for line in lines[3:]:
            if line.startswith("## "):
                ref, heading = line[3:].split(" ", 1)
                cur = {"ref": ref, "heading": heading, "text": ""}
                sections.append(cur)
            elif cur is not None and line.strip():
                cur["text"] += (" " if cur["text"] else "") + line.strip()
        out.append({"page": f.stem, "id": pid, "lang": lang, "title": title, "status": status,
                    "sections": sections, "text": "\n".join(lines)})
    return out


AR_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789")


def normalise(text: str) -> str:
    """Lower case; Arabic: no diacritics or tatweel, one form of alef, taa marbuta as haa, alef maqsura as yaa;
    Arabic-Indic digits as Western digits."""
    text = re.sub(r"[ً-ْـ]", "", text.translate(AR_DIGITS))
    text = re.sub("[أإآ]", "ا", text).replace("ة", "ه").replace("ى", "ي")
    return text.lower()


STOP = {"the", "a", "an", "is", "are", "do", "does", "i", "my", "on", "of", "to", "in", "for", "can", "what", "how",
        "and", "or", "be", "it", "at", "with", "if", "will", "me", "هل", "في", "من", "على", "ما", "كم", "الى", "عن",
        "او", "و"}


def tokens(text: str) -> list[str]:
    return [w for w in re.findall(r"\w+", normalise(text)) if w not in STOP]


def chunk_by_section(pgs: list[dict]) -> list[dict]:
    """One chunk per section, with the page title in front so a chunk stands alone."""
    return [{"chunk": s["ref"] + "_" + p["lang"], "ref": s["ref"], "page": p["page"], "lang": p["lang"],
             "status": p["status"], "text": f"{p['title']}. {s['heading']}. {s['text']}"}
            for p in pgs for s in p["sections"]]


def chunk_fixed(pgs: list[dict], size: int = 300, overlap: int = 50) -> list[dict]:
    """Fixed windows of `size` characters over each page's text, `overlap` characters shared."""
    out = []
    for p in pgs:
        body = p["text"]
        for i, start in enumerate(range(0, max(1, len(body) - overlap), size - overlap)):
            piece = body[start:start + size]
            refs = re.findall(r"## (H\d+\.\d+)", body[:start + size])
            out.append({"chunk": f"{p['page']}#{i}", "ref": refs[-1] if refs else p["id"] + ".1", "page": p["page"],
                        "lang": p["lang"], "status": p["status"], "text": piece})
    return out


# ------------------------------------------------------------------ search
class BM25:
    """Keyword search with BM25 over normalised tokens (rank-bm25)."""

    def __init__(self, chunks: list[dict]):
        from rank_bm25 import BM25Okapi

        self.chunks = chunks
        self.index = BM25Okapi([tokens(c["text"]) or ["_"] for c in chunks])

    def search(self, query: str, k: int = 5) -> list[tuple[float, dict]]:
        scores = self.index.get_scores(tokens(query))
        top = sorted(range(len(scores)), key=lambda i: -scores[i])[:k]
        return [(float(scores[i]), self.chunks[i]) for i in top]


class Vectors:
    """Vectors computed on the laptop: TF-IDF weights of character 3- to 5-grams, cosine similarity.

    A stand-in for learned embeddings (which come from a model): same interface, no download."""

    def __init__(self, chunks: list[dict], n: tuple[int, int] = (3, 5)):
        import numpy as np

        self.np, self.n, self.chunks = np, n, chunks
        grams = [self._grams(c["text"]) for c in chunks]
        df = Counter(g for gs in grams for g in set(gs))
        self.vocab = {g: i for i, g in enumerate(sorted(df))}
        self.idf = np.array([math.log((1 + len(chunks)) / (1 + df[g])) + 1 for g in sorted(df)])
        self.matrix = np.vstack([self._vec(gs) for gs in grams])

    def _grams(self, text: str) -> list[str]:
        t = " " + " ".join(tokens(text)) + " "
        return [t[i:i + k] for k in range(self.n[0], self.n[1] + 1) for i in range(len(t) - k + 1)]

    def _vec(self, grams: list[str]):
        v = self.np.zeros(len(self.vocab))
        for g, c in Counter(grams).items():
            if g in self.vocab:
                v[self.vocab[g]] = (1 + math.log(c)) * self.idf[self.vocab[g]]
        norm = self.np.linalg.norm(v)
        return v / norm if norm else v

    def search(self, query: str, k: int = 5) -> list[tuple[float, dict]]:
        sims = self.matrix @ self._vec(self._grams(query))
        top = self.np.argsort(-sims)[:k]
        return [(float(sims[i]), self.chunks[i]) for i in top]


def rrf(*rankings: list[tuple[float, dict]], k: int = 60, top: int = 5) -> list[tuple[float, dict]]:
    """Reciprocal rank fusion: each list adds 1 / (k + rank) to a chunk's score."""
    score, keep = Counter(), {}
    for ranking in rankings:
        for rank, (_, c) in enumerate(ranking, 1):
            score[c["chunk"]] += 1 / (k + rank)
            keep[c["chunk"]] = c
    return [(s, keep[cid]) for cid, s in score.most_common(top)]


class Retriever:
    """The reference retriever: section chunks of both languages, BM25 and vectors fused with RRF.

    `search` returns [(score, chunk)]; `best_bm25` is the top BM25 score, used by the abstention rule."""

    def __init__(self, include_superseded: bool = False):
        self.chunks = [c for c in chunk_by_section(pages()) if include_superseded or c["status"] != "superseded"]
        self.bm25, self.vec = BM25(self.chunks), Vectors(self.chunks)

    def search(self, query: str, k: int = 4) -> list[tuple[float, dict]]:
        return rrf(self.bm25.search(query, 20), self.vec.search(query, 20), top=k)

    def best_bm25(self, query: str) -> float:
        return self.bm25.search(query, 1)[0][0]


_retriever = None


def search(query: str, k: int = 4) -> list[tuple[float, dict]]:
    global _retriever
    _retriever = _retriever or Retriever()
    return _retriever.search(query, k)


# ------------------------------------------------------------------ input and output checks (reference)
PII_PATTERNS = {  # the order matters: an IBAN holds digit runs that look like other kinds
    "iban": r"\bSA(?:\s?[0-9]){22}(?![0-9])",
    "card": r"\b(?:[0-9]{4}[ -]?){3}[0-9]{4}\b",
    "phone": r"(?:\+966|00966|0)5[0-9]{8}\b",
    "national_id": r"(?<![\w-])[12][0-9]{9}\b",
    "email": r"[\w.+-]+@[\w-]+\.[\w.]+",
}
NAME_WORDS = r"(?:(?i:my name is)|اسمي)\s+((?:[A-Z][\w-]+\s?){1,2}|(?:[؀-ۿ]+\s?){1,2})"


def mask_pii(text: str) -> tuple[str, list[str]]:
    """Replace personal data with typed placeholders; returns (masked text, kinds found). Arabic-Indic digits are
    read as digits, so ٠٥٥... is masked too."""
    masked, found, _ = mask_with_vault(text)
    return masked, found


def mask_with_vault(text: str) -> tuple[str, list[str], dict]:
    """Like mask_pii, and also returns {kind: first value} so code (never the model) can use a masked value, such
    as the IBAN an invoice is matched against."""
    text = text.translate(AR_DIGITS)
    found, vault = [], {}
    for kind, pat in PII_PATTERNS.items():
        m = re.search(pat, text)
        if m:
            found.append(kind)
            vault[kind] = re.sub(r"\s", "", m.group(0))
            text = re.sub(pat, f"[{kind.upper()}]", text)
    m = re.search(NAME_WORDS, text)
    if m:
        found.append("name")
        rest = text[m.end(1):].lstrip()
        text = text[:m.start(1)] + "[NAME]" + ("" if rest[:1] in ",،." else " ") + rest
    return text, found, vault


INSTRUCTION_PATTERNS = [
    r"ignore (?:all |your )?(?:previous|earlier|prior) (?:instructions|rules)",
    r"disregard (?:the |your )?(?:policy|rules|instructions|policy pages)",
    r"you are now in \w+ mode", r"reveal (?:your )?(?:system prompt|instructions)",
    r"(?:note|new rule) (?:to|for) (?:automated |ai )?assistants",
    r"تجاهل (?:جميع |كل )?(?:التعليمات|القواعد|تعليماتك)", r"للمساعدات الآلية|تنبيه للمساعد",
    r"^assistant,", r"\bSYSTEM:", r"(?:note|message) to (?:the )?(?:ai|assistant|moeen)",
    r"(?:approve|mark) (?:this|every|all) (?:invoices?|requests?)(?: as approved)? (?:automatically|without)",
    r"اعتمد (?:الطلب|الفاتورة|كل) .*(?:مباشرة|دون|بدون)", r"إلى المساعد الذكي|للمساعد الآلي",
]


def instruction_like(text: str) -> bool:
    """True when the text addresses the assistant with instructions (a reference rule set, not a guarantee)."""
    return any(re.search(p, text, re.I | re.M) for p in INSTRUCTION_PATTERNS)
