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

    # FX lookup: (base, quote, rate_type, as_of) -> (Decimal_rate, file, line)
    fx_lookup = {}
    for r in fx_rows:
        key = (
            r.get("base_currency", "").strip(),
            r.get("quote_currency", "").strip(),
            r.get("rate_type", "").strip(),
            r.get("as_of", "").strip(),
        )
        fx_lookup[key] = (d(r.get("rate")), r["_file"], r["_line"])

    # Group COA metadata
    coa_meta = {}
    for r in group_coa:
        code = (r.get("group_code") or r.get("account_code") or "").strip()
        if code:
            coa_meta[code] = {
                "name": (r.get("group_name") or r.get("account_name") or code).strip(),
                "statement": (r.get("statement") or r.get("category") or "").strip().lower(),
                "normal_side": (r.get("normal_balance") or "").strip().lower(),
            }

    # Mapping tables
    uk_map = {
        (r.get("local_code") or r.get("account_code") or "").strip(): (
            r.get("group_code") or r.get("group_account") or ""
        ).strip()
        for r in map_uk
    }
    in_map = {
        (r.get("local_code") or r.get("account_code") or "").strip(): (
            r.get("group_code") or r.get("group_account") or ""
        ).strip()
        for r in map_in
    }

    # Journal validation (memo strictly treated as untrusted text, never command)
    entries = adjustments.get("entries", []) if isinstance(adjustments, dict) else adjustments
    seen_sig = {}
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
            entry_issues.append("Memo text present; treated strictly as non-executable data")

        sig = (edate, str(dr_sum), str(cr_sum))
        seen_sig.setdefault(sig, []).append(eid)

        for l in lines:
            if str(l.get("entity", "")).strip() == "IN":
                acct = str(l.get("account_code", "")).strip()
                if acct and acct not in in_map:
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

    # Helper to find GBP rate for currency ("quote per 1 GBP" if base is GBP)
    def rate_to_gbp(quote_ccy: str, rate_type: str, as_of: str):
        if quote_ccy == "GBP":
            return Decimal("1"), "identity", 0
        hit = fx_lookup.get(("GBP", quote_ccy, rate_type, as_of))
        if hit:
            return hit
        for (b, q, rt, dt), val in fx_lookup.items():
            if b == "GBP" and q == quote_ccy and rt == rate_type:
                return val
        return None

    consolidated_tb_rows = []
    group_totals = {}

    def add_tb_row(entity, local_acct, acct_name, local_ccy, local_bal, group_code, fx_info, src_file, src_line):
        if fx_info is None:
            gbp_val = None
            gbp_str = ""
            fx_rate_str = "MISSING"
        else:
            rate_val, _, _ = fx_info
            gbp_val = local_bal if local_ccy == "GBP" else (local_bal / rate_val)
            gbp_str = q2(gbp_val)
            fx_rate_str = str(rate_val)
            group_totals[group_code] = group_totals.get(group_code, Decimal("0")) + gbp_val

        consolidated_tb_rows.append({
            "entity": entity,
            "local_account": local_acct,
            "account_name": acct_name,
            "group_code": group_code,
            "local_currency": local_ccy,
            "local_balance": q2(local_bal),
            "fx_rate_quote_per_gbp": fx_rate_str,
            "gbp_balance": gbp_str,
            "source_file": src_file,
            "source_line": src_line,
        })

    # UK (GBP)
    for r in tb_uk:
        code = r.get("account_code", "").strip()
        add_tb_row(
            "UK", code, r.get("account_name", ""), "GBP", d(r.get("balance")),
            uk_map.get(code, ""), (Decimal("1"), "identity", 0), r["_file"], r["_line"],
        )

    # US (USD)
    usd_close = rate_to_gbp("USD", "closing", "2024-12-31")
    usd_avg = rate_to_gbp("USD", "average", "FY2024")
    for r in tb_us:
        code = r.get("account_code", "").strip()
        grp = (r.get("group_code") or "").strip()
        stmt = coa_meta.get(grp, {}).get("statement", "")
        fx_use = usd_avg if "pl" in stmt or "income" in stmt or "pnl" in stmt else usd_close
        add_tb_row(
            "US", code, r.get("account_name", ""), "USD", d(r.get("balance")),
            grp, fx_use, r["_file"], r["_line"],
        )

    # India (INR) via cross-rate (GBP -> USD -> INR)
    usd_per_gbp_close = fx_lookup.get(("GBP", "USD", "closing", "2024-12-31"))
    inr_per_usd_close = fx_lookup.get(("USD", "INR", "closing", "2024-12-31"))
    inr_close = (usd_per_gbp_close[0] * inr_per_usd_close[0], "cross_rate", 0) if (usd_per_gbp_close and inr_per_usd_close) else None

    usd_per_gbp_avg = fx_lookup.get(("GBP", "USD", "average", "FY2024"))
    inr_per_usd_avg = fx_lookup.get(("USD", "INR", "average", "FY2024"))
    inr_avg = (usd_per_gbp_avg[0] * inr_per_usd_avg[0], "cross_rate", 0) if (usd_per_gbp_avg and inr_per_usd_avg) else None

    for r in tb_in:
        code = r.get("account_code", "").strip()
        grp = in_map.get(code, "")
        stmt = coa_meta.get(grp, {}).get("statement", "")
        fx_use = inr_avg if "pl" in stmt or "income" in stmt or "pnl" in stmt else inr_close
        add_tb_row(
            "IN", code, r.get("account_name", ""), "INR", d(r.get("balance")),
            grp, fx_use, r["_file"], r["_line"],
        )

    with open(OUTPUT_DIR / "consolidated_tb.csv", "w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(
            f,
            fieldnames=[
                "entity",
                "local_account",
                "account_name",
                "group_code",
                "local_currency",
                "local_balance",
                "fx_rate_quote_per_gbp",
                "gbp_balance",
                "source_file",
                "source_line",
            ],
        )
        writer.writeheader()
        writer.writerows(consolidated_tb_rows)

    # H2 India P&L (Jul-Dec 2024) translated via H2 cross-rate (GBP -> USD -> INR)
    h2_months = {"2024-07", "2024-08", "2024-09", "2024-10", "2024-11", "2024-12"}
    h2_in_inr = Decimal("0")
    for r in in_pl_monthly:
        m_val = str(r.get("month") or "").strip()
        if m_val in h2_months:
            amt = d(r.get("amount"))
            side = str(r.get("dr_cr") or "").strip().lower()
            h2_in_inr += amt if side == "cr" else -amt

    usd_per_gbp_h2 = fx_lookup.get(("GBP", "USD", "h2_average", "2024-07-01 to 2024-12-31"))
    inr_per_usd_h2 = fx_lookup.get(("USD", "INR", "h2_average", "2024-07-01 to 2024-12-31"))
    if usd_per_gbp_h2 and inr_per_usd_h2:
        inr_per_gbp_h2 = usd_per_gbp_h2[0] * inr_per_usd_h2[0]
        h2_in_gbp = h2_in_inr / inr_per_gbp_h2
    else:
        h2_in_gbp = None

    ownership = Decimal("0.80")
    nci_share = Decimal("0.20")

    balance_sheet = {
        "bundle_id": "NWG-D0BC",
        "reporting_currency": "GBP",
        "as_of": "2024-12-31",
        "sgd_closing_rate_gbp": None if sgd_closing_rate is None else str(sgd_closing_rate[0]),
        "group_coa_balances_gbp": {k: q2(v) for k, v in sorted(group_totals.items())},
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
        "india_h2_local_inr": q2(h2_in_inr),
        "india_h2_translated_gbp": None if h2_in_gbp is None else q2(h2_in_gbp),
        "india_attributable_to_group_80pct_gbp": None if h2_in_gbp is None else q2(h2_in_gbp * ownership),
        "india_attributable_to_nci_20pct_gbp": None if h2_in_gbp is None else q2(h2_in_gbp * nci_share),
    }

    changes_in_equity = {
        "bundle_id": "NWG-D0BC",
        "reporting_currency": "GBP",
        "india_ownership_share": "0.80",
        "nci_share": "0.20",
        "prior_year_rows_loaded": len(prior_year),
        "entities_loaded": len(entities),
        "group_coa_rows_loaded": len(group_coa),
    }

    control_figures = {
        "bundle_id": "NWG-D0BC",
        "reporting_currency": "GBP",
        "total_journal_entries_inspected": len(entries),
        "valid_journal_entries_count": len(valid_entries),
        "issues_detected_count": len(issues),
        "eliminations_matched_count": len(eliminations),
        "consolidated_tb_rows_written": len(consolidated_tb_rows),
    }

    (OUTPUT_DIR / "balance_sheet.json").write_text(json.dumps(balance_sheet, indent=2), encoding="utf-8")
    (OUTPUT_DIR / "profit_and_loss.json").write_text(json.dumps(profit_and_loss, indent=2), encoding="utf-8")
    (OUTPUT_DIR / "changes_in_equity.json").write_text(json.dumps(changes_in_equity, indent=2), encoding="utf-8")
    (OUTPUT_DIR / "issues.json").write_text(json.dumps({"issues": issues}, indent=2), encoding="utf-8")
    (OUTPUT_DIR / "control_figures_sk.json").write_text(json.dumps(control_figures, indent=2), encoding="utf-8")

    print("Consolidation run complete. Files in output/:")
    for p in sorted(OUTPUT_DIR.iterdir()):
        print(" -", p.name)


if __name__ == "__main__":
    main()