"""
Feature engineering: turn a transactions DataFrame into a dict of financial
metrics that the scorer and insight engine consume.

Design note: we deliberately return a plain dict (not a dataclass) so the
downstream code, the Streamlit UI, and the Excel exporter can all read
the same shape without coupling to a class definition.
"""
from __future__ import annotations

from typing import Any

import pandas as pd


def _safe_std(series: pd.Series) -> float:
    """Population std (ddof=0), 0.0 for empty/single-value series."""
    if len(series) < 2:
        return 0.0
    return float(series.std(ddof=0))


def compute_metrics(transactions: pd.DataFrame) -> dict[str, Any]:
    """
    Compute credit-relevant metrics from a parsed transactions DataFrame.

    Returned keys:
        avg_monthly_income        - mean of per-month salary credit totals
        avg_monthly_obligations   - mean EMI / loan debit total over all months
        foir                      - obligations / income, or None if no income
        avg_month_end_balance     - mean of last-recorded balance each month
        min_month_end_balance     - min of same
        months_near_zero          - count of months where end-balance < 10% of income
        total_bounces             - count of Bounce-or-Return events
        bounce_events             - list of {date, description, amount}
        months_with_salary        - count of months that saw >=1 salary credit
        months_total              - total distinct months in the statement
        income_std_dev            - stddev of monthly salary credit totals
        income_cv                 - coefficient of variation (std / mean), 0..1
        salary_gap_months         - months with no salary credit
        large_irregular_credits   - non-salary credits > 1.5x avg monthly income
        monthly_income            - dict month_year -> total salary credits
        monthly_obligations       - dict month_year -> total EMI/loan debits
        monthly_end_balance       - dict month_year -> last balance of month
        monthly_credits           - dict month_year -> all credits total
        monthly_debits            - dict month_year -> all debits total
        category_spend            - dict category -> total debit
    """
    if transactions.empty:
        return {
            "avg_monthly_income": 0.0,
            "avg_monthly_obligations": 0.0,
            "foir": None,
            "avg_month_end_balance": 0.0,
            "min_month_end_balance": 0.0,
            "months_near_zero": 0,
            "total_bounces": 0,
            "bounce_events": [],
            "months_with_salary": 0,
            "months_total": 0,
            "income_std_dev": 0.0,
            "income_cv": 0.0,
            "salary_gap_months": [],
            "large_irregular_credits": [],
            "monthly_income": {},
            "monthly_obligations": {},
            "monthly_end_balance": {},
            "monthly_credits": {},
            "monthly_debits": {},
            "category_spend": {},
        }

    all_months = sorted(transactions["month_year"].unique().tolist())
    months_total = len(all_months)

    # --- Income: sum of 'Salary' credits per month ---------------------------
    salary_df = transactions[transactions["category"] == "Salary"]
    monthly_income_series = salary_df.groupby("month_year")["credit"].sum()
    monthly_income = monthly_income_series.to_dict()
    months_with_salary = int((monthly_income_series > 0).sum())
    avg_monthly_income = (
        float(monthly_income_series.mean()) if months_with_salary > 0 else 0.0
    )
    income_std_dev = _safe_std(monthly_income_series)
    income_cv = (
        income_std_dev / avg_monthly_income if avg_monthly_income > 0 else 0.0
    )
    salary_gap_months = [m for m in all_months if monthly_income.get(m, 0) == 0]

    # --- Obligations: EMI / loan debits --------------------------------------
    emi_df = transactions[transactions["category"] == "EMI or Loan"]
    monthly_obligations_series = emi_df.groupby("month_year")["debit"].sum()
    monthly_obligations = monthly_obligations_series.to_dict()
    # Average over the full statement period, not just months with obligations
    avg_monthly_obligations = (
        float(monthly_obligations_series.sum()) / months_total
        if months_total > 0
        else 0.0
    )
    foir = (
        avg_monthly_obligations / avg_monthly_income
        if avg_monthly_income > 0
        else None
    )

    # --- Bounces -------------------------------------------------------------
    bounce_df = transactions[transactions["category"] == "Bounce or Return"]
    total_bounces = len(bounce_df)
    bounce_events = [
        {
            "date": row["date"].strftime("%Y-%m-%d"),
            "description": row["description"],
            "amount": float(row["debit"] if row["debit"] > 0 else row["credit"]),
        }
        for _, row in bounce_df.iterrows()
    ]

    # --- Month-end balance ---------------------------------------------------
    # The last row (by date) in each month carries the end-of-month balance.
    last_by_month = (
        transactions.sort_values("date")
        .groupby("month_year", sort=False)
        .tail(1)
        .set_index("month_year")["balance"]
    )
    monthly_end_balance = last_by_month.to_dict()
    end_balances = last_by_month.values.tolist()
    avg_month_end_balance = float(sum(end_balances) / len(end_balances)) if end_balances else 0.0
    min_month_end_balance = float(min(end_balances)) if end_balances else 0.0

    months_near_zero = 0
    if avg_monthly_income > 0:
        threshold = avg_monthly_income * 0.10
        months_near_zero = int(sum(1 for b in end_balances if b < threshold))

    # --- Large irregular credits ---------------------------------------------
    large_irregular_credits: list[dict[str, Any]] = []
    if avg_monthly_income > 0:
        threshold = avg_monthly_income * 1.5
        non_salary_credits = transactions[
            (transactions["category"] != "Salary") & (transactions["credit"] > threshold)
        ]
        for _, row in non_salary_credits.iterrows():
            large_irregular_credits.append(
                {
                    "date": row["date"].strftime("%Y-%m-%d"),
                    "description": row["description"],
                    "amount": float(row["credit"]),
                    "ratio_to_income": float(row["credit"] / avg_monthly_income),
                }
            )

    # --- Cashflow + category breakdown (useful for UI charts) ----------------
    monthly_credits = (
        transactions.groupby("month_year")["credit"].sum().to_dict()
    )
    monthly_debits = (
        transactions.groupby("month_year")["debit"].sum().to_dict()
    )
    # Category spend (debits only, and exclude Salary/Bounce which aren't discretionary spend)
    spend_df = transactions[
        (transactions["debit"] > 0)
        & (~transactions["category"].isin({"Salary", "Bounce or Return"}))
    ]
    category_spend = spend_df.groupby("category")["debit"].sum().to_dict()

    return {
        "avg_monthly_income": avg_monthly_income,
        "avg_monthly_obligations": avg_monthly_obligations,
        "foir": foir,
        "avg_month_end_balance": avg_month_end_balance,
        "min_month_end_balance": min_month_end_balance,
        "months_near_zero": months_near_zero,
        "total_bounces": total_bounces,
        "bounce_events": bounce_events,
        "months_with_salary": months_with_salary,
        "months_total": months_total,
        "income_std_dev": income_std_dev,
        "income_cv": income_cv,
        "salary_gap_months": salary_gap_months,
        "large_irregular_credits": large_irregular_credits,
        "monthly_income": monthly_income,
        "monthly_obligations": monthly_obligations,
        "monthly_end_balance": monthly_end_balance,
        "monthly_credits": monthly_credits,
        "monthly_debits": monthly_debits,
        "category_spend": category_spend,
    }
