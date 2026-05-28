"""
ICICI bank statement parser.

Format columns (8):
    S.No | Value Date | Transaction Date | Cheque Number | Transaction Remarks
        | Withdrawal Amount (INR) | Deposit Amount (INR) | Balance (INR)

Date format:       "dd/mm/yyyy" (e.g. "07/10/2023")
Header text cues:  "DETAILED STATEMENT", "ICICI Bank", "Transaction Remarks"

Wrap pattern: "Transaction Remarks" can wrap to a second line that has no
date and no amounts — these continuation lines must be folded into the
preceding transaction's description.

Standard transaction line shape (after splitting by whitespace):
    SNo  ValueDate   TxnDate   ChqNo   <Remarks...>   Withdrawal   Deposit   Balance

ICICI uses 0.0 for the unused side of (withdrawal, deposit) — both columns
are always present numerically, but only one is non-zero.
"""
from __future__ import annotations

import re
from datetime import datetime
from typing import Optional

import pandas as pd

from .categories import classify as _classify


# ── Patterns ──────────────────────────────────────────────────────────────────

# A line that begins with "<S.No> dd/mm/yyyy dd/mm/yyyy ..."
_TXN_RE = re.compile(
    r"^\s*(\d+)\s+"                        # S.No
    r"(\d{2}/\d{2}/\d{4})\s+"              # Value Date
    r"(\d{2}/\d{2}/\d{4})\s+"              # Transaction Date
    r"(.+)$"                               # rest (cheque + remarks + amounts)
)

# An amount: digits with optional Indian grouping, decimal mandatory
_AMT_RE = re.compile(r"^[\d,]+\.\d{1,2}$")

# Lines we should never treat as transactions
_SKIP_TOKENS = (
    "icici bank",
    "detailed statement",
    "statement of account",
    "transaction remarks",
    "withdrawal amount",
    "deposit amount",
    "balance (inr)",
    "s.no",
    "s no",
    "branch",
    "account number",
    "ifsc",
    "micr",
    "account type",
    "page no",
    "transaction date from",
    "transactions list",
    "advanced search",
    "amount from",
    "cheque number from",
    "transaction posted in",
    "transaction type",
    "value date",
    "legends used",
    "vps  -",
    "neft  -",
    "imps  -",
    "upi  -",
    "ach  -",
    "transaction total",
    "closing balance",
    "opening balance",
    "registered office",
    "computer generated",
    "important message",
    "service tax",
    "this is a",
    "regards,",
)


def _is_skip(line: str) -> bool:
    s = line.strip().lower()
    if not s:
        return True
    if any(s.startswith(k) for k in _SKIP_TOKENS):
        return True
    return False


def _parse_amt(s: str) -> float:
    if not s or s.strip() in ("-", "0.0", "0.00"):
        return 0.0
    return float(s.replace(",", ""))


def _parse_date(s: str) -> Optional[datetime]:
    try:
        return datetime.strptime(s.strip(), "%d/%m/%Y")
    except ValueError:
        return None




# ── Core parser ───────────────────────────────────────────────────────────────

def parse(raw_text: str) -> pd.DataFrame:
    """
    Parse ICICI statement text into a standardised transactions DataFrame.

    Output columns:
        date, description, ref, debit, credit, balance, category, month_year
    """
    rows: list[dict]        = []
    continuation: list[str] = []
    last_idx_for_cont       = -1   # index in `rows` of the txn awaiting continuation

    for raw_line in raw_text.split("\n"):
        line = raw_line.strip()
        if _is_skip(line):
            continuation = []
            last_idx_for_cont = -1
            continue

        m = _TXN_RE.match(line)
        if not m:
            # Non-date line: this is either a continuation of the previous
            # transaction's remarks, or chrome we should ignore.
            # We accept it as continuation only if we just appended a row.
            if last_idx_for_cont >= 0 and len(line) <= 80:
                continuation.append(line)
            continue

        s_no, vdate_str, tdate_str, rest = (
            m.group(1), m.group(2), m.group(3), m.group(4)
        )

        # Flush any pending continuation onto the previous row first
        if continuation and last_idx_for_cont >= 0:
            extra = " ".join(continuation).strip()
            rows[last_idx_for_cont]["description"] = (
                rows[last_idx_for_cont]["description"] + " " + extra
            ).strip()
            rows[last_idx_for_cont]["category"] = _classify(
                rows[last_idx_for_cont]["description"])
            continuation = []

        tdate = _parse_date(tdate_str)
        if tdate is None:
            last_idx_for_cont = -1
            continue

        # Tokenise the rest. Working backwards we expect:
        #   ... <Remarks> <Withdrawal> <Deposit> <Balance>
        tokens = rest.split()
        if len(tokens) < 4:
            last_idx_for_cont = -1
            continue

        # Pop balance, deposit, withdrawal from the right
        try:
            bal_raw  = tokens.pop()
            dep_raw  = tokens.pop()
            wdr_raw  = tokens.pop()
        except IndexError:
            last_idx_for_cont = -1
            continue

        if not all(_AMT_RE.match(x) for x in (bal_raw, dep_raw, wdr_raw)):
            last_idx_for_cont = -1
            continue

        # Whatever remains is "<ChequeNumber?> <Remarks...>"
        # In ICICI the ref column has alphanumeric refs like N2408020000002,
        # 0000N240804000, IB0240500000123, or "-" for non-ref txns.
        # Identify it as the first remaining token if it's alphanumeric and
        # has a digit, with len >= 6.
        ref_no = ""
        if tokens:
            first = tokens[0]
            if first == "-":
                tokens = tokens[1:]
            elif (
                len(first) >= 6
                and any(ch.isdigit() for ch in first)
                and all(ch.isalnum() for ch in first)
            ):
                ref_no = first
                tokens = tokens[1:]

        description = " ".join(tokens).strip()

        debit  = _parse_amt(wdr_raw)
        credit = _parse_amt(dep_raw)
        balance = _parse_amt(bal_raw)

        rows.append({
            "date":        tdate,
            "description": description,
            "ref":         ref_no,
            "debit":       debit,
            "credit":      credit,
            "balance":     balance,
            "category":    _classify(description),
            "month_year":  tdate.strftime("%Y-%m"),
        })
        last_idx_for_cont = len(rows) - 1

    # Flush any final continuation
    if continuation and last_idx_for_cont >= 0:
        extra = " ".join(continuation).strip()
        rows[last_idx_for_cont]["description"] = (
            rows[last_idx_for_cont]["description"] + " " + extra
        ).strip()
        rows[last_idx_for_cont]["category"] = _classify(
            rows[last_idx_for_cont]["description"])

    df = pd.DataFrame(rows)
    if df.empty:
        return df
    df = df.sort_values("date", kind="stable").reset_index(drop=True)
    return df
