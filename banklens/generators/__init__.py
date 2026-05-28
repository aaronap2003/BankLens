"""BankLens statement generator — modular bank-template system."""
from .base import BankTemplate, AccountHolder, StatementMeta, Transaction
from .data_engine import generate_transactions
from .profiles import (
    Profile, ALL_PROFILES,
    PROFILE_STEADY_PROFESSIONAL, PROFILE_RENTER_BALANCED,
    PROFILE_HIGH_FOIR, PROFILE_FREELANCER_VARIABLE, PROFILE_DISTRESSED,
)
from .renderer import render_statement
from .templates.hdfc import HDFCTemplate

__all__ = [
    "BankTemplate", "AccountHolder", "StatementMeta", "Transaction",
    "Profile", "ALL_PROFILES",
    "generate_transactions", "render_statement", "HDFCTemplate",
]
