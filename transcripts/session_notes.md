# Session Notes — Northwind Group Consolidation (`NWG-D0BC`)

## Goal
Build and verify a deterministic Python consolidation pipeline for Northwind Group (`NWG-D0BC`) into `GBP` while keeping raw input files in `data/` untouched and logging all data anomalies honestly.

## Step-by-Step Summary of Work
1. **Project & Data Setup (`data/`, `README.md`, `src/check_data.py`):**
   - Verified all 15 raw input files inside `data/` without modifying them.
   - Created `README.md` with Bundle ID `NWG-D0BC` and run instructions.
2. **Git Initialization:**
   - Initialized Git in the project folder, configured Git author details (`Sunit Kumar`), and made incremental commits across milestones.
3. **Anomaly & Data Audit (`src/audit_data.py`):**
   - Replaced `pandas` with Python standard library (`csv`, `json`, `decimal`) due to local environment package availability.
   - Identified `JE-006` (unbalanced debit/credit and prompt-injection-style text in `memo`, treated strictly as non-executable data), `JE-017` (date outside FY2024), suspected duplicate pair `JE-014` and `JE-019`, intercompany mismatch `INV-US-2291` (in US but not UK), and missing `GBP/SGD` closing rate (`2024-12-31`).
4. **Consolidation Runner (`src/run_consolidation.py`):**
   - Generated outputs in `output/`: `consolidated_tb.csv`, `balance_sheet.json`, `profit_and_loss.json`, `changes_in_equity.json`, `eliminations.csv`, `issues.json`, and `control_figures_sk.json`.
   - Kept missing `GBP/SGD` closing rate as `null` rather than guessing, and preserved source file/line lineage.
5. **Verification & Documentation (`src/verify_outputs.py`, `VALIDATION.md`, `ARCHITECTURE.md`, `DECISIONS.md`, `REFLECTION.md`):**
   - Added independent output checks and documented validation steps, caught issues, architecture boundaries, engineering decisions, and reflection.