# Key Engineering Decisions (`NWG-D0BC`)

1. **Python Standard Library (`csv`, `json`, `decimal`) over `pandas`:** Avoided external dependency failures in the local environment and used `Decimal` to prevent floating-point drift. (AI suggested `pandas` initially; overrode due to environment availability and exact decimal control.)
2. **Treat `memo` strictly as non-executable text:** Rejected/flagged `JE-006` due to debit/credit imbalance despite prompt-injection style text in `memo`.
3. **Never guess missing FX rates:** Left missing `2024-12-31` `GBP/SGD` closing rate as `null` in `balance_sheet.json` and logged an issue in `issues.json`.
4. **Log anomalies instead of mutating `data/`:** Kept all 15 input files untouched and captured journal, UK subledger, duplicate, and `INV-US-2291` discrepancies in `issues.json` and `eliminations.csv`.
5. **Separate verification script (`src/verify_outputs.py`):** Added a standalone check script plus `VALIDATION.md` to verify outputs independently from generation.
6. **Incremental Git commits:** Committed milestones step by step instead of squashing history into a single commit.