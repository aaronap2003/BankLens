"""
generate.py — CLI to produce statement PDFs.

Usage:
    # Generate all profiles for one bank
    python -m generators.generate --bank hdfc --all --out /tmp/out
    python -m generators.generate --bank icici --all --out /tmp/out

    # Single profile
    python -m generators.generate --bank axis --profile hdfc_steady_professional --out /tmp/out

    # All banks at once (5 profiles each = 20 files)
    python -m generators.generate --all-banks --out /tmp/out

Filenames: {bank_id}_{profile_id}.pdf
"""
from __future__ import annotations

import argparse
import calendar
import os
from datetime import date

from .base import AccountHolder
from .data_engine import generate_transactions
from .profiles import ALL_PROFILES, Profile
from .renderer import render_statement
from .templates.hdfc  import HDFCTemplate
from .templates.icici import ICICITemplate
from .templates.axis  import AxisTemplate
from .templates.sbi   import SBITemplate


# ─── Bank registry — extend this dict to add a new bank ──────────────────────

BANK_REGISTRY = {
    "hdfc":  HDFCTemplate,
    "icici": ICICITemplate,
    "axis":  AxisTemplate,
    "sbi":   SBITemplate,
}


# ─── Account-holder factories per bank ──────────────────────────────────────

def _stable_hash(s: str) -> int:
    h = 0
    for c in s:
        h = (h * 31 + ord(c)) & 0xFFFFFFFFFFFF
    return h


def _hdfc_holder(profile: Profile) -> AccountHolder:
    h = _stable_hash(profile.holder_name)
    cust_id = str(60000000 + h % 9000000)
    acc_no  = f"50100{h % 100000:05d}{(h >> 16) & 0xfff:04d}"
    branches = {
        "MUMBAI":      ("BHAYENDER EAST - KASTURI UDYOG",
                         ["KASTURI UDYOG, SHOP NO 1,2,3", "NEAR PHATAK", "BHAYENDER EAST"],
                         "HDFC0001116"),
        "PUNE":        ("PUNE CAMP - MAIN BRANCH",
                         ["PLOT NO 4, MAIN ROAD", "CAMP AREA", "PUNE 411001"],
                         "HDFC0000216"),
        "GURGAON":     ("GURGAON DLF PHASE 4",
                         ["DLF GALLERIA, PHASE 4", "GURGAON SECTOR 28", "HARYANA"],
                         "HDFC0000537"),
        "BANGALORE":   ("KORAMANGALA - BLR",
                         ["80 FEET ROAD, KORAMANGALA", "4TH BLOCK", "BANGALORE 560034"],
                         "HDFC0000148"),
        "AHMEDABAD":   ("AHMEDABAD CG ROAD",
                         ["CG ROAD, NAVRANGPURA", "AHMEDABAD 380009", "GUJARAT"],
                         "HDFC0000071"),
    }
    binfo = branches.get(profile.city.upper(), branches["MUMBAI"])
    email = profile.holder_name.split()[-1].lower() + "@gmail.com"
    return AccountHolder(
        name=profile.holder_name,
        address_lines=["FLAT NO 12B, SUNRISE TOWERS", "MAIN ROAD"],
        city=profile.city.upper() + " 400001",
        state=profile.state.upper(),
        phone="022-XXXXX161",
        email=email,
        cust_id=cust_id,
        account_no=acc_no,
        open_date="22/04/2016",
        branch_name=binfo[0],
        branch_address_lines=binfo[1],
        ifsc=binfo[2],
    )


def _icici_holder(profile: Profile) -> AccountHolder:
    h = _stable_hash(profile.holder_name)
    cust_id = str(70000000 + h % 9000000)
    acc_no  = f"6240{h % 1000000000:09d}"   # 13-digit ICICI format
    branches = {
        "MUMBAI":     ("MUMBAI ANDHERI EAST",
                        ["A WING, GROUND FLOOR", "ANDHERI KURLA ROAD", "MUMBAI 400069"],
                        "ICIC0000104"),
        "PUNE":       ("PUNE WAKAD",
                        ["WAKAD ROAD", "BANER", "PUNE 411057"],
                        "ICIC0000264"),
        "GURGAON":    ("GURGAON CYBER CITY",
                        ["DLF CYBER CITY, PHASE III", "GURGAON 122002", "HARYANA"],
                        "ICIC0000094"),
        "BANGALORE":  ("BANGALORE M G ROAD",
                        ["NO 56, M G ROAD", "BANGALORE 560001", "KARNATAKA"],
                        "ICIC0000082"),
        "AHMEDABAD":  ("AHMEDABAD AMBAVADI",
                        ["NEAR PARIMAL GARDEN", "AMBAVADI", "AHMEDABAD 380006"],
                        "ICIC0000023"),
    }
    binfo = branches.get(profile.city.upper(), branches["MUMBAI"])
    email = profile.holder_name.split()[-1].lower() + "@gmail.com"
    return AccountHolder(
        name=profile.holder_name,
        address_lines=["FLAT NO 12B, SUNRISE TOWERS", "MAIN ROAD"],
        city=profile.city.upper() + " 400001",
        state=profile.state.upper(),
        phone="9XXXXXX161",
        email=email,
        cust_id=cust_id,
        account_no=acc_no,
        open_date="15/05/2017",
        branch_name=binfo[0],
        branch_address_lines=binfo[1],
        ifsc=binfo[2],
    )


def _axis_holder(profile: Profile) -> AccountHolder:
    h = _stable_hash(profile.holder_name)
    cust_id = str(800000000 + h % 90000000)
    acc_no  = f"913010{h % 10000000:07d}"   # 13-digit Axis format
    branches = {
        "MUMBAI":     ("MUMBAI BANDRA WEST",
                        ["LINKING ROAD", "BANDRA WEST", "MUMBAI 400050"],
                        "UTIB0000133"),
        "PUNE":       ("PUNE KOREGAON PARK",
                        ["NORTH MAIN ROAD", "KOREGAON PARK", "PUNE 411001"],
                        "UTIB0000456"),
        "GURGAON":    ("GURGAON SECTOR 14",
                        ["LEISURE VALLEY ROAD", "SECTOR 14", "GURGAON 122001"],
                        "UTIB0000158"),
        "BANGALORE":  ("BANGALORE INDIRANAGAR",
                        ["100 FEET ROAD", "INDIRANAGAR", "BANGALORE 560038"],
                        "UTIB0000201"),
        "AHMEDABAD":  ("AHMEDABAD CG ROAD",
                        ["CG ROAD", "NAVRANGPURA", "AHMEDABAD 380009"],
                        "UTIB0000080"),
    }
    binfo = branches.get(profile.city.upper(), branches["MUMBAI"])
    email = profile.holder_name.split()[-1].lower() + "@gmail.com"
    return AccountHolder(
        name=profile.holder_name,
        address_lines=["H NO 47-5-13", "MAIN ROAD"],
        city=profile.city.upper(),
        state=profile.state.upper(),
        phone="9XXXXXX161",
        email=email,
        cust_id=cust_id,
        account_no=acc_no,
        open_date="01-08-2018",
        branch_name=binfo[0],
        branch_address_lines=binfo[1],
        ifsc=binfo[2],
        micr="500021012",
    )


def _sbi_holder(profile: Profile) -> AccountHolder:
    h = _stable_hash(profile.holder_name)
    cust_id = str(900000000 + h % 90000000)
    acc_no  = f"32{h % 10000000000:010d}"
    branches = {
        "MUMBAI":     ("MUMBAI MAIN BRANCH",
                        ["NEAR HORNIMAN CIRCLE", "FORT", "MUMBAI 400023"],
                        "SBIN0000300"),
        "PUNE":       ("PUNE MAIN",
                        ["B WING, BUDHWAR PETH", "PUNE 411002", "MAHARASHTRA"],
                        "SBIN0000453"),
        "GURGAON":    ("GURGAON SECTOR 14",
                        ["SECTOR 14 MAIN MARKET", "GURGAON 122001", "HARYANA"],
                        "SBIN0001445"),
        "BANGALORE":  ("KORAMANGALA",
                        ["1ST BLOCK", "KORAMANGALA", "BANGALORE 560095"],
                        "SBIN0040291"),
        "AHMEDABAD":  ("AHMEDABAD MAIN",
                        ["BHADRA SQUARE", "AHMEDABAD 380001", "GUJARAT"],
                        "SBIN0000408"),
    }
    binfo = branches.get(profile.city.upper(), branches["MUMBAI"])
    email = profile.holder_name.split()[-1].lower() + "@gmail.com"
    return AccountHolder(
        name=profile.holder_name,
        address_lines=["FLAT 12B, SUNRISE TOWERS", "MAIN ROAD"],
        city=profile.city.upper() + " 400001",
        state=profile.state.upper(),
        phone="9XXXXXX161",
        email=email,
        cust_id=cust_id,
        account_no=acc_no,
        open_date="10/03/2015",
        branch_name=binfo[0],
        branch_address_lines=binfo[1],
        ifsc=binfo[2],
    )


HOLDER_FACTORIES = {
    "hdfc":  _hdfc_holder,
    "icici": _icici_holder,
    "axis":  _axis_holder,
    "sbi":   _sbi_holder,
}


# ─── Generation entry points ────────────────────────────────────────────────

def generate_one(profile: Profile, bank_id: str, out_dir: str) -> str:
    template_cls = BANK_REGISTRY.get(bank_id)
    if not template_cls:
        raise ValueError(f"Unknown bank '{bank_id}'. "
                          f"Registered: {list(BANK_REGISTRY)}")
    holder_factory = HOLDER_FACTORIES.get(bank_id)
    if not holder_factory:
        raise ValueError(f"No holder factory for bank '{bank_id}'")

    template = template_cls()
    holder   = holder_factory(profile)
    txns     = generate_transactions(profile)

    period_from = date(profile.period_start_year, profile.period_start_month, 1)
    last_y      = profile.period_start_year + (profile.period_start_month + profile.period_months - 2) // 12
    last_m      = ((profile.period_start_month + profile.period_months - 2) % 12) + 1
    period_to   = date(last_y, last_m, calendar.monthrange(last_y, last_m)[1])

    out_path = os.path.join(out_dir, f"{bank_id}_{profile.profile_id}.pdf")
    render_statement(out_path, template, holder, txns,
                     period_from, period_to, profile.opening_balance)
    return out_path


def generate_all(bank_id: str, out_dir: str) -> list[str]:
    os.makedirs(out_dir, exist_ok=True)
    return [generate_one(p, bank_id, out_dir) for p in ALL_PROFILES]


def generate_all_banks(out_root: str) -> dict:
    """Generate full sample dataset: out_root/<bank>/*.pdf for all banks."""
    results = {}
    for bank_id in BANK_REGISTRY:
        bank_dir = os.path.join(out_root, bank_id)
        os.makedirs(bank_dir, exist_ok=True)
        results[bank_id] = generate_all(bank_id, bank_dir)
    return results


def main():
    ap = argparse.ArgumentParser(description="Generate synthetic bank statement PDFs.")
    ap.add_argument("--bank", help="Bank ID: hdfc, icici, axis, sbi")
    ap.add_argument("--profile", help="Single profile_id")
    ap.add_argument("--all", action="store_true", help="All profiles for one bank")
    ap.add_argument("--all-banks", action="store_true",
                    help="All profiles for all banks (fills sample_uploads/)")
    ap.add_argument("--out", default=".", help="Output directory")
    args = ap.parse_args()

    if args.all_banks:
        results = generate_all_banks(args.out)
        for bank_id, paths in results.items():
            print(f"\n  {bank_id.upper()} ({len(paths)} files):")
            for p in paths:
                print(f"    ✓  {p}")
        return

    if not args.bank:
        ap.error("Must specify --bank or --all-banks")

    if args.all:
        for p in generate_all(args.bank, args.out):
            print(f"  ✓  {p}")
    elif args.profile:
        match = next((p for p in ALL_PROFILES if p.profile_id == args.profile), None)
        if not match:
            raise SystemExit(f"Unknown profile '{args.profile}'. "
                              f"Choices: {[p.profile_id for p in ALL_PROFILES]}")
        print(f"  ✓  {generate_one(match, args.bank, args.out)}")
    else:
        ap.error("Must specify --profile or --all (or --all-banks)")


if __name__ == "__main__":
    main()
