import csv
import json
from decimal import Decimal
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"

# 1. Journals check
with open(DATA_DIR / "adjustments.json", "r", encoding="utf-8") as f:
    adj = json.load(f)

print("=== JOURNAL CHECKS ===")
for entry in adj.get("entries", []):
    eid = entry.get("id")
    edate = entry.get("date", "")
    dr = sum(Decimal(str(l.get("debit", "0"))) for l in entry.get("lines", []))
    cr = sum(Decimal(str(l.get("credit", "0"))) for l in entry.get("lines", []))
    memos = " | ".join(l.get("memo", "") for l in entry.get("lines", []) if l.get("memo"))
    if dr != cr:
        print(f" - {eid}: UNBALANCED (Dr={dr}, Cr={cr})")
    if not edate.startswith("2024-"):
        print(f" - {eid}: OUTSIDE FY2024 (date={edate})")
    if memos:
        print(f" - {eid}: MEMO TEXT FOUND -> {memos[:80]}...")

# 2. FX rates check
print("\n=== GBP/SGD RATES ===")
with open(DATA_DIR / "fx_rates.csv", "r", encoding="utf-8") as f:
    for row in csv.DictReader(f):
        if row.get("quote_currency") == "SGD":
            print(" ", row)

# 3. Intercompany doc_ref comparison
us_refs = set()
uk_refs = set()
with open(DATA_DIR / "intercompany.csv", "r", encoding="utf-8") as f:
    for row in csv.DictReader(f):
        ent = row.get("reporting_entity", "").strip()
        ref = row.get("doc_ref", "").strip()
        if ent == "US":
            us_refs.add(ref)
        elif ent == "UK":
            uk_refs.add(ref)

print("\n=== IC DOC_REFS ===")
print("In US but not UK:", sorted(us_refs - uk_refs))
print("In UK but not US:", sorted(uk_refs - us_refs))