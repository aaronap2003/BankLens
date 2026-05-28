"""
HDFC bank statement parser.

Format columns:    Date | Narration | Chq./Ref.No. | Value Dt | Withdrawal | Deposit | Closing Balance
Date format:       "dd/mm/yy" (e.g. "02/08/24")

Wrap-aware: narrations can wrap to a second line beneath the date row (e.g.
"PETROL\nPUMP"). Reference numbers are 16-digit zero-padded alphanumerics.

Implementation lives in engine/parser_hdfc.py for backwards compatibility —
this module is a thin wrapper exposing the standardised parse() interface.
"""
from __future__ import annotations

import pandas as pd

from engine.parser_hdfc import parse_transactions_hdfc as _parse_hdfc


def parse(text: str) -> pd.DataFrame:
    """
    Parse HDFC statement text into a standardised transactions DataFrame.

    Returns columns:
        date, description, ref, debit, credit, balance, category, month_year
    """
    return _parse_hdfc(text)
