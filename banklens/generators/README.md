# BankLens Statement Generator — Modular Bank Template System

A scalable system for generating realistic synthetic bank statement PDFs
across multiple Indian banks, designed to support testing and parser
development for BankLens.

## Architecture

The system has three loosely-coupled layers:

```
┌─────────────────────────────────────────────────────────────┐
│  Profile (e.g. "freelancer with one large irregular credit") │
└────────────────────────┬────────────────────────────────────┘
                         │ describes
                         ▼
┌─────────────────────────────────────────────────────────────┐
│  Data Engine — bank-agnostic                                 │
│  Profile → list[Transaction] (normalised)                    │
└────────────────────────┬────────────────────────────────────┘
                         │ feeds
                         ▼
┌─────────────────────────────────────────────────────────────┐
│  Bank Template — bank-specific                               │
│  Renders Transaction list → bank's PDF format                │
│  (HDFC, SBI, ICICI, etc — one subclass per bank)            │
└─────────────────────────────────────────────────────────────┘
```

This separation means:
- **Profiles are reusable across banks.** A "high FOIR" profile produces
  the same realistic financial pattern whether rendered as HDFC or SBI.
- **Adding a new bank = writing one template subclass.** No changes to
  profiles, data engine, or the renderer driver.

## Files

```
generators/
├── __init__.py
├── base.py              # Transaction, AccountHolder, BankTemplate ABC
├── data_engine.py       # generate_transactions(profile) — bank-agnostic
├── profiles.py          # 5 borrower archetypes (Profile dataclasses)
├── renderer.py          # render_statement() driver + page-break logic
├── generate.py          # CLI entry point
└── templates/
    ├── __init__.py
    └── hdfc.py          # HDFCTemplate — recreates HDFC layout
```

## Generating Statements

```bash
# All 5 default HDFC profiles
python -m generators.generate --bank hdfc --all --out ./out

# A specific profile
python -m generators.generate --bank hdfc \
    --profile hdfc_freelancer_variable --out ./out
```

Output filenames: `{bank_id}_{profile_id}.pdf`

## Default HDFC Profiles

| profile_id                          | Description                                              |
|-------------------------------------|----------------------------------------------------------|
| `hdfc_steady_professional`          | Salaried, single home loan, clean profile               |
| `hdfc_renter_balanced`              | Mid-income renter, two EMIs, one bounce                 |
| `hdfc_high_foir_overleveraged`      | High earner, 4 EMIs, FOIR ~62%                          |
| `hdfc_freelancer_variable`          | Variable income, no EMI, one large irregular credit     |
| `hdfc_distressed_jobloss`           | Job loss mid-period, settlement credit + 2 EMI bounces  |

## Adding a New Bank

To support a new bank (e.g. ICICI), you only need to:

### 1. Write a `BankTemplate` subclass

Create `generators/templates/icici.py`:

```python
from reportlab.lib.units import mm
from ..base import BankTemplate, AccountHolder, StatementMeta, Transaction


class ICICITemplate(BankTemplate):
    BANK_NAME = "ICICI BANK"
    BANK_ID = "icici"
    SUPPORTS_VALUE_DATE = True

    def render_header(self, c, holder, meta, page_num) -> float:
        # Draw your bank's logo, account block, table headers...
        # Return the y coordinate where transaction rows should start.
        ...

    def render_row(self, c, txn, y, row_idx) -> float:
        # Render one transaction in your bank's column layout.
        # Return the y coordinate after this row (next row starts there).
        ...

    def render_summary_footer(self, c, meta, y) -> None:
        # Draw the statement-summary block at the end.
        ...
```

### 2. Register the template + an account-holder factory

In `generators/generate.py`:

```python
from .templates.icici import ICICITemplate

BANK_REGISTRY = {
    "hdfc":  HDFCTemplate,
    "icici": ICICITemplate,   # add this
}

def _icici_holder(profile: Profile) -> AccountHolder:
    """Construct an ICICI-flavoured AccountHolder from a profile."""
    return AccountHolder(
        name=profile.holder_name,
        ...
        ifsc=f"ICIC0{...}",
    )

HOLDER_FACTORIES = {
    "hdfc":  _hdfc_holder,
    "icici": _icici_holder,   # and this
}
```

### 3. (Optional) Add bank-specific profiles

Existing profiles work for any bank. If the new bank serves a different
demographic (e.g. an SME-focused bank), you can add new profiles to
`profiles.py` and reference them by `profile_id`.

That's it. No data engine changes, no renderer changes, no CLI changes.

## Design Notes

**Why is the data engine bank-agnostic?**

A salary credit is structurally a salary credit regardless of bank — only
the way it's rendered (column layout, date format, narration style) differs.
Keeping the data engine pure means we can A/B-test the same financial
profile across multiple banks without re-implementing the financial logic.

**Why right-aligned amounts via `drawRightString`?**

Indian bank statements right-align numeric columns. Using `drawRightString`
with a fixed right-edge x-coordinate keeps decimals aligned regardless of
the integer length (₹950 vs ₹1,50,000.00).

**Why are PDFs page-broken inside `render_statement` rather than in the
template?**

So that adding a new bank doesn't require re-implementing page-break
logic — it's a property of "rendering a long table on A4", not of any
specific bank.

**How do I make sure my new template's PDFs are pdfplumber-compatible?**

Use only text-rendering primitives (`canvas.drawString`, `drawRightString`)
— never embed text as raster images. The HDFC template does this and
produces fully extractable text.

## Testing the Output

```bash
# Verify text extraction works
python -c "
import pdfplumber
with pdfplumber.open('out/hdfc_hdfc_steady_professional.pdf') as pdf:
    for p in pdf.pages:
        print(p.extract_text()[:200])
        print('---')
"
```

If text extracts as expected, the file is ready for parser development.
