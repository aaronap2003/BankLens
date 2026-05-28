"""
Shared transaction categoriser.

One canonical source of category rules used by all four bank parsers
(SBI, HDFC, ICICI, Axis). Keeping rules here means salary detection
stays consistent across banks — a "NEFT CR-INFOSYS LTD SALARY" entry
classifies identically whether the statement is from SBI or Axis.

Order matters: more specific rules first. All matches are case-insensitive
substring matches.
"""
from __future__ import annotations


_CATEGORY_RULES: list[tuple[str, tuple[str, ...]]] = [
    (
        "Bounce or Return",
        ("CHQRET", "NACH RETURN", "ACH RETURN", "BOUNCE",
         "DISHONOUR", "INSUFFICIENT", "RETURN-", "REVERSAL"),
    ),
    (
        "Salary",
        ("SALARY", "PAYROLL", "PENSION", "RENTAL INCOME",
         "FREELANCE PAYMENT", "CLIENT PAYMENT", "FD MATURITY",
         # Inward credit prefixes (any spacing/punctuation variant)
         "NEFT CR", "NEFT-CR", "NEFT  CR",
         "IMPS CR", "IMPS-CR",
         "FT - CR", "FT-CR", "FT CR",
         "TRANSFER FROM SALARY", "TRANSFER FROM INCENTIVE",
         "FULL FINAL", "SETTLEMENT"),
    ),
    (
        "EMI or Loan",
        ("EMI", "LOAN", "NACH DR", "NACH/DR", "ACH DR", "ACH/DR", "BAJAJ"),
    ),
    (
        "Rent",
        ("RENT", "LANDLORD"),
    ),
    (
        "Food",
        ("SWIGGY", "ZOMATO", "INSTAMART"),
    ),
    (
        "Shopping",
        ("AMAZON", "FLIPKART", "MYNTRA", "MEESHO", "AJIO"),
    ),
    (
        "Groceries",
        ("BIGBASKET", "DMART", "GROFER", "BLINKIT", "GROCERY"),
    ),
    (
        "Utilities",
        ("ELECTRICITY", "BESCOM", "AIRTEL", "JIO", "BSNL",
         "TATA POWER", "MAHADISCOM", "BILL PAYMENT", "POSTPAID"),
    ),
    (
        "Entertainment",
        ("NETFLIX", "PRIME", "HOTSTAR", "SPOTIFY"),
    ),
    (
        "Fuel",
        ("PETROL", "INDIAN OIL", "HP PETROL", "BHARAT PETROLEUM", "FUEL"),
    ),
    (
        "ATM",
        ("ATM", "CASH WITHDRAWAL", "CASH-ATM"),
    ),
]


def classify(description: str) -> str:
    """Return the category for a single transaction description."""
    if not description:
        return "Others"
    up = description.upper()
    for category, keywords in _CATEGORY_RULES:
        if any(kw in up for kw in keywords):
            return category
    return "Others"
