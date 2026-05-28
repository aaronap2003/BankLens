"""
Shared base types and abstract bank template.

The generator splits cleanly into three concerns:

  1. Profile     — a borrower archetype (income level, EMI count, anomaly type)
  2. Data engine — converts a profile into a list of normalised Transactions
  3. Bank template — knows how to render normalised Transactions into a
                     specific bank's PDF format

This file defines the shared types (Transaction, AccountHolder, BankTemplate
ABC) used by all three. To add a new bank, you only implement one
BankTemplate subclass — the data engine and profiles are reused as-is.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import date
from typing import Optional


# ─── Normalised data types — bank-agnostic ────────────────────────────────────

@dataclass
class Transaction:
    """A single transaction in normalised form. Each bank template knows how
    to map this onto its column layout (HDFC has 7 cols, SBI has 6, etc)."""
    date: date                       # transaction date
    description: str                 # human-readable narration (may wrap)
    ref_no: str                      # cheque / UTR / UPI ref / etc
    debit: float                     # 0.0 if a credit
    credit: float                    # 0.0 if a debit
    balance: float                   # running balance after this transaction
    value_date: Optional[date] = None  # HDFC has separate value date; defaults to txn date

    @property
    def is_credit(self) -> bool:
        return self.credit > 0

    @property
    def amount(self) -> float:
        return self.credit if self.is_credit else self.debit


@dataclass
class AccountHolder:
    """Account holder + branch details. Synthetic only — never real PII."""
    name: str
    address_lines: list[str]
    city: str
    state: str
    phone: str
    email: str
    cust_id: str
    account_no: str
    open_date: str           # "dd/mm/yyyy"
    branch_name: str
    branch_address_lines: list[str]
    ifsc: str
    micr: str = "400240150"
    branch_code: str = "1116"
    product_code: str = "114"
    nomination: str = "Registered"
    od_limit: float = 0.0
    currency: str = "INR"


@dataclass
class StatementMeta:
    """Period covered, opening balance, summary stats — fills the summary footer."""
    period_from: date
    period_to: date
    opening_balance: float
    closing_balance: float = 0.0     # filled in after rendering
    dr_count: int = 0
    cr_count: int = 0
    total_debits: float = 0.0
    total_credits: float = 0.0


# ─── Bank template ABC ────────────────────────────────────────────────────────

class BankTemplate(ABC):
    """
    A bank template knows two things:
      - how to render the page header (logo, account block, table headers)
      - how to render one transaction row in this bank's column layout

    Everything else (page breaks, summary footer, file IO) is handled by
    the StatementRenderer driver in renderer.py.
    """

    # Class-level identification
    BANK_NAME: str = ""              # e.g. "HDFC BANK"
    BANK_ID: str = ""                # short id for filenames, e.g. "hdfc"
    SUPPORTS_VALUE_DATE: bool = False  # HDFC yes, SBI no

    # ── Required template hooks ──────────────────────────────────────────

    @abstractmethod
    def render_header(self, canvas, holder: AccountHolder, meta: StatementMeta,
                      page_num: int) -> float:
        """
        Render the top-of-page header block (logo, account details, table
        headers). Return the y-coordinate where the body should start.
        """
        ...

    @abstractmethod
    def render_row(self, canvas, txn: Transaction, y: float, row_idx: int) -> float:
        """
        Render one transaction row at vertical position y.
        Return the y-coordinate AFTER this row (i.e. the next row should
        start there). row_idx is used for alternating-stripe styling.
        """
        ...

    @abstractmethod
    def render_summary_footer(self, canvas, meta: StatementMeta, y: float) -> None:
        """
        Render the statement summary footer (totals, generated date, etc).
        """
        ...

    # ── Optional hooks with sensible defaults ────────────────────────────

    def page_margins(self) -> dict:
        """Override to customise top/bottom/left/right margins (in mm)."""
        return {"top": 18, "bottom": 22, "left": 15, "right": 15}

    def fmt_date(self, d: date) -> str:
        """How this bank formats dates. Override per bank."""
        return d.strftime("%d/%m/%y")

    def fmt_amount(self, amount: float) -> str:
        """How this bank formats amounts. Override if needed."""
        if amount == 0:
            return ""
        s = f"{amount:,.2f}"
        # Indian grouping (1,23,456.78 instead of 123,456.78)
        parts = s.split(".")
        whole = parts[0].replace(",", "")
        dec = parts[1]
        if len(whole) <= 3:
            return f"{whole}.{dec}"
        last3 = whole[-3:]
        rest = whole[:-3]
        groups = []
        while len(rest) > 2:
            groups.insert(0, rest[-2:])
            rest = rest[:-2]
        if rest:
            groups.insert(0, rest)
        return ",".join(groups) + "," + last3 + "." + dec
