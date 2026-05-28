"""
Axis bank statement parser.

Format columns (7):
    Tran Date | Narration | Cheque No. | Value Date | Withdrawals | Deposits | Balance

Date format:       "dd-mm-yyyy" (e.g. "07-10-2013")
Header text cues:  "AXIS BANK", "STATEMENT FOR A/C", "Tran Date"

Layout shape: each transaction line is a single physical row in the
extracted text. Cheque No. column is often "-" or a numeric. Withdrawals
and Deposits are mutually exclusive (one is non-zero, the other is zero
or empty).

Standard transaction line:
    Tran-Date  <Narration words...>  ChqNo  Value-Date  Wdr  Dep  Balance
"""
from __future__ import annotations

import re
from datetime import datetime
from typing import Optional

import pandas as pd

from .categories import classify as _classify


# ── Patterns ──────────────────────────────────────────────────────────────────

_TXN_RE  = re.compile(r"^\s*(\d{2}-\d{2}-\d{4})\s+(.+)$")
_DATE_TOK = re.compile(r"^\d{2}-\d{2}-\d{4}$")
_AMT_RE  = re.compile(r"^[\d,]+\.\d{1,2}$")

_SKIP_TOKENS = (
    "axis bank",
    "summary of accounts",
    "relationship summary",
    "summary of account",
    "statement for a/c",
    "scheme",
    "lien amount",
    "ifsc code",
    "micr code",
    "tran date",
    "opening balance",
    "transaction total",
    "closing balance",
    "page ",
    "edge loyalty",
    "important message",
    "this is a system",
    "service tax",
    "home branch",
    "registered office",
    "joint holder",
    "nomination",
    "phone no",
    "email",
    "city",
    "pin :",
    "transaction date from",
    "transactions list",
    "branch :",
    "address :",
    "nominee",
    "savings",
    "current",
    "fixed deposit",
    "recurring deposit",
    "bank account  crn",
    "bank account",
    "loan against",
    "od limit",
    "currency",
    "account no",
    "value date",
    "computer generated",
)


def _is_skip(line: str) -> bool:
    s = line.strip().lower()
    if not s:
        return True
    if any(s.startswith(k) for k in _SKIP_TOKENS):
        return True
    return False


def _parse_amt(s: str) -> float:
    if not s or s.strip() in ("-", "0.0", "0.00", ""):
        return 0.0
    try:
        return float(s.replace(",", ""))
    except ValueError:
        return 0.0


def _parse_date(s: str) -> Optional[datetime]:
    try:
        return datetime.strptime(s.strip(), "%d-%m-%Y")
    except ValueError:
        return None




# ── Core parser ───────────────────────────────────────────────────────────────

def parse(raw_text: str) -> pd.DataFrame:
    """
    Parse Axis statement text into a standardised transactions DataFrame.

    Output columns:
        date, description, ref, debit, credit, balance, category, month_year
    """
    rows: list[dict] = []

    for raw_line in raw_text.split("\n"):
        line = raw_line.strip()
        if _is_skip(line):
            continue

        m = _TXN_RE.match(line)
        if not m:
            continue

        tdate_str, rest = m.group(1), m.group(2)
        tdate = _parse_date(tdate_str)
        if tdate is None:
            continue

        # Working from the right: ... <Narration> <ChqNo> <ValueDate> <Amt> <Balance>
        # Axis renders only the non-zero side (withdrawal OR deposit), so there
        # are exactly 2 amount tokens at the end of each line, not 3.
        tokens = rest.split()
        if len(tokens) < 4:
            continue

        # Pop balance and transaction amount
        try:
            bal_raw = tokens.pop()
            amt_raw = tokens.pop()
        except IndexError:
            continue

        if not _AMT_RE.match(bal_raw) or not _AMT_RE.match(amt_raw):
            continue

        # Pop value date
        if tokens and _DATE_TOK.match(tokens[-1]):
            vdate_str = tokens.pop()
        else:
            vdate_str = tdate_str

        # Pop cheque number — last remaining token if it looks like a ref
        ref_no = ""
        if tokens:
            cand = tokens[-1]
            if cand == "-":
                tokens.pop()
            elif (
                len(cand) >= 6
                and any(ch.isdigit() for ch in cand)
                and all(ch.isalnum() for ch in cand)
            ):
                ref_no = tokens.pop()

        description = " ".join(tokens).strip()

        # Determine debit vs credit from description (Axis shows only one
        # amount column populated per line).
        up = description.upper()
        is_credit = (
            "NEFT CR" in up or "IMPS CR" in up or "NEFT-CR" in up
            or "IMPS-CR" in up or "CREDIT INTEREST" in up
            or " CR-" in up or up.startswith("CR-")
            or "TRANSFER FROM" in up or "CASH DEP" in up
            or "REVERSAL" in up or "REFUND" in up
            or "SETTLEMENT" in up or "SALARY" in up
        )
        debit  = 0.0 if is_credit else _parse_amt(amt_raw)
        credit = _parse_amt(amt_raw) if is_credit else 0.0

        rows.append({
            "date":        tdate,
            "description": description,
            "ref":         ref_no,
            "debit":       debit,
            "credit":      credit,
            "balance":     _parse_amt(bal_raw),
            "category":    _classify(description),
            "month_year":  tdate.strftime("%Y-%m"),
        })

    df = pd.DataFrame(rows)
    if df.empty:
        return df
    df = df.sort_values("date", kind="stable").reset_index(drop=True)
    return df
