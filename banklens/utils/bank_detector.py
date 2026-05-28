"""
Bank detector — identifies which bank issued a statement from extracted text.

Returns one of: "sbi" | "hdfc" | "icici" | "axis" | "unknown".

Strategy: scan the first 3000 characters (covers the header region of any
real statement) for unique brand-name and structural cues. Each bank has
two-or-more cues; we use the first match in a priority order. When two
banks could plausibly match (e.g. both contain "BANK"), the more specific
brand name wins.
"""
from __future__ import annotations


# Brand-specific cues. Order matters: most specific first.
# Each bank has both a primary brand string and a couple of layout cues that
# rarely appear together except in a real statement of that bank.
_BANK_CUES = [
    ("hdfc", [
        "HDFC BANK",
        "We understand your world",
        "RTGS/NEFT IFSC : HDFC",
    ]),
    ("icici", [
        "ICICI Bank",
        "ICICI BANK",
        "DETAILED STATEMENT",
        "Transaction Remarks",
        "S No  Value Date  Transaction Date",
    ]),
    ("axis", [
        "AXIS BANK",
        "Axis Bank",
        "STATEMENT FOR A/C",
        "Tran Date",
        "eDGE LOYALTY",
    ]),
    ("sbi", [
        "STATE BANK OF INDIA",
        "State Bank of India",
        "IFS Code",                    # SBI uses "IFS Code" (no /); HDFC uses "RTGS/NEFT IFSC"
        "MICR Code",
    ]),
]


def detect_bank(text: str) -> str:
    """
    Return the bank id that best matches the given text.

    Looks at the first 3000 chars (header region). If multiple banks match,
    the one with the most cue hits wins. Ties go to the first listed.
    Returns "unknown" if no bank scores at least one hit.
    """
    if not text:
        return "unknown"
    head = text[:3000]
    head_upper = head.upper()

    scores: list[tuple[str, int]] = []
    for bank_id, cues in _BANK_CUES:
        hits = sum(1 for cue in cues if cue.upper() in head_upper)
        if hits > 0:
            scores.append((bank_id, hits))

    if not scores:
        return "unknown"

    # Highest-hit bank wins; ties broken by registration order.
    scores.sort(key=lambda x: (-x[1], _BANK_ORDER[x[0]]))
    return scores[0][0]


_BANK_ORDER = {bank_id: idx for idx, (bank_id, _) in enumerate(_BANK_CUES)}


def supported_banks() -> list[str]:
    """Return the list of supported bank ids."""
    return [bank_id for bank_id, _ in _BANK_CUES]
