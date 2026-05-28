"""
Excel report exporter.

Produces a multi-sheet .xlsx file that mirrors the in-app analysis:

    - Summary           : verdict, score, confidence, key metrics
    - Transactions      : full parsed transaction ledger
    - Monthly Cashflow  : per-month credits, debits, end-balance
    - Category Spend    : total debit by category
    - Score Breakdown   : per-signal contribution to the score
    - Insights          : each risk flag with severity

Uses openpyxl via pandas' ExcelWriter — no heavy styling library required.
"""
from __future__ import annotations

import io
from typing import Any

import pandas as pd


def build_excel_report(
    transactions: pd.DataFrame,
    metrics: dict[str, Any],
    score_result: dict[str, Any],
    insights: list[dict[str, str]],
    statement_period: str,
) -> bytes:
    """Return an .xlsx file as bytes, ready to be offered for download."""
    buffer = io.BytesIO()
    with pd.ExcelWriter(buffer, engine="openpyxl") as writer:
        # --- Summary sheet --------------------------------------------------
        summary_rows = [
            (
                "DISCLAIMER",
                "Cash-flow health score from one bank statement. NOT a credit "
                "score. Does not include bureau data, other accounts, or total "
                "indebtedness. For analyst guidance only.",
            ),
            ("Statement period", statement_period),
            ("Cash-flow health score (0-100)", score_result["final_score"]),
            ("Verdict", score_result["verdict"]),
            (
                "Confidence",
                f"{score_result['confidence']}% ({score_result['confidence_label']})",
            ),
            ("Months in statement", metrics["months_total"]),
            ("Months with salary", metrics["months_with_salary"]),
            ("Avg monthly income (INR)", round(metrics["avg_monthly_income"], 2)),
            (
                "Avg monthly obligations (INR)",
                round(metrics["avg_monthly_obligations"], 2),
            ),
            (
                "FOIR (%)",
                (
                    round(metrics["foir"] * 100, 2)
                    if metrics["foir"] is not None
                    else "N/A"
                ),
            ),
            (
                "Avg month-end balance (INR)",
                round(metrics["avg_month_end_balance"], 2),
            ),
            (
                "Min month-end balance (INR)",
                round(metrics["min_month_end_balance"], 2),
            ),
            ("Months with near-zero balance", metrics["months_near_zero"]),
            ("Total bounce/return events", metrics["total_bounces"]),
            (
                "Income coefficient of variation (%)",
                round(metrics["income_cv"] * 100, 2),
            ),
        ]
        pd.DataFrame(summary_rows, columns=["Metric", "Value"]).to_excel(
            writer, sheet_name="Summary", index=False
        )

        # --- Transactions sheet --------------------------------------------
        if not transactions.empty:
            tx_out = transactions.copy()
            tx_out["date"] = tx_out["date"].dt.strftime("%Y-%m-%d")
            tx_out = tx_out[
                [
                    "date",
                    "description",
                    "ref",
                    "debit",
                    "credit",
                    "balance",
                    "category",
                    "month_year",
                ]
            ]
            tx_out.to_excel(writer, sheet_name="Transactions", index=False)
        else:
            pd.DataFrame({"info": ["No transactions parsed"]}).to_excel(
                writer, sheet_name="Transactions", index=False
            )

        # --- Monthly cashflow sheet ----------------------------------------
        months = sorted(
            set(metrics["monthly_credits"]) | set(metrics["monthly_debits"])
        )
        monthly_rows = [
            {
                "month": m,
                "total_credits": round(metrics["monthly_credits"].get(m, 0), 2),
                "total_debits": round(metrics["monthly_debits"].get(m, 0), 2),
                "end_balance": round(metrics["monthly_end_balance"].get(m, 0), 2),
                "salary_income": round(metrics["monthly_income"].get(m, 0), 2),
                "emi_obligations": round(
                    metrics["monthly_obligations"].get(m, 0), 2
                ),
            }
            for m in months
        ]
        pd.DataFrame(monthly_rows).to_excel(
            writer, sheet_name="Monthly Cashflow", index=False
        )

        # --- Category spend sheet ------------------------------------------
        cat_rows = sorted(
            metrics["category_spend"].items(), key=lambda kv: kv[1], reverse=True
        )
        total_spend = sum(v for _, v in cat_rows) or 1
        pd.DataFrame(
            [
                {
                    "category": c,
                    "amount": round(a, 2),
                    "percentage": round(100 * a / total_spend, 1),
                }
                for c, a in cat_rows
            ]
        ).to_excel(writer, sheet_name="Category Spend", index=False)

        # --- Score breakdown sheet -----------------------------------------
        pd.DataFrame(score_result["signal_breakdown"]).to_excel(
            writer, sheet_name="Score Breakdown", index=False
        )

        # --- Insights sheet ------------------------------------------------
        pd.DataFrame(insights).to_excel(
            writer, sheet_name="Insights", index=False
        )

    return buffer.getvalue()


def _sanitise_sheet_name(name: str, used: set) -> str:
    """Excel sheet names: <=31 chars, no []:*?/\\, must be unique."""
    bad = set('[]:*?/\\')
    cleaned = "".join("_" if c in bad else c for c in name)
    cleaned = cleaned.strip()[:28] or "Sheet"
    # Dedupe
    base = cleaned
    i = 2
    while cleaned in used:
        suffix = f"_{i}"
        cleaned = base[: 28 - len(suffix)] + suffix
        i += 1
    used.add(cleaned)
    return cleaned


def build_batch_excel_report(entries: list[dict[str, Any]]) -> bytes:
    """
    Produce a multi-borrower Excel:
      - 'Batch Summary'      : ranked overview of all borrowers
      - 'Batch Insights'     : every risk flag across every borrower
      - one sheet per borrower : compact single-borrower summary
                                 (kept short so Excel stays tidy for 10 borrowers)

    Each entry dict must contain: borrower_name, filename, transactions,
    metrics, score_result, insights, statement_period.
    """
    buffer = io.BytesIO()

    # --- Build the top-level summary DataFrame
    summary_rows = []
    all_insights_rows = []

    for e in entries:
        sc = e["score_result"]
        m = e["metrics"]
        foir = m.get("foir")
        summary_rows.append({
            "Borrower": e["borrower_name"],
            "Filename": e["filename"],
            "Statement period": e["statement_period"],
            "Cash-flow health score (0-100)": sc["final_score"],
            "Verdict": sc["verdict"],
            "Confidence (%)": sc["confidence"],
            "Avg monthly income (INR)": round(m.get("avg_monthly_income", 0)),
            "FOIR (%)": round(foir * 100, 1) if foir is not None else None,
            "Total bounces": m.get("total_bounces", 0),
            "Risk flags": len(e["insights"]),
            "Months covered": m.get("months_total", ""),
            "Transactions": len(e["transactions"]),
        })
        for ins in e["insights"]:
            all_insights_rows.append({
                "Borrower": e["borrower_name"],
                "Severity": ins["severity"],
                "Insight": ins["text"],
            })

    summary_df = (
        pd.DataFrame(summary_rows)
        .sort_values("Cash-flow health score (0-100)", ascending=False)
        .reset_index(drop=True)
    )
    all_insights_df = pd.DataFrame(all_insights_rows) if all_insights_rows else \
        pd.DataFrame(columns=["Borrower", "Severity", "Insight"])

    with pd.ExcelWriter(buffer, engine="openpyxl") as writer:
        # --- Batch summary sheet (leads with the disclaimer)
        disclaimer_df = pd.DataFrame([
            {"BankLens Batch Report":
             "DISCLAIMER: Cash-flow health scores from bank statements only. "
             "NOT credit scores. Do not include bureau data, other accounts, "
             "or total indebtedness. For analyst guidance only."}
        ])
        disclaimer_df.to_excel(writer, sheet_name="Batch Summary",
                                index=False, startrow=0)
        summary_df.to_excel(writer, sheet_name="Batch Summary",
                             index=False, startrow=3)

        # --- Combined insights sheet
        all_insights_df.to_excel(writer, sheet_name="Batch Insights", index=False)

        # --- Per-borrower compact summary sheets
        used_names = {"Batch Summary", "Batch Insights"}
        for e in entries:
            sc = e["score_result"]
            m = e["metrics"]
            foir = m.get("foir")
            rows = [
                ("Borrower", e["borrower_name"]),
                ("Filename", e["filename"]),
                ("Statement period", e["statement_period"]),
                ("Cash-flow health score (0-100)", sc["final_score"]),
                ("Verdict", sc["verdict"]),
                ("Confidence", f"{sc['confidence']}% ({sc['confidence_label']})"),
                ("Avg monthly income (INR)", round(m.get("avg_monthly_income", 0))),
                ("FOIR (%)", round(foir * 100, 1) if foir is not None else "N/A"),
                ("Total EMI/obligations (INR)", round(m.get("avg_monthly_obligations", 0))),
                ("Avg month-end balance (INR)", round(m.get("avg_month_end_balance", 0))),
                ("Total bounces", m.get("total_bounces", 0)),
                ("Salary gap months", len(m.get("salary_gap_months", []))),
                ("Near-zero balance months", m.get("months_near_zero", 0)),
                ("Transactions parsed", len(e["transactions"])),
            ]
            sheet = _sanitise_sheet_name(e["borrower_name"], used_names)
            pd.DataFrame(rows, columns=["Metric", "Value"]).to_excel(
                writer, sheet_name=sheet, index=False, startrow=0
            )
            # Also append the signal breakdown starting a few rows below
            sb_df = pd.DataFrame(sc["signal_breakdown"])[
                ["signal", "weight", "score_0_100", "weighted_contribution", "explanation"]
            ]
            sb_df.to_excel(
                writer, sheet_name=sheet, index=False,
                startrow=len(rows) + 3,
            )

    return buffer.getvalue()
