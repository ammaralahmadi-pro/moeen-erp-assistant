"""Write Rawasi Trading Co.'s synthetic data: the handbook pages (data/policies/) and the ERP records (data/erp.json).

    python tools/make_data.py

Everything is synthetic and deterministic: the same files on every run. No real person, company or account.
"""
import json
import random
from pathlib import Path

from policies_src import PAGES

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
TODAY = "2026-11-15"  # a Sunday: the first working day of the week at Rawasi


def write_policies() -> int:
    out = DATA / "policies"
    out.mkdir(parents=True, exist_ok=True)
    for old in out.glob("H*.md"):
        old.unlink()
    n = 0
    for p in PAGES:
        for lang, i in (("en", 0), ("ar", 1)):
            if lang == "en":
                status = "in force" if p["status"] == "in force" else "superseded by H01"
                head = f"Status: {status}. Language: English. Edition: 2026."
            else:
                status = "سارية" if p["status"] == "in force" else "ملغاة، وحلّت محلها H01"
                head = f"الحالة: {status}. اللغة: العربية. الإصدار: 2026."
            lines = [f"# {p['id']} · {p['title'][i]}", "", head, ""]
            for k, sec in enumerate(p["sections"], 1):
                heading, text = (sec[0], sec[2]) if lang == "en" else (sec[1], sec[3])
                lines += [f"## {p['id']}.{k} {heading}", "", text, ""]
                n += lang == "en"
            (out / f"{p['id']}_{lang}.md").write_text("\n".join(lines), encoding="utf-8")
    return n


def iban(rng: random.Random) -> str:
    return "SA" + "".join(str(rng.randint(0, 9)) for _ in range(22))


def write_erp() -> dict:
    rng = random.Random(203)
    employees = [  # id, English name, Arabic name, grade, department, manager, joined
        ("E1001", "Faisal Al-Harbi", "فيصل الحربي", 12, "Executive", None, "2015-03-01"),
        ("E1002", "Nora Al-Mutairi", "نورة المطيري", 10, "Finance", "E1001", "2018-06-10"),
        ("E1003", "Khalid Al-Ghamdi", "خالد الغامدي", 9, "IT", "E1001", "2019-01-20"),
        ("E1004", "Reem Al-Shammari", "ريم الشمري", 9, "Marketing", "E1001", "2020-09-01"),
        ("E1005", "Saud Al-Otaibi", "سعود العتيبي", 9, "Operations", "E1001", "2017-04-15"),
        ("E1006", "Hessa Al-Dossary", "حصة الدوسري", 8, "HR", "E1001", "2021-02-01"),
        ("E1007", "Omar Al-Zahrani", "عمر الزهراني", 6, "IT", "E1003", "2022-08-14"),
        ("E1008", "Lama Al-Qahtani", "لمى القحطاني", 4, "Marketing", "E1004", "2024-05-05"),
        ("E1009", "Turki Al-Subaie", "تركي السبيعي", 7, "Finance", "E1002", "2016-11-01"),
        ("E1010", "Abeer Al-Juhani", "عبير الجهني", 3, "Operations", "E1005", "2025-10-01"),
        ("E1011", "Majed Al-Anazi", "ماجد العنزي", 5, "Sales", "E1001", "2020-01-12"),
        ("E1012", "Sara Al-Rashidi", "سارة الرشيدي", 2, "HR", "E1006", "2026-02-01"),
    ]
    used = {"E1001": (12, 0), "E1002": (25, 1), "E1003": (18, 0), "E1004": (10, 2), "E1005": (28, 5),
            "E1006": (14, 0), "E1007": (19, 3), "E1008": (5, 0), "E1009": (30, 1), "E1010": (2, 0),
            "E1011": (21, 4), "E1012": (0, 0)}
    emps = [{"id": e, "name_en": en, "name_ar": ar, "grade": g, "department": d, "manager": m, "joined": j,
             "annual_used_2026": used[e][0], "emergency_used_2026": used[e][1]}
            for e, en, ar, g, d, m, j in employees]
    cost_centres = {  # annual budget, spent, committed (SAR)
        "CC-IT": (400_000, 310_000, 45_000), "CC-MKT": (250_000, 120_000, 20_000),
        "CC-FIN": (90_000, 60_000, 5_000), "CC-HR": (120_000, 70_000, 38_000),
        "CC-OPS": (600_000, 420_000, 100_000), "CC-SAL": (150_000, 148_500, 0),
    }
    ccs = [{"id": k, "budget": b, "spent": s, "committed": c} for k, (b, s, c) in cost_centres.items()]
    vendors = [  # id, English, Arabic, status, payment terms (days)
        ("V-201", "Najd Office Supplies", "مؤسسة نجد للأدوات المكتبية", "active", 30),
        ("V-202", "Jazeera Tech Solutions", "شركة الجزيرة للحلول التقنية", "active", 45),
        ("V-203", "Al-Waha Supplies", "مؤسسة الواحة للتوريدات", "active", 30),
        ("V-204", "Red Sea Logistics", "شركة البحر الأحمر للخدمات اللوجستية", "blocked", 30),
        ("V-205", "Sahm Print House", "مطبعة سهم", "active", 15),
        ("V-206", "Rimal Catering", "شركة رمال للإعاشة", "active", 30),
    ]
    vend = [{"id": v, "name_en": en, "name_ar": ar, "status": s, "payment_terms_days": t, "iban": iban(rng)}
            for v, en, ar, s, t in vendors]
    pos = [  # PO, vendor, cost centre, lines (item, qty, unit price), received qty per line
        ("PO-5001", "V-202", "CC-IT", [("Laptop", 5, 4_800.0)], [5]),
        ("PO-5002", "V-201", "CC-HR", [("A4 paper box", 40, 95.0), ("Toner", 6, 420.0)], [40, 4]),
        ("PO-5003", "V-205", "CC-MKT", [("Brochure print run", 2_000, 3.5)], [2_000]),
        ("PO-5004", "V-203", "CC-OPS", [("Safety helmet", 120, 85.0)], [100]),
        ("PO-5005", "V-206", "CC-HR", [("Training day catering", 3, 2_200.0)], [3]),
        ("PO-5006", "V-202", "CC-IT", [("Network switch", 2, 7_500.0), ("Cable set", 10, 150.0)], [2, 10]),
    ]
    po = [{"id": p, "vendor": v, "cost_centre": cc, "issued": "2026-10-20",
           "lines": [{"item": it, "qty": q, "unit_price": up} for it, q, up in lines]} for p, v, cc, lines, _ in pos]
    receipts = [{"po": p, "received": "2026-11-02", "lines": [{"item": it, "qty": r}
                                                              for (it, _, _), r in zip(lines, rec)]}
                for p, _, _, lines, rec in pos]
    rooms = [
        {"id": "R-01", "name_en": "Dammam room", "name_ar": "قاعة الدمام", "capacity": 6,
         "bookings": [{"date": "2026-11-16", "start": "09:00", "end": "10:00"}]},
        {"id": "R-02", "name_en": "Riyadh room", "name_ar": "قاعة الرياض", "capacity": 12,
         "bookings": [{"date": "2026-11-16", "start": "10:00", "end": "12:00"},
                      {"date": "2026-11-17", "start": "13:00", "end": "14:00"}]},
        {"id": "R-03", "name_en": "Jeddah hall", "name_ar": "قاعة جدة", "capacity": 30, "bookings": []},
    ]
    tasks = [
        {"id": "T-301", "title": "Quarterly budget review", "owner": "E1009", "due": "2026-11-10", "state": "open"},
        {"id": "T-302", "title": "Renew antivirus licences", "owner": "E1007", "due": "2026-11-20", "state": "open"},
        {"id": "T-303", "title": "Campaign brief for Q1", "owner": "E1008", "due": "2026-11-13", "state": "open"},
    ]
    erp = {"company_en": "Rawasi Trading Co.", "company_ar": "شركة رواسي للتجارة", "today": TODAY,
           "employees": emps, "cost_centres": ccs, "vendors": vend, "purchase_orders": po,
           "goods_receipts": receipts, "rooms": rooms, "tasks": tasks,
           "correspondence": {"IN": 41, "OUT": 87}}  # the last numbers used in 2026
    (DATA / "erp.json").write_text(json.dumps(erp, ensure_ascii=False, indent=1), encoding="utf-8")
    return erp


if __name__ == "__main__":
    n = write_policies()
    erp = write_erp()
    print(f"{len(PAGES)} pages x 2 languages, {n} sections each; "
          f"{len(erp['employees'])} employees, {len(erp['vendors'])} suppliers, {len(erp['purchase_orders'])} POs")
