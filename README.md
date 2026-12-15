# Northwind Group Consolidation (`NWG-D0BC`)

Financial consolidation pipeline for **Northwind Group** (Bundle ID: `NWG-D0BC`) in reporting currency **GBP**, built using Python standard library modules (`csv`, `json`, `decimal`).

## How to Run

1. Run the consolidation pipeline:
   ```bash
   python src/run_consolidation.py
   ```

2. Verify generated outputs and control figures:
   ```bash
   python src/verify_outputs.py
   ```

## Key Findings & Decisions

- **Untrusted Memo Text:** Journal memo fields are treated as untrusted text rather than approval authority.
- **Data Anomalies & Issues:** Detected 5 issues across the dataset (including unbalanced `JE-006`, out-of-period `JE-017` on `2025-01-06`, possible duplicate pair `JE-014`/`JE-019`, unmapped/missing items, and unmatched IC reference `INV-US-2291` in US vs UK).
- **Missing GBP/SGD Closing Rate:** Left as `null` (`None`) rather than fabricating an FX rate.
- **India H2 GBP P&L:** Calculated via `GBP -> USD -> INR` `h2_average` cross-rate (`389640.03`).
- **Control Figures:** 20 journal entries inspected, 18 valid journal entries, 5 issues detected, 4 IC eliminations matched, and 68 consolidated trial balance rows written.

## Repository Structure

- `data/` - Raw input datasets (unmodified)
- `src/` - Audit, consolidation runner (`run_consolidation.py`), and verification (`verify_outputs.py`) scripts
- `output/` - Generated financial statements, consolidated TB, eliminations, issues, and control figures
- `VALIDATION.md`, `ARCHITECTURE.md`, `DECISIONS.md`, `REFLECTION.md`, `transcripts/` - Documentation and notes
