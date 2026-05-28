"""
Narrative credit report generation.

Two modes:

  1. generate_credit_note()      - rule-based. Fully local. Always works.
                                   Produces a structured multi-paragraph
                                   credit memo in analyst tone.

  2. generate_ai_credit_note()   - optional. Sends ONLY the aggregated
                                   numerical metrics + the score breakdown
                                   to an LLM. Never sends transaction-level
                                   data or raw PDF text. Requires an
                                   OPENAI_API_KEY (or similar) in the env.
                                   Returns None if the key is missing.

The MVP default is rule-based. The AI path is a progressive enhancement.
"""
from __future__ import annotations

import os
from typing import Any, Optional


def _inr(amount: float) -> str:
    # local copy of the formatter used in insights.py to keep this module
    # self-contained and cheap to import
    sign = "-" if amount < 0 else ""
    amount = abs(amount)
    whole = int(round(amount))
    s = str(whole)
    if len(s) <= 3:
        grouped = s
    else:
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


def generate_credit_note(
    metrics: dict[str, Any],
    score_result: dict[str, Any],
    insights: list[dict[str, str]],
    statement_period: str,
) -> str:
    """
    Build a rule-based multi-paragraph credit memo as Markdown.

    This is the default narrative. It's deterministic, reproducible, and
    involves no network calls.
    """
    verdict = score_result["verdict"]
    final_score = score_result["final_score"]
    confidence = score_result["confidence"]
    conf_label = score_result["confidence_label"]

    verdict_lede = {
        "Healthy": (
            "Cash-flow patterns in this account look healthy for the period "
            "covered. This supports analyst review proceeding to standard checks."
        ),
        "Review": (
            "Cash-flow patterns in this account present a mixed picture and "
            "warrant closer analyst review before any decision is made."
        ),
        "Flag": (
            "Cash-flow patterns in this account contain material risk indicators "
            "that should be flagged for senior underwriter attention."
        ),
    }[verdict]

    # --- Section: Executive summary -----------------------------------------
    summary = (
        f"**Verdict: {verdict}** — cash-flow health score **{final_score}** / 100 "
        f"({conf_label}, {confidence}%).\n\n"
        f"{verdict_lede}"
    )

    # --- Section: Income profile --------------------------------------------
    avg_income = metrics["avg_monthly_income"]
    months_with_salary = metrics["months_with_salary"]
    months_total = metrics["months_total"]
    income_cv = metrics["income_cv"]
    income_para_parts = []
    if avg_income > 0:
        income_para_parts.append(
            f"Average monthly salary credit is {_inr(avg_income)}, observed in "
            f"{months_with_salary} of {months_total} statement months."
        )
        if income_cv <= 0.05:
            income_para_parts.append(
                "Income is highly stable with negligible variation, consistent "
                "with a single employer on a regular payroll cycle."
            )
        elif income_cv <= 0.15:
            income_para_parts.append(
                f"Income is reasonably stable (coefficient of variation "
                f"{income_cv * 100:.1f}%)."
            )
        else:
            income_para_parts.append(
                f"Income shows notable variability (coefficient of variation "
                f"{income_cv * 100:.1f}%), which reduces predictability and warrants "
                "enquiry into the employment pattern."
            )
    else:
        income_para_parts.append(
            "No salary credits were identified in the statement period. This is a "
            "material gap — the assessment cannot rely on a primary income stream."
        )

    # --- Section: Obligations -----------------------------------------------
    avg_obligations = metrics["avg_monthly_obligations"]
    foir = metrics["foir"]
    if foir is None:
        oblig_para = (
            "Fixed obligations could not be expressed as a percentage of income "
            "because no income was detected."
        )
    else:
        oblig_para = (
            f"Fixed obligations (EMI + loan repayments) average "
            f"{_inr(avg_obligations)} per month, representing "
            f"**{foir * 100:.1f}%** of income (FOIR)."
        )
        if foir <= 0.30:
            oblig_para += (
                " This is well within comfortable lending thresholds."
            )
        elif foir <= 0.40:
            oblig_para += " This is within the acceptable range."
        elif foir <= 0.50:
            oblig_para += (
                " This is elevated and approaching the 50% caution threshold "
                "commonly used in retail lending."
            )
        else:
            oblig_para += (
                " This is above the 50% caution threshold and indicates a heavy "
                "repayment burden relative to take-home pay."
            )

    # --- Section: Liquidity / balance ---------------------------------------
    avg_balance = metrics["avg_month_end_balance"]
    min_balance = metrics["min_month_end_balance"]
    months_near_zero = metrics["months_near_zero"]
    liquidity_para = (
        f"Average month-end balance is {_inr(avg_balance)} (minimum: "
        f"{_inr(min_balance)})."
    )
    if months_near_zero == 0:
        liquidity_para += (
            " Month-end balances stayed above 10% of monthly income throughout "
            "the period, indicating a consistent financial cushion."
        )
    elif months_near_zero < 3:
        liquidity_para += (
            f" Balance fell below 10% of monthly income in {months_near_zero} "
            "month(s), pointing to occasional tight-cash periods."
        )
    else:
        liquidity_para += (
            f" Balance fell below 10% of monthly income in {months_near_zero} "
            "months — indicating chronic cash-flow stress."
        )

    # --- Section: Payment history ------------------------------------------
    bounces = metrics["total_bounces"]
    if bounces == 0:
        payment_para = (
            "No bounce or return events were observed in the statement period — "
            "a clean payment history."
        )
    else:
        payment_para = (
            f"**{bounces}** bounce / return event(s) were observed, indicating "
            "insufficient funds at the time of payment. "
        )
        if bounces >= 3:
            payment_para += "This pattern is a significant negative indicator."
        elif bounces == 2:
            payment_para += "Two events in six months is a caution flag."
        else:
            payment_para += "One event is noted but not disqualifying on its own."

    # --- Section: Flagged insights -----------------------------------------
    non_green = [i for i in insights if i["severity"] != "green"]
    if non_green:
        bullets = "\n".join(
            f"- {i['text']}" for i in non_green[:6]
        )
        insights_para = f"Specific flags raised by the scoring engine:\n\n{bullets}"
    else:
        insights_para = (
            "The scoring engine raised no material risk flags for this borrower."
        )

    # --- Section: Recommendation -------------------------------------------
    rec_map = {
        "Healthy": (
            "Cash-flow indicators in this statement look healthy. The file can "
            "proceed to the analyst's standard checks (bureau pull, employment "
            "verification, total indebtedness, KYC). This statement alone does "
            "not constitute a credit decision."
        ),
        "Review": (
            "The analyst should review the specific flags listed above with the "
            "borrower — in particular, income irregularity or elevated FOIR — "
            "and pull bureau data and other account history before forming a "
            "view."
        ),
        "Flag": (
            "This statement contains material cash-flow risk indicators that "
            "should be flagged for senior review. Before any decision, confirm "
            "the statement period is representative, pull bureau data, and "
            "consider supplementary evidence (a second account, co-applicant "
            "income, recent salary slips)."
        ),
    }
    recommendation = rec_map[verdict]

    parts = [
        "## Cash-Flow Health Assessment",
        f"**Statement period:** {statement_period}",
        "",
        "_This is an analyst aid based on a single bank statement. It is not a "
        "credit score and does not replace bureau data or underwriter judgement._",
        "",
        "### Executive summary",
        summary,
        "",
        "### Income profile",
        " ".join(income_para_parts),
        "",
        "### Repayment obligations",
        oblig_para,
        "",
        "### Liquidity",
        liquidity_para,
        "",
        "### Payment history",
        payment_para,
        "",
        "### Risk flags",
        insights_para,
        "",
        "### Recommendation",
        recommendation,
        "",
        "---",
        "_Generated by BankLens. This note analyses one bank statement only — "
        "it is not a credit score, does not use bureau data, and does not "
        "account for other accounts or total indebtedness. A human underwriter "
        "must review the full application._",
    ]
    return "\n".join(parts)


def generate_ai_credit_note(
    metrics: dict[str, Any],
    score_result: dict[str, Any],
    insights: list[dict[str, str]],
    statement_period: str,
) -> Optional[str]:
    """
    Optional LLM-backed narrative. Returns None if:
        - The OPENAI_API_KEY env var is not set, or
        - The openai SDK is not installed, or
        - The request fails for any reason.

    IMPORTANT: Only aggregated metrics + the score breakdown are sent.
    No transaction-level data, no descriptions, no PDF text.
    """
    try:
        import streamlit as _st
        api_key = _st.secrets.get("OPENAI_API_KEY", "") or os.environ.get("OPENAI_API_KEY", "")
    except Exception:
        api_key = os.environ.get("OPENAI_API_KEY", "")
    if not api_key:
        return None

    model = ""
    try:
        import streamlit as _st
        model = _st.secrets.get("BANKLENS_LLM_MODEL", "") or os.environ.get("BANKLENS_LLM_MODEL", "gpt-4o-mini")
    except Exception:
        model = os.environ.get("BANKLENS_LLM_MODEL", "gpt-4o-mini")

    try:
        from openai import OpenAI  # type: ignore[import-not-found]
    except ImportError:
        return None

    # Build a sanitised payload — numbers and counts only.
    payload = {
        "statement_period": statement_period,
        "verdict": score_result["verdict"],
        "final_score": score_result["final_score"],
        "confidence": score_result["confidence"],
        "metrics": {
            "avg_monthly_income": round(metrics["avg_monthly_income"], 2),
            "avg_monthly_obligations": round(metrics["avg_monthly_obligations"], 2),
            "foir": (
                round(metrics["foir"], 4) if metrics["foir"] is not None else None
            ),
            "avg_month_end_balance": round(metrics["avg_month_end_balance"], 2),
            "min_month_end_balance": round(metrics["min_month_end_balance"], 2),
            "months_near_zero": metrics["months_near_zero"],
            "months_with_salary": metrics["months_with_salary"],
            "months_total": metrics["months_total"],
            "income_cv": round(metrics["income_cv"], 4),
            "total_bounces": metrics["total_bounces"],
            "n_large_irregular_credits": len(metrics["large_irregular_credits"]),
        },
        "signal_breakdown": [
            {
                "signal": s["signal"],
                "score_0_100": s["score_0_100"],
                "weight": s["weight"],
            }
            for s in score_result["signal_breakdown"]
        ],
        "insight_severities": [i["severity"] for i in insights],
    }

    system_prompt = (
        "You are a credit analyst writing a one-page cash-flow health note "
        "for an Indian NBFC. Tone: concise, analytical, neutral. Use INR "
        "formatting. Produce Markdown with the sections: Executive summary, "
        "Income, Obligations, Liquidity, Payment history, Recommendation. "
        "Do not fabricate facts that are not in the provided metrics. "
        "Make clear this is an analyst aid based on ONE bank statement, "
        "not a credit score and not a bureau-equivalent assessment."
    )
    user_prompt = (
        "Write the cash-flow health note for the following aggregated "
        "bank-statement analysis:\n\n" + str(payload)
    )

    try:
        client = OpenAI(api_key=api_key)
        resp = client.chat.completions.create(
            model=model,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            temperature=0.2,
        )
        return resp.choices[0].message.content
    except Exception:
        return None
