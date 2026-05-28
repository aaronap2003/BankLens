"""
SBI bank statement parser.

Format columns:    Date | Details | Ref No./Cheque No | Debit | Credit | Balance
Date format:       "01 JAN 2025"

Wrap-aware: descriptions can span 2-3 lines; the date-anchored line carries
the amount columns, preceding lines carry description preamble.

Implementation lives in engine/parser.py for backwards compatibility — this
module is a thin wrapper exposing the standardised parse() interface.
"""
from __future__ import annotations

import pandas as pd

from engine.parser import parse_transactions as _parse_sbi


def parse(text: str) -> pd.DataFrame:
    """
    Parse SBI statement text into a standardised transactions DataFrame.

    Returns columns:
        date, description, ref, debit, credit, balance, category, month_year
    """
    return _parse_sbi(text)
