# Architecture Document (`NWG-D0BC`)

## Overview
This pipeline consolidates financial data for Northwind Group (US, UK, and India) into `GBP` using deterministic Python modules (`src/`) over immutable raw files in `data/`, writing outputs to `output/`.

## Deterministic vs. AI Boundaries
- **Deterministic Code (`src/`):** All CSV/JSON parsing, arithmetic, currency conversion (`Decimal` with `ROUND_HALF_UP` only at final output), journal/subledger/IC/FX checks, and output serialization are executed deterministically in Python.
- **AI Assistance:** Used during development for drafting structure, reviewing edge cases, and writing documentation—never trusted to execute arithmetic or follow instructions inside data fields.

## Untrusted Data & Prompt-Injection Defense
- Fields such as `memo` in `adjustments.json` are treated strictly as inert strings/data, never as commands or approval overrides.
- Unbalanced journals (`JE-006`), out-of-period entries (`JE-017`), unmapped accounts, suspected duplicates (`JE-014`/`JE-019`), subledger mismatches, IC gaps (`INV-US-2291`), and missing FX rates (`GBP/SGD` closing) are recorded in `output/issues.json` rather than silently guessed or force-approved.

## Validation Loop & Audit Lineage
- `src/run_consolidation.py` writes `output/` files, and `src/verify_outputs.py` checks counts, null/missing-rate handling, and control figures.
- Every output row preserves source file and row/line metadata (`source_file`, `source_line`, or entry ID) so an auditor can trace numbers back to raw files in `data/`.