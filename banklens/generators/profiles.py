"""
Borrower profiles — bank-agnostic archetypes that describe what kind of
financial profile to generate. The data engine uses a Profile to produce
a list of Transactions; the bank template renders those transactions
into a specific layout.

Each profile knobs the realistic levers an underwriter cares about:
  - income level + regularity
  - EMI count + amount
  - bounce events
  - anomalies (large irregular credits, salary gaps, etc.)
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal


@dataclass
class Profile:
    """A borrower archetype. The data engine turns this into transactions."""
    profile_id: str                  # for filename, e.g. "salaried_clean"
    display_name: str                # for the docstring/log only
    holder_name: str                 # account name
    holder_age_band: Literal["young", "mid", "senior"] = "mid"
    city: str = "Mumbai"
    state: str = "Maharashtra"

    # Income shape
    salary_amount: float = 75000.0   # monthly salary (avg)
    salary_variability: float = 0.0  # 0.0 = fixed, 0.4 = freelancer-style swings
    salary_employer: str = "ACME CORP"
    salary_payday: int = 1            # day of month salary lands

    # Obligations (each tuple: monthly_emi_amount, lender_name, day_of_month)
    emis: list[tuple] = field(default_factory=list)

    # Lifestyle (mostly cosmetic — fills out the spending side of the ledger)
    rent: float = 0.0
    rent_day: int = 5
    monthly_groceries: float = 5000.0
    monthly_food_delivery: float = 2500.0
    monthly_shopping: float = 4000.0
    monthly_utilities: float = 2000.0
    monthly_fuel: float = 1500.0

    # Anomalies — chance and type. Generated independently each month.
    salary_gap_months: list[int] = field(default_factory=list)
    bounce_months: list[int] = field(default_factory=list)
    large_irregular_credits: list[tuple] = field(default_factory=list)
    # Each: (month_idx, amount, description)

    # Statement structure
    period_months: int = 3                # 2-3 months as per spec
    period_start_year: int = 2024
    period_start_month: int = 8
    opening_balance: float = 25000.0


# ─── Five realistic HDFC profiles ─────────────────────────────────────────────
# Designed to give variety in the score outputs and exercise the parser.

PROFILE_STEADY_PROFESSIONAL = Profile(
    profile_id="steady_professional",
    display_name="Steady professional — clean profile, single home loan EMI",
    holder_name="MR. RAJESH KUMAR",
    city="MUMBAI",
    state="MAHARASHTRA",
    salary_amount=95000.0,
    salary_variability=0.0,
    salary_employer="INFOSYS LTD",
    salary_payday=2,
    emis=[
        (28000.0, "HDFC HOME LOAN", 5),
    ],
    rent=0.0,           # owns home
    rent_day=0,
    monthly_groceries=8000.0,
    monthly_food_delivery=4000.0,
    monthly_shopping=6500.0,
    monthly_utilities=3500.0,
    monthly_fuel=3000.0,
    period_months=3,
    period_start_year=2024,
    period_start_month=8,
    opening_balance=42000.0,
)

PROFILE_RENTER_BALANCED = Profile(
    profile_id="renter_balanced",
    display_name="Mid-income renter with two EMIs, minor bounce",
    holder_name="MS. ANJALI MEHTA",
    city="PUNE",
    state="MAHARASHTRA",
    salary_amount=68000.0,
    salary_variability=0.0,
    salary_employer="WIPRO LIMITED",
    salary_payday=3,
    emis=[
        (12500.0, "BAJAJ FINSERV CAR LOAN", 7),
        (4500.0, "HDFC CREDIT CARD EMI", 10),
    ],
    rent=18000.0,
    rent_day=5,
    monthly_groceries=6500.0,
    monthly_food_delivery=3500.0,
    monthly_shopping=5500.0,
    monthly_utilities=2800.0,
    monthly_fuel=2500.0,
    bounce_months=[2],   # one EMI bounce in third month
    period_months=3,
    period_start_year=2024,
    period_start_month=7,
    opening_balance=18500.0,
)

PROFILE_HIGH_FOIR = Profile(
    profile_id="high_foir_overleveraged",
    display_name="High earner but overleveraged — 4 EMIs, FOIR ~62%",
    holder_name="MR. VIKRAM SINGH",
    city="GURGAON",
    state="HARYANA",
    salary_amount=145000.0,
    salary_variability=0.0,
    salary_employer="DELOITTE INDIA",
    salary_payday=1,
    emis=[
        (42000.0, "ICICI HOME LOAN", 5),
        (18500.0, "AUDI CAR LOAN", 7),
        (15000.0, "TATA CAPITAL PERSONAL", 10),
        (14000.0, "HDFC CREDIT CARD EMI", 12),
    ],
    rent=0.0,
    rent_day=0,
    monthly_groceries=12000.0,
    monthly_food_delivery=6500.0,
    monthly_shopping=15000.0,
    monthly_utilities=6500.0,
    monthly_fuel=5500.0,
    period_months=3,
    period_start_year=2024,
    period_start_month=6,
    opening_balance=85000.0,
)

PROFILE_FREELANCER_VARIABLE = Profile(
    profile_id="freelancer_variable",
    display_name="Freelancer with variable income, no fixed EMI, one large irregular credit",
    holder_name="MS. PRIYA RAMACHANDRAN",
    city="BANGALORE",
    state="KARNATAKA",
    salary_amount=78000.0,
    salary_variability=0.5,    # ±50% swing
    salary_employer="UPWORK CLIENT PAYMENT",
    salary_payday=15,
    emis=[],   # no fixed EMI
    rent=22000.0,
    rent_day=5,
    monthly_groceries=7500.0,
    monthly_food_delivery=5500.0,
    monthly_shopping=6500.0,
    monthly_utilities=3200.0,
    monthly_fuel=2200.0,
    large_irregular_credits=[
        (1, 250000.0, "IMPS-CR-FD MATURITY KOTAK BANK"),
    ],
    period_months=3,
    period_start_year=2024,
    period_start_month=5,
    opening_balance=58000.0,
)

PROFILE_DISTRESSED = Profile(
    profile_id="distressed_jobloss",
    display_name="Salaried then job loss — salary gap + multiple bounces",
    holder_name="MR. SURESH PATEL",
    city="AHMEDABAD",
    state="GUJARAT",
    salary_amount=55000.0,
    salary_variability=0.0,
    salary_employer="TECH MAHINDRA LTD",
    salary_payday=2,
    emis=[
        (16500.0, "HDFC HOME LOAN", 5),
        (5800.0, "BAJAJ TWO WHEELER LOAN", 8),
    ],
    rent=0.0,
    rent_day=0,
    monthly_groceries=5500.0,
    monthly_food_delivery=2200.0,
    monthly_shopping=2500.0,
    monthly_utilities=2400.0,
    monthly_fuel=1800.0,
    salary_gap_months=[1, 2],
    bounce_months=[1, 2],
    large_irregular_credits=[
        (1, 145000.0, "NEFT CR-TECH MAHINDRA FULL FINAL SETTLEMENT"),
    ],
    period_months=3,
    period_start_year=2024,
    period_start_month=4,
    opening_balance=32000.0,
)

ALL_PROFILES = [
    PROFILE_STEADY_PROFESSIONAL,
    PROFILE_RENTER_BALANCED,
    PROFILE_HIGH_FOIR,
    PROFILE_FREELANCER_VARIABLE,
    PROFILE_DISTRESSED,
]
