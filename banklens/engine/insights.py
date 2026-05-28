"""
Rule-based insight engine. Produces human-readable risk flags with severity,
each referencing the specific metric values that triggered it.

Insights use four severity levels:
    red   - disqualifying or high-risk finding
    amber - caution flag worth noting
    blue  - informational observation (neither good nor bad)
    green - positive affirmation (shown only when no red/amber flags fire)
"""
from __future__ import annotations

from typing import Any


_MONTH_NAMES = [
    "Jan", "Feb", "Mar", "Apr", "May", "Jun",
    "Jul", "Aug", "Sep", "Oct", "Nov", "Dec",
]


def _inr(amount: float) -> str:
    """Format as Indian Rupees with Indian-style lakh/crore grouping."""
    sign = "-" if amount < 0 else ""
    amount = abs(amount)
    whole = int(round(amount))
    s = str(whole)
    if len(s) <= 3:
        grouped = s
    else:
        # Indian grouping: last 3 digits, then groups of 2
        last3 = s[-3:]
        rest = s[:-3]
        groups = []
        while len(rest) > 2:
            groups.insert(0, rest[-2:])
            rest = rest[:-2]
        if rest:
            groups.insert(0, rest)
        grouped = ",".join(groups) + "," + last3
    return f"{sign}₹{grouped}"


def _fmt_month(month_year: str) -> str:
    """'2025-03' -> 'Mar 2025'"""
    try:
        y, m = month_year.split("-")
        return f"{_MONTH_NAMES[int(m) - 1]} {y}"
    except (ValueError, IndexError):
        return month_year


def generate_insights(metrics: dict[str, Any]) -> list[dict[str, str]]:
    """
    Return a list of insight dicts: [{'severity': str, 'text': str}, ...].

    Insights are ordered by severity (red first, then amber, blue, green).
    """
    insights: list[dict[str, str]] = []

    foir = metrics["foir"]
    avg_income = metrics["avg_monthly_income"]
    avg_obligations = metrics["avg_monthly_obligations"]
    income_cv = metrics["income_cv"]
    income_std_dev = metrics["income_std_dev"]
    salary_gap_months = metrics["salary_gap_months"]
    total_bounces = metrics["total_bounces"]
    bounce_events = metrics["bounce_events"]
    months_near_zero = metrics["months_near_zero"]
    large_irregular_credits = metrics["large_irregular_credits"]

    # --- FOIR ---------------------------------------------------------------
    if foir is not None:
        if foir > 0.50:
            insights.append(
                {
                    "severity": "red",
                    "text": (
                        f"Fixed obligations (EMI + loan payments) consume "
                        f"{foir * 100:.1f}% of monthly income — {_inr(avg_obligations)} "
                        f"out of {_inr(avg_income)}. FOIR is above the 50% caution "
                        "threshold and indicates a heavy repayment burden."
                    ),
                }
            )
        elif foir > 0.40:
            insights.append(
                {
                    "severity": "amber",
                    "text": (
                        f"FOIR is elevated at {foir * 100:.1f}% of income "
                        f"({_inr(avg_obligations)} of {_inr(avg_income)}) — within "
                        "tolerance but worth reviewing alongside overall risk."
                    ),
                }
            )

    # --- Income irregularity ------------------------------------------------
    if avg_income > 0 and income_cv > 0.15:
        insights.append(
            {
                "severity": "amber",
                "text": (
                    f"Income is variable — standard deviation of {_inr(income_std_dev)} "
                    f"({income_cv * 100:.1f}% of average income {_inr(avg_income)}). "
                    "This suggests irregular or changing pay."
                ),
            }
        )

    # --- Salary gap months --------------------------------------------------
    if salary_gap_months:
        names = ", ".join(_fmt_month(m) for m in salary_gap_months)
        insights.append(
            {
                "severity": "red",
                "text": (
                    f"No salary credit detected in {len(salary_gap_months)} month(s): "
                    f"{names}. This may indicate an unemployment gap, a change of "
                    "salary account, or income received via another channel."
                ),
            }
        )

    # --- Bounces ------------------------------------------------------------
    if total_bounces > 0:
        events_summary = "; ".join(
            f"{e['date']} — {e['description'][:60]}" for e in bounce_events[:3]
        )
        more = "" if len(bounce_events) <= 3 else f" (+{len(bounce_events) - 3} more)"
        severity = "red" if total_bounces >= 2 else "amber"
        insights.append(
            {
                "severity": severity,
                "text": (
                    f"{total_bounces} bounce / return event(s) detected, indicating "
                    f"insufficient funds at time of payment. Events: {events_summary}{more}."
                ),
            }
        )

    # --- Balance distress ---------------------------------------------------
    if months_near_zero >= 3:
        insights.append(
            {
                "severity": "red",
                "text": (
                    f"Month-end balance fell below 10% of monthly income in "
                    f"{months_near_zero} months — chronic cash-flow stress with "
                    "minimal financial buffer."
                ),
            }
        )
    elif months_near_zero >= 1:
        insights.append(
            {
                "severity": "amber",
                "text": (
                    f"Month-end balance was below 10% of monthly income in "
                    f"{months_near_zero} month(s) — limited financial cushion."
                ),
            }
        )

    # --- Large irregular credits -------------------------------------------
    for lc in large_irregular_credits[:3]:
        insights.append(
            {
                "severity": "amber",
                "text": (
                    f"Large irregular credit on {lc['date']}: {_inr(lc['amount'])} "
                    f"({lc['ratio_to_income']:.1f}x monthly income) — "
                    f"\"{lc['description'][:60]}\". Worth enquiring about the source."
                ),
            }
        )

    # --- Positive affirmation if nothing else fires -------------------------
    if not insights:
        insights.append(
            {
                "severity": "green",
                "text": (
                    "No risk flags detected. The borrower's profile appears clean "
                    "for the assessed period — stable income, manageable obligations, "
                    "no bounced payments, and adequate month-end balances."
                ),
            }
        )

    # --- Order by severity --------------------------------------------------
    severity_rank = {"red": 0, "amber": 1, "blue": 2, "green": 3}
    insights.sort(key=lambda i: severity_rank.get(i["severity"], 99))
    return insights
