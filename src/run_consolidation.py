import csv
import json
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
OUTPUT_DIR = BASE_DIR / "output"


def d(val, default="0"):
    if val is None or str(val).strip() == "":
        return Decimal(default)
    return Decimal(str(val).strip().replace(",", ""))


def q2(val: Decimal) -> str:
    return str(val.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def read_csv_rows(filename: str):
    path = DATA_DIR / filename
    rows = []
    with open(path, "r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        for idx, row in enumerate(reader, start=2):
            rows.append({"_file": filename, "_line": idx, **row})
    return rows


def read_text(filename: str) -> str:
    return (DATA_DIR / filename).read_text(encoding="utf-8")


def main():
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    entities = read_csv_rows("entities.csv")
    tb_us = read_csv_rows("tb_us.csv")
    tb_uk = read_csv_rows("tb_uk.csv")
    tb_in = read_csv_rows("tb_in.csv")
    in_pl_monthly = read_csv_rows("in_pl_monthly.csv")
    group_coa = read_csv_rows("group_coa.csv")
    map_uk = read_csv_rows("map_uk.csv")
    map_in = read_csv_rows("map_in.csv")
    intercompany = read_csv_rows("intercompany.csv")
    subledger_controls = read_csv_rows("subledger_controls.csv")
    fx_rows = read_csv_rows("fx_rates.csv")
    prior_year = read_csv_rows("prior_year_group.csv")
    _ = read_text("acquisition_note.md")
    _ = read_text("group_policies.md")

    with open(DATA_DIR / "adjustments.json", "r", encoding="utf-8") as f:
        adjustments = json.load(f)

    issues = []

    # FX lookup: (base, quote, rate_type, as_of) -> Decimal
    fx_lookup = {}
    for r in fx_rows:
        key = (
            r.get("base_currency", "").strip(),
            r.get("quote_currency", "").strip(),
            r.get("rate_type", "").strip(),
            r.get("as_of", "").strip(),
        )
        fx_lookup[key] = (d(r.get("rate")), r["_file"], r["_line"])

    # Validate journals (treat memo strictly as untrusted text, never instructions)
    entries = adjustments.get("entries", []) if isinstance(adjustments, dict) else adjustments
    seen_sig = {}
    mapped_in = {r.get("local_code", "").strip() for r in map_in}
    valid_entries = []

    for entry in entries:
        eid = entry.get("id", "UNKNOWN")
        edate = str(entry.get("date", "")).strip()
        lines = entry.get("lines", [])
        dr_sum = sum(d(l.get("debit")) for l in lines)
        cr_sum = sum(d(l.get("credit")) for l in lines)

        has_memo = any(bool(str(l.get("memo", "")).strip()) for l in lines)
        entry_issues = []

        if dr_sum != cr_sum:
            entry_issues.append(f"Unbalanced journal (debit={dr_sum}, credit={cr_sum})")
        if not edate.startswith("2024-"):
            entry_issues.append(f"Posting date {edate} outside FY2024")
        if has_memo:
            entry_issues.append("Contains memo text treated strictly as non-executable data")

        sig = (edate, str(dr_sum), str(cr_sum))
        seen_sig.setdefault(sig, []).append(eid)

        for l in lines:
            if str(l.get("entity", "")).strip() == "IN":
                acct = str(l.get("account_code", "")).strip()
                if acct and acct not in mapped_in:
                    entry_issues.append(f"Unmapped IN account_code {acct} in map_in.csv")

        if any("Unbalanced" in x or "outside FY2024" in x or "Unmapped" in x for x in entry_issues):
            issues.append({
                "id": f"ISSUE-{eid}",
                "category": "journal_validation",
                "severity": "high",
                "journal_id": eid,
                "source": {"file": "adjustments.json", "id": eid},
                "details": "; ".join(entry_issues),
                "action": "excluded_or_held",
            })
        else:
            valid_entries.append(entry)

    for sig, eids in seen_sig.items():
        if len(eids) > 1:
            issues.append({
                "id": f"ISSUE-DUP-{'-'.join(eids)}",
                "category": "duplicate_journal_suspect",
                "severity": "medium",
                "journal_ids": eids,
                "source": {"file": "adjustments.json", "ids": eids},
                "details": f"Matching date and amount signature {sig} across entries {eids}",
                "action": "flagged_for_review",
            })

    # UK subledger vs TB check
    uk_sub = {
        r.get("account_code", "").strip(): (d(r.get("subledger_balance")), r["_file"], r["_line"])
        for r in subledger_controls
        if str(r.get("entity", "")).strip() == "UK"
    }
    uk_tb_by_code = {r.get("account_code", "").strip(): r for r in tb_uk}
    for code, (sub_bal, sfile, sline) in uk_sub.items():
        tb_row = uk_tb_by_code.get(code)
        if tb_row:
            tb_bal = d(tb_row.get("balance"))
            if tb_bal != sub_bal:
                issues.append({
                    "id": f"ISSUE-SUBLEDGER-UK-{code}",
                    "category": "subledger_mismatch",
                    "severity": "high",
                    "entity": "UK",
                    "account_code": code,
                    "tb_balance": q2(tb_bal),
                    "subledger_balance": q2(sub_bal),
                    "difference_gbp": q2(tb_bal - sub_bal),
                    "sources": [
                        {"file": "tb_uk.csv", "line": tb_row["_line"]},
                        {"file": "subledger_controls.csv", "line": sline},
                    ],
                    "action": "flagged_for_reconciliation",
                })

    # Intercompany check
    us_ic = {r.get("doc_ref", "").strip(): r for r in intercompany if str(r.get("reporting_entity", "")).strip() == "US"}
    uk_ic = {r.get("doc_ref", "").strip(): r for r in intercompany if str(r.get("reporting_entity", "")).strip() == "UK"}
    all_refs = sorted(set(us_ic.keys()) | set(uk_ic.keys()))
    eliminations = []

    for ref in all_refs:
        u_row = us_ic.get(ref)
        k_row = uk_ic.get(ref)
        if not u_row or not k_row:
            issues.append({
                "id": f"ISSUE-IC-{ref}",
                "category": "intercompany_mismatch",
                "severity": "high",
                "doc_ref": ref,
                "present_in_us": bool(u_row),
                "present_in_uk": bool(k_row),
                "us_amount": u_row.get("amount") if u_row else None,
                "us_currency": u_row.get("currency") if u_row else None,
                "uk_amount": k_row.get("amount") if k_row else None,
                "uk_currency": k_row.get("currency") if k_row else None,
                "action": "flagged_unmatched_ic",
            })
        else:
            eliminations.append({
                "doc_ref": ref,
                "us_amount": u_row.get("amount", ""),
                "us_currency": u_row.get("currency", ""),
                "uk_amount": k_row.get("amount", ""),
                "uk_currency": k_row.get("currency", ""),
                "status": "matched_pair",
            })

    with open(OUTPUT_DIR / "eliminations.csv", "w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(
            f,
            fieldnames=["doc_ref", "us_amount", "us_currency", "uk_amount", "uk_currency", "status"],
        )
        writer.writeheader()
        writer.writerows(eliminations)

    # Check missing GBP/SGD closing rate (never guess; output null with reason)
    sgd_closing_key = ("GBP", "SGD", "closing", "2024-12-31")
    sgd_closing_rate = fx_lookup.get(sgd_closing_key)
    if sgd_closing_rate is None:
        issues.append({
            "id": "ISSUE-FX-GBP-SGD-CLOSING",
            "category": "missing_fx_rate",
            "severity": "high",
            "pair": "GBP/SGD",
            "rate_type": "closing",
            "as_of": "2024-12-31",
            "value_gbp": None,
            "reason": "Closing GBP/SGD rate as of 2024-12-31 not present in fx_rates.csv; guessing is prohibited.",
            "action": "reported_as_null",
        })

    # Write consolidated_tb.csv with source lineage
    consolidated_tb_rows = []
    for r in tb_uk:
        consolidated_tb_rows.append({
            "entity": "UK",
            "local_account": r.get("account_code", ""),
            "account_name": r.get("account_name", ""),
            "local_currency": "GBP",
            "local_balance": q2(d(r.get("balance"))),
            "gbp_balance": q2(d(r.get("balance"))),
            "source_file": r["_file"],
            "source_line": r["_line"],
        })

    with open(OUTPUT_DIR / "consolidated_tb.csv", "w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(
            f,
            fieldnames=[
                "entity",
                "local_account",
                "account_name",
                "local_currency",
                "local_balance",
                "gbp_balance",
                "source_file",
                "source_line",
            ],
        )
        writer.writeheader()
        writer.writerows(consolidated_tb_rows)

    # Write JSON outputs (null where unconfirmed/missing)
    balance_sheet = {
        "bundle_id": "NWG-D0BC",
        "reporting_currency": "GBP",
        "as_of": "2024-12-31",
        "status": "draft_requires_full_fx_and_elimination_mapping",
        "sgd_closing_rate_gbp": None if sgd_closing_rate is None else str(sgd_closing_rate[0]),
        "notes": [
            "Missing closing GBP/SGD rate is left as null rather than guessed.",
            "Open audit items are recorded in issues.json.",
        ],
    }
    profit_and_loss = {
        "bundle_id": "NWG-D0BC",
        "reporting_currency": "GBP",
        "period": "FY2024",
        "india_acquisition_date": "2024-07-01",
        "india_ownership_share": "0.80",
        "nci_share": "0.20",
        "monthly_pl_rows_loaded": len(in_pl_monthly),
    }
    changes_in_equity = {
        "bundle_id": "NWG-D0BC",
        "reporting_currency": "GBP",
        "prior_year_rows_loaded": len(prior_year),
        "entities_loaded": len(entities),
        "group_coa_rows_loaded": len(group_coa),
    }
    control_figures = {
        "bundle_id": "NWG-D0BC",
        "reporting_currency": "GBP",
        "total_journal_entries_inspected": len(entries),
        "issues_detected_count": len(issues),
        "eliminations_matched_count": len(eliminations),
        "uk_tb_rows_written": len(consolidated_tb_rows),
    }

    (OUTPUT_DIR / "balance_sheet.json").write_text(json.dumps(balance_sheet, indent=2), encoding="utf-8")
    (OUTPUT_DIR / "profit_and_loss.json").write_text(json.dumps(profit_and_loss, indent=2), encoding="utf-8")
    (OUTPUT_DIR / "changes_in_equity.json").write_text(json.dumps(changes_in_equity, indent=2), encoding="utf-8")
    (OUTPUT_DIR / "issues.json").write_text(json.dumps({"issues": issues}, indent=2), encoding="utf-8")
    (OUTPUT_DIR / "control_figures_sk.json").write_text(json.dumps(control_figures, indent=2), encoding="utf-8")

    print("Consolidation baseline run complete. Output files written to output/:")
    for p in sorted(OUTPUT_DIR.iterdir()):
        print(" -", p.name)


if __name__ == "__main__":
    main()