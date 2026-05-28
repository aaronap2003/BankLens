"""
Parse raw SBI statement text into a structured transactions DataFrame.

The SBI statement format (as seen in the MVP test files) uses columns:
    Date | Details | Ref No./Cheque No | Debit | Credit | Balance

Challenges:
  1. Descriptions often wrap across 2-3 lines, e.g.
        "NEFT CR-ACME TECHNOLOGIES SALARY JAN"
        "01 JAN 2025 NEFT2501001 - 95,000.00 95,000.00"
     so the date-anchored line carries the amount columns, while the
     preceding line(s) carry part of the description.
  2. Empty debit/credit cells are rendered as "-".
  3. Header/footer lines ("State Bank of India", column headers, etc.)
     must be skipped.

Strategy: walk the lines once. When a line starts with a date, treat it
as the amount-bearing row for a transaction; any non-header lines seen
since the last transaction are treated as the description preamble and
prepended to the description.
"""
from __future__ import annotations

import re
from datetime import datetime
from typing import List, Optional

import pandas as pd


# --- Regex building blocks --------------------------------------------------

# Matches e.g. "01 JAN 2025 ..."
_DATE_RE = re.compile(r"^(\d{1,2}\s+[A-Za-z]{3}\s+\d{4})\s+(.*)$")

# Matches an amount token: either a formatted number like "1,23,456.78" or a "-"
_AMT_RE = re.compile(r"[\d,]+\.\d{2}|-")

# Lines we know are statement chrome, not transactions
_HEADER_KEYWORDS = (
    "state bank",
    "account statement",
    "account name",
    "account number",
    "branch",
    "ifs code",
    "account type",
    "micr code",
    "statement period",
    "ref no",
    "date details",
    "debit credit",
    "page ",
    "opening balance",
    "closing balance",
)

# Preamble fragments that leak in from wrapped column headers
_PREAMBLE_NOISE = {"No", "No.", "Ref No./Cheque"}


from parsers.categories import classify


# --- Core parsing -----------------------------------------------------------

def _is_header_line(line: str) -> bool:
    low = line.lower()
    if any(kw in low for kw in _HEADER_KEYWORDS):
        return True
    if line.strip() in {"No", "No."}:
        return True
    return False


def _clean_preamble(preamble: list[str]) -> list[str]:
    """Drop column-header leftovers and orphan year fragments like '2025'."""
    out: list[str] = []
    for ln in preamble:
        s = ln.strip()
        if s in _PREAMBLE_NOISE:
            continue
        if re.fullmatch(r"\d{4}", s):
            continue
        out.append(s)
    return out


def _parse_amount(raw: str) -> float:
    """Turn '1,23,456.78' or '-' into a float."""
    if not raw or raw.strip() == "-":
        return 0.0
    return float(raw.replace(",", ""))


def _parse_date(raw: str) -> Optional[datetime]:
    """Parse '01 JAN 2025' -> datetime. Returns None on failure."""
    try:
        return datetime.strptime(raw.strip(), "%d %b %Y")
    except ValueError:
        try:
            return datetime.strptime(raw.strip(), "%d %B %Y")
        except ValueError:
            return None


def parse_transactions(raw_text: str) -> pd.DataFrame:
    """
    Parse the full statement text into a tidy transactions DataFrame.

    Columns:
        date           : pandas datetime
        description    : cleaned, whitespace-collapsed string
        ref            : reference / cheque number (may be empty)
        debit          : float (0.0 if this row is a credit)
        credit         : float (0.0 if this row is a debit)
        balance        : float (running balance after the transaction)
        category       : one of the classes from classify()
        month_year     : 'YYYY-MM' string, convenient for groupby
    """
    preamble: list[str] = []
    rows: list[dict] = []

    for raw_line in raw_text.split("\n"):
        line = raw_line.strip()
        if not line:
            preamble = []
            continue
        if _is_header_line(line):
            preamble = []
            continue

        match = _DATE_RE.match(line)
        if not match:
            # Could be a wrapped description fragment for the *next* transaction
            preamble.append(line)
            continue

        date_str, rest = match.group(1), match.group(2)
        date = _parse_date(date_str)
        if date is None:
            preamble = []
            continue

        # The last 3 whitespace-separated tokens should be debit, credit, balance.
        tokens = rest.rsplit(None, 3)
        if len(tokens) < 4:
            # Not a transaction row (probably metadata with a leading date); skip.
            preamble = []
            continue
        head, deb_raw, cred_raw, bal_raw = tokens
        if not all(_AMT_RE.fullmatch(t) for t in (deb_raw, cred_raw, bal_raw)):
            preamble = []
            continue

        # Split off a trailing ref number if the last token of `head` looks like one
        # (alphanumeric, contains a digit, at least 4 chars).
        head_parts = head.rsplit(None, 1)
        if (
            len(head_parts) == 2
            and re.search(r"\d", head_parts[1])
            and len(head_parts[1]) >= 4
        ):
            desc_tail, ref_no = head_parts[0], head_parts[1]
        else:
            desc_tail, ref_no = head, ""

        desc_parts = _clean_preamble(preamble) + [desc_tail]
        description = re.sub(r"\s+", " ", " ".join(desc_parts)).strip()
        preamble = []

        rows.append(
            {
                "date": date,
                "description": description,
                "ref": ref_no,
                "debit": _parse_amount(deb_raw),
                "credit": _parse_amount(cred_raw),
                "balance": _parse_amount(bal_raw),
                "category": classify(description),
                "month_year": date.strftime("%Y-%m"),
            }
        )

    df = pd.DataFrame(rows)
    if df.empty:
        return df

    # Stable ordering: by date, then by original appearance (preserved by
    # sort being stable).
    df = df.sort_values("date", kind="stable").reset_index(drop=True)
    return df
