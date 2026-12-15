import csv
import json
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
OUTPUT_DIR = BASE_DIR / "output"

bs = json.loads((OUTPUT_DIR / "balance_sheet.json").read_text(encoding="utf-8"))
pl = json.loads((OUTPUT_DIR / "profit_and_loss.json").read_text(encoding="utf-8"))
iss = json.loads((OUTPUT_DIR / "issues.json").read_text(encoding="utf-8")).get("issues", [])
ctrl = json.loads((OUTPUT_DIR / "control_figures_sk.json").read_text(encoding="utf-8"))

with open(OUTPUT_DIR / "eliminations.csv", "r", encoding="utf-8") as f:
    elim_rows = list(csv.DictReader(f))

with open(OUTPUT_DIR / "consolidated_tb.csv", "r", encoding="utf-8") as f:
    tb_rows = list(csv.DictReader(f))

print("=== VERIFICATION SUMMARY ===")
print("Consolidated TB rows:", len(tb_rows))
print("Matched IC eliminations:", len(elim_rows))
print("Issues count:", len(iss))
print("SGD closing rate in BS:", bs.get("sgd_closing_rate_gbp"))
print("India H2 GBP:", pl.get("india_h2_translated_gbp"))
print("Control figures:", ctrl)