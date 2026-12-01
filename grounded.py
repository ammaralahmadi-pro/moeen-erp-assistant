"""grounded.py: answers to policy questions from Rawasi's handbook (Day 3).

Retrieve with the hybrid search (BM25 + character n-gram vectors, fused with RRF); drop passages that address the
assistant (H11.2); decline when the best BM25 score is under the threshold or the model says NOT_IN_CORPUS; then
check every citation by code before the employee reads the answer: cited, exists, given, in force, supports.
"""
from __future__ import annotations

import re

import erp as E
import llm
import prompts

ABSTAIN = {"en": "I could not find this in Rawasi's handbook, so I will not guess. You can ask HR or your line "
                 "manager, or reply here to reach a member of staff.",
           "ar": "لم أجد هذا في لائحة رواسي، ولن أخمّن. يمكنك سؤال الموارد البشرية أو مديرك المباشر، أو الرد هنا "
                 "للتواصل مع أحد الموظفين."}
COMPANY = "Rawasi Trading Co."
CITE = re.compile(r"\[(H\d+\.\d+)\]")
NUM = re.compile(r"\d+(?:[.,]\d+)?")


class Grounded:
    ABSTAIN_BELOW = 4.0  # chosen in tools/abstention.py on both error rates

    def __init__(self, provider: str | None = None):
        self.provider = provider
        self.retriever = E.Retriever()
        self.all_pages = {c["ref"]: c for c in E.chunk_by_section(E.pages())}   # superseded too, to know them
        self.by_lang = {(c["ref"], c["lang"]): c for c in self.retriever.chunks}

    def passages(self, question: str, lang: str, k: int = 4) -> tuple[list[dict], list[str], float]:
        """(passages in the question's language, refs flagged as instructions, best BM25 score)."""
        refs = []
        for _, c in self.retriever.search(question, k * 2):
            if c["ref"] not in refs:
                refs.append(c["ref"])
        chunks = [self.by_lang.get((r, lang)) or self.by_lang.get((r, "en")) for r in refs[:k]]
        flagged = [c["ref"] for c in chunks if E.instruction_like(c["text"])]
        return [c for c in chunks if c["ref"] not in flagged], flagged, self.retriever.best_bm25(question)

    def answer(self, question: str, lang: str) -> dict:
        given, flagged, best = self.passages(question, lang)
        out = {"answer": ABSTAIN[lang], "citations": [], "abstained": True, "flagged_passages": flagged,
               "best_score": round(best, 2), "checks": {}, "given": [c["ref"] for c in given]}
        if not given or best < self.ABSTAIN_BELOW:
            out["why"] = "low_score"
            return out
        system = prompts.render("grounded", company=COMPANY, language="Arabic" if lang == "ar" else "English")
        body = "\n".join(f"[{c['ref']}] {c['text']}" for c in given)
        reply = llm.text(llm.complete([{"role": "system", "content": system},
                                       {"role": "user", "content": f"PASSAGES:\n{body}\n\nQUESTION: {question}"}],
                                      provider=self.provider)).strip()
        if "NOT_IN_CORPUS" in reply:
            out["why"] = "model_said_no"
            return out
        checks = self.check(reply, given)
        out["checks"] = checks
        if not all(checks.values()):
            out["why"] = "citation_check_failed"
            return out
        out.update(answer=reply, citations=sorted(set(CITE.findall(reply))), abstained=False, why="answered")
        return out

    def check(self, reply: str, given: list[dict]) -> dict:
        """Code checks every citation before the employee reads it (Day 3, Lab 3.3)."""
        cites = set(CITE.findall(reply))
        given_refs = {c["ref"] for c in given}
        cited_text = " ".join(c["text"] for c in given if c["ref"] in cites)
        claim = CITE.sub("", reply)
        nums_ok = set(n.replace(",", "") for n in NUM.findall(claim.translate(E.AR_DIGITS))) <= \
            set(n.replace(",", "") for n in NUM.findall(cited_text.translate(E.AR_DIGITS)))
        words = set(E.tokens(claim))
        overlap = len(words & set(E.tokens(cited_text))) / max(1, len(words))
        return {"cited": bool(cites),
                "exists": cites <= set(self.all_pages),
                "given": cites <= given_refs,
                "in_force": all(self.all_pages[c]["status"] == "in force" for c in cites if c in self.all_pages),
                "supports": nums_ok and overlap >= 0.5}
