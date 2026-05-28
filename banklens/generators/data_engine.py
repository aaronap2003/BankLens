"""
Data engine — produces a list of normalised Transactions from a Profile.

Bank-agnostic. Every bank template consumes the same Transaction list.
Reference numbers use the authentic HDFC format:
  NEFT credit : N{yymmdd}{7-digit seq}          e.g. N2408020000001
  IMPS        : 000081{yymmdd}{5-digit}          e.g. 0000812408050001
  UPI (debit) : 000032{yymmdd}{5-digit}
  NACH debit  : 000002{yymmdd}{5-digit}
  ACH (TP)    : 000000{yymmdd}{5-digit}
  POS         : 0000N{yymmdd}{5-digit}
  ATM         : 00000000{yymmdd}{4-digit}
  IB BillPay  : IB0{yymmdd}000{4-digit}
"""
from __future__ import annotations

import calendar
import random
from datetime import date, timedelta
from typing import Optional

from .base import Transaction
from .profiles import Profile


# ─── Reference number generators (authentic HDFC format) ─────────────────────

def _ref_neft(d: date, idx: int) -> str:
    return f"N{d.strftime('%y%m%d')}{idx:07d}"

def _ref_imps(d: date, idx: int) -> str:
    return f"000081{d.strftime('%y%m%d')}{idx:05d}"

def _ref_upi(d: date, idx: int) -> str:
    return f"000032{d.strftime('%y%m%d')}{idx:05d}"

def _ref_nach(d: date, idx: int) -> str:
    return f"000002{d.strftime('%y%m%d')}{idx:05d}"

def _ref_ach(d: date, idx: int) -> str:
    return f"000000{d.strftime('%y%m%d')}{idx:05d}"

def _ref_pos(d: date, idx: int) -> str:
    return f"0000N{d.strftime('%y%m%d')}{idx:05d}"

def _ref_atm(d: date, idx: int) -> str:
    return f"00000000{d.strftime('%y%m%d')}{idx:04d}"

def _ref_ib(d: date, idx: int) -> str:
    return f"IB0{d.strftime('%y%m%d')}000{idx:04d}"


# ─── Helpers ──────────────────────────────────────────────────────────────────

def _last_day(year: int, month: int) -> int:
    return calendar.monthrange(year, month)[1]

def _safe_day(year: int, month: int, day: int) -> date:
    return date(year, month, min(day, _last_day(year, month)))


# ─── Main builder ─────────────────────────────────────────────────────────────

def generate_transactions(profile: Profile, seed: int = 42) -> list[Transaction]:
    rng    = random.Random(seed)
    txns: list[Transaction] = []
    balance = profile.opening_balance
    global_idx = 1   # monotonically increasing — keeps refs unique

    def next_idx() -> int:
        nonlocal global_idx
        global_idx += 1
        return global_idx

    for month_idx in range(profile.period_months):
        raw_m = profile.period_start_month + month_idx
        y     = profile.period_start_year + (raw_m - 1) // 12
        m     = ((raw_m - 1) % 12) + 1

        month_txns: list[Transaction] = []

        # ── 1. SALARY / INCOME CREDIT ─────────────────────────────────────
        if month_idx not in profile.salary_gap_months:
            sal_date = _safe_day(y, m, profile.salary_payday)
            if profile.salary_variability > 0:
                jitter = rng.uniform(-profile.salary_variability,
                                     profile.salary_variability)
                actual_sal = round(profile.salary_amount * (1 + jitter))
            else:
                actual_sal = profile.salary_amount
            balance += actual_sal
            mon_abbr = sal_date.strftime("%b %Y").upper()
            desc = f"NEFT CR-{profile.salary_employer} {mon_abbr}"
            month_txns.append(Transaction(
                date=sal_date,
                description=desc,
                ref_no=_ref_neft(sal_date, next_idx()),
                debit=0.0, credit=actual_sal, balance=round(balance, 2),
                value_date=sal_date,
            ))

        # ── 2. LARGE IRREGULAR CREDITS ────────────────────────────────────
        for (cred_month, amt, desc) in profile.large_irregular_credits:
            if cred_month == month_idx:
                cred_date = _safe_day(y, m, rng.randint(8, 20))
                balance  += amt
                month_txns.append(Transaction(
                    date=cred_date,
                    description=desc,
                    ref_no=_ref_imps(cred_date, next_idx()),
                    debit=0.0, credit=amt, balance=round(balance, 2),
                    value_date=cred_date,
                ))

        # ── 3. EMI DEBITS ─────────────────────────────────────────────────
        for (emi_amt, lender, emi_day) in profile.emis:
            emi_date = _safe_day(y, m, emi_day)
            is_first_emi = (profile.emis[0][1] == lender)
            if month_idx in profile.bounce_months and is_first_emi:
                # NACH return — deduct penalty only
                penalty = 590.0
                balance -= penalty
                month_txns.append(Transaction(
                    date=emi_date,
                    description=f"NACH RETURN-{lender}-INSUFFICIENT BAL",
                    ref_no=_ref_nach(emi_date, next_idx()),
                    debit=penalty, credit=0.0,
                    balance=round(balance, 2),
                    value_date=emi_date,
                ))
            else:
                balance -= emi_amt
                month_txns.append(Transaction(
                    date=emi_date,
                    description=f"NACH DR-{lender} EMI",
                    ref_no=_ref_nach(emi_date, next_idx()),
                    debit=emi_amt, credit=0.0,
                    balance=round(balance, 2),
                    value_date=emi_date,
                ))

        # ── 4. RENT ───────────────────────────────────────────────────────
        if profile.rent > 0 and profile.rent_day > 0:
            rent_date = _safe_day(y, m, profile.rent_day)
            balance  -= profile.rent
            mon_abbr  = rent_date.strftime("%b %Y").upper()
            month_txns.append(Transaction(
                date=rent_date,
                description=f"NEFT DR-RENT PAYMENT {mon_abbr} LANDLORD",
                ref_no=_ref_neft(rent_date, next_idx()),
                debit=profile.rent, credit=0.0,
                balance=round(balance, 2),
                value_date=rent_date,
            ))

        # ── 5. LIFESTYLE SPENDING ─────────────────────────────────────────
        def spend(total: float, narrations: list[str], n: int) -> None:
            nonlocal balance
            if total <= 0:
                return
            amounts = _split(total, n, rng)
            days    = sorted(rng.sample(range(2, 29), min(n, 26)))
            for i, amt in enumerate(amounts):
                day  = days[i] if i < len(days) else rng.randint(2, 28)
                txn_date = _safe_day(y, m, day)
                narr = rng.choice(narrations)
                balance -= amt
                # Route to correct ref format based on narration
                if narr.startswith("POS"):
                    ref = _ref_pos(txn_date, next_idx())
                elif narr.startswith("ATM"):
                    ref = _ref_atm(txn_date, next_idx())
                else:
                    ref = _ref_upi(txn_date, next_idx())
                month_txns.append(Transaction(
                    date=txn_date,
                    description=narr,
                    ref_no=ref,
                    debit=round(amt), credit=0.0,
                    balance=round(balance, 2),
                    value_date=txn_date,
                ))

        spend(profile.monthly_groceries, [
            "UPI-DR-DMART GROCERY STORE",
            "POS 416021XXXXXX8060 DMART AVENUE",
            "UPI-DR-BIGBASKET ONLINE GROCERY",
        ], 4)
        spend(profile.monthly_food_delivery, [
            "UPI-DR-SWIGGY ORDER FOOD DELIVERY",
            "UPI-DR-ZOMATO MEAL ORDER",
        ], 5)
        spend(profile.monthly_shopping, [
            "UPI-DR-AMAZON ONLINE SHOPPING",
            "UPI-DR-FLIPKART SHOPPING ORDER",
            "POS 416021XXXXXX8060 MYNTRA RETAIL",
        ], 3)
        spend(profile.monthly_utilities, [
            "UPI-DR-AIRTEL BROADBAND BILL",
            "UPI-DR-MAHADISCOM ELECTRICITY BILL",
            "UPI-DR-TATA POWER BILL PAYMENT",
        ], 2)
        spend(profile.monthly_fuel, [
            "POS 416021XXXXXX8060 INDIAN OIL FUEL",
            "POS 416021XXXXXX8060 HP PETROL PUMP",
        ], 2)

        month_txns.sort(key=lambda t: t.date)
        txns.extend(month_txns)

    # Final pass: re-sort all and recompute running balance
    txns.sort(key=lambda t: (t.date, 0 if t.credit > 0 else 1))
    bal = profile.opening_balance
    for t in txns:
        bal       = round(bal + t.credit - t.debit, 2)
        t.balance = bal

    return txns


def _split(total: float, n: int, rng: random.Random) -> list[float]:
    if n <= 1:
        return [round(total)]
    weights = [rng.uniform(0.6, 1.4) for _ in range(n)]
    s       = sum(weights)
    chunks  = [round(total * w / s) for w in weights]
    diff    = round(total) - sum(chunks)
    chunks[-1] += diff
    return chunks
