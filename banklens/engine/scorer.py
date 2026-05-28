"""
Credit score computation.

The scorer produces TWO numbers:

  1. final_score: a 300-900 score in the CIBIL / bureau-style range
     (for easy interpretation by credit analysts).
  2. confidence: 0-100, how much the engine trusts its own assessment
     given the quality and quantity of data it saw.

Internally, five sub-signals are each scored on 0-100 and combined with
explicit weights. The sub-signals and weights are kept as named constants
so the breakdown is auditable.
"""
from __future__ import annotations

from typing import Any

# --- Sub-signal weights (must sum to 1.0) -----------------------------------
INCOME_REGULARITY_WEIGHT = 0.25
FOIR_WEIGHT = 0.30
BALANCE_HEALTH_WEIGHT = 0.20
BOUNCE_WEIGHT = 0.20
INCOME_STABILITY_WEIGHT = 0.05

# --- FOIR thresholds --------------------------------------------------------
FOIR_EXCELLENT = 0.30  # <= 30% of income: excellent
FOIR_GOOD = 0.40       # <= 40%: acceptable
FOIR_WARN = 0.50       # <= 50%: elevated
FOIR_DECLINE = 0.65    # > 65%: critical

# --- Verdict thresholds (on the 0-100 scale) -------------------------------
# These verdicts indicate cash-flow health for analyst review — NOT a
# credit decision. A human underwriter must always make the final call.
HEALTHY_THRESHOLD = 70  # >= 70: cash flow looks healthy
REVIEW_THRESHOLD = 45   # >= 45: warrants closer review


def _clip(x: float, lo: float = 0.0, hi: float = 100.0) -> float:
    return max(lo, min(hi, x))


def _score_income_regularity(m: dict[str, Any]) -> tuple[float, str]:
    """Penalise months where no salary was detected."""
    months_total = m["months_total"]
    months_with_salary = m["months_with_salary"]
    if months_total == 0:
        return 0.0, "No statement data — regularity cannot be assessed."
    if months_with_salary == 0:
        return 0.0, "No salary credits detected in the statement period."
    ratio = months_with_salary / months_total
    # Perfect = salary every month. Each missing month costs meaningfully.
    score = _clip(ratio * 100)
    if ratio == 1.0:
        expl = f"Salary credit detected in all {months_total} months."
    else:
        missing = months_total - months_with_salary
        expl = (
            f"Salary detected in {months_with_salary} of {months_total} months "
            f"({missing} month(s) with no salary credit)."
        )
    return score, expl


def _score_foir(m: dict[str, Any]) -> tuple[float, str]:
    """Fixed Obligation to Income Ratio — lower is better."""
    foir = m["foir"]
    if foir is None:
        return 50.0, "FOIR could not be computed — no income detected."

    if foir <= FOIR_EXCELLENT:
        score = 100.0
    elif foir <= FOIR_GOOD:
        # Linear decay from 100 to 60 across (EXCELLENT..GOOD)
        score = 100.0 - ((foir - FOIR_EXCELLENT) / (FOIR_GOOD - FOIR_EXCELLENT)) * 40
    elif foir <= FOIR_WARN:
        # Linear decay from 60 to 20 across (GOOD..WARN)
        score = 60.0 - ((foir - FOIR_GOOD) / (FOIR_WARN - FOIR_GOOD)) * 40
    elif foir <= FOIR_DECLINE:
        # Linear decay from 20 to 0 across (WARN..DECLINE)
        score = 20.0 - ((foir - FOIR_WARN) / (FOIR_DECLINE - FOIR_WARN)) * 20
    else:
        score = 0.0

    pct = foir * 100
    if foir <= FOIR_EXCELLENT:
        qual = "Excellent — well below threshold."
    elif foir <= FOIR_GOOD:
        qual = "Acceptable — within normal range."
    elif foir <= FOIR_WARN:
        qual = "Elevated — approaching risk threshold."
    elif foir <= FOIR_DECLINE:
        qual = "High — significant debt burden."
    else:
        qual = "Critical — obligations exceed safe lending limits."
    return _clip(score), f"FOIR is {pct:.1f}% of income. {qual}"


def _score_balance_health(m: dict[str, Any]) -> tuple[float, str]:
    """Higher average month-end balance relative to income is better."""
    avg_income = m["avg_monthly_income"]
    avg_balance = m["avg_month_end_balance"]
    near_zero = m["months_near_zero"]

    if near_zero >= 3:
        return 0.0, (
            f"{near_zero} months had near-zero end balances — indicates "
            "chronic cash flow distress."
        )

    if avg_income <= 0:
        return 50.0, "Balance health could not be fully assessed without income."

    ratio = avg_balance / avg_income
    if ratio >= 0.5:
        score = 100.0
    elif ratio >= 0.2:
        score = 60.0 + (ratio - 0.2) / 0.3 * 40
    else:
        score = max(0.0, ratio / 0.2 * 60)

    if near_zero == 1:
        score -= 15
    elif near_zero == 2:
        score -= 30

    score = _clip(score)
    pct = ratio * 100
    expl = (
        f"Avg month-end balance is {pct:.0f}% of monthly income."
        + (
            f" {near_zero} month(s) near zero."
            if near_zero > 0
            else " No near-zero months."
        )
    )
    return score, expl


def _score_bounces(m: dict[str, Any]) -> tuple[float, str]:
    """Any bounce is bad; 3+ is disqualifying."""
    n = m["total_bounces"]
    if n == 0:
        return 100.0, "No bounce or return events — clean payment history."
    if n == 1:
        return 60.0, "1 bounce / return event detected."
    if n == 2:
        return 20.0, "2 bounce / return events detected — caution."
    return 0.0, f"{n} bounce / return events detected — severe payment distress."


def _score_income_stability(m: dict[str, Any]) -> tuple[float, str]:
    """Low coefficient of variation in income = stable."""
    avg_income = m["avg_monthly_income"]
    if avg_income <= 0:
        return 0.0, "Income stability cannot be assessed — no income detected."
    cv = m["income_cv"] * 100  # as percent
    if cv <= 5:
        score = 100.0
    elif cv <= 40:
        score = 100.0 - ((cv - 5) / 35) * 100
    else:
        score = 0.0
    if cv <= 5:
        qual = "Highly stable."
    elif cv <= 20:
        qual = "Moderately stable."
    else:
        qual = "Unstable income pattern."
    return _clip(score), f"Income CV is {cv:.1f}%. {qual}"


def _compute_confidence(
    m: dict[str, Any], transaction_count: int
) -> tuple[int, str]:
    """0-100 confidence in the assessment based on data quality."""
    confidence = 100.0
    months_total = m["months_total"]
    if months_total < 3:
        confidence -= 20
    if months_total > 0 and m["months_with_salary"] < months_total / 2:
        confidence -= 15
    if transaction_count < 20:
        confidence -= 15
    if m["avg_month_end_balance"] == 0:
        confidence -= 10
    if m["salary_gap_months"]:
        confidence -= 10
    confidence = int(_clip(confidence))
    if confidence >= 75:
        label = "High confidence"
    elif confidence >= 50:
        label = "Moderate confidence"
    else:
        label = "Low confidence"
    return confidence, label


def _scale_to_bureau(score_0_100: float) -> int:
    """
    Deprecated: previously scaled to a 300-900 bureau-style range, which
    was misleading (BankLens is not a credit bureau and does not have
    bureau data). Kept for backwards compatibility only — now returns
    the input rounded to int.
    """
    return int(round(score_0_100))


def compute_score(
    metrics: dict[str, Any], transaction_count: int
) -> dict[str, Any]:
    """
    Compute a cash-flow health score for the uploaded statement.

    IMPORTANT: This is NOT a credit score. It reflects only the cash-flow
    patterns visible in this single bank statement over the period covered.
    It does not incorporate bureau data, other accounts, or total
    indebtedness. A human underwriter must always make the lending decision.

    Returned shape:
        {
            'final_score':      int in [0, 100]   (cash-flow health, NOT bureau),
            'verdict':          'Healthy' | 'Review' | 'Flag',
            'confidence':       int in [0, 100],
            'confidence_label': str,
            'signal_breakdown': [...],
            'raw_score_0_100':  int,
        }
    """
    signals_spec = [
        ("Income Regularity", INCOME_REGULARITY_WEIGHT, _score_income_regularity),
        ("FOIR", FOIR_WEIGHT, _score_foir),
        ("Month-End Balance", BALANCE_HEALTH_WEIGHT, _score_balance_health),
        ("Bounce Events", BOUNCE_WEIGHT, _score_bounces),
        ("Income Stability", INCOME_STABILITY_WEIGHT, _score_income_stability),
    ]

    breakdown: list[dict[str, Any]] = []
    raw_total = 0.0
    for name, weight, fn in signals_spec:
        sub_score, explanation = fn(metrics)
        weighted = sub_score * weight
        raw_total += weighted
        breakdown.append(
            {
                "signal": name,
                "weight": weight,
                "score_0_100": int(round(sub_score)),
                "weighted_contribution": round(weighted, 1),
                "explanation": explanation,
            }
        )

    raw_total = _clip(raw_total)
    final_score = int(round(raw_total))

    if final_score >= HEALTHY_THRESHOLD:
        verdict = "Healthy"
    elif final_score >= REVIEW_THRESHOLD:
        verdict = "Review"
    else:
        verdict = "Flag"

    # Hard override: extreme FOIR (>65%) cannot be classed as Healthy
    foir = metrics.get("foir")
    if foir is not None and foir > FOIR_DECLINE and verdict == "Healthy":
        verdict = "Flag"

    # Hard override: >=3 months with no salary + any bounce = Flag
    salary_gaps = len(metrics.get("salary_gap_months", []))
    bounces = metrics.get("total_bounces", 0)
    if salary_gaps >= 3 and bounces >= 1 and verdict != "Flag":
        verdict = "Flag"

    confidence, conf_label = _compute_confidence(metrics, transaction_count)

    return {
        "final_score": final_score,
        "verdict": verdict,
        "confidence": confidence,
        "confidence_label": conf_label,
        "signal_breakdown": breakdown,
        "raw_score_0_100": int(round(raw_total)),
    }
