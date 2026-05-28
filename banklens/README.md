# BankLens — Bank Statement Cash-Flow Health Check

> **Not a credit score.** BankLens analyses cash-flow patterns in a single uploaded bank statement. It does **not** use bureau data (CIBIL/Experian), does **not** see other accounts or credit cards, and does **not** measure total indebtedness. It is an analyst aid, not a lending decision.

Local-first Streamlit app that takes a digital SBI bank statement PDF and produces a transparent, rule-based cash-flow health assessment: 0–100 health score, verdict (Healthy / Review / Flag), risk insights, and a downloadable Excel report.

## Run locally

```bash
# 1. Create and activate a virtual environment (optional but recommended)
python3 -m venv .venv
source .venv/bin/activate     # on Windows: .venv\Scripts\activate

# 2. Install dependencies
pip install -r requirements.txt

# 3. Start the app
streamlit run app.py
```

Streamlit will open the app in your default browser at `http://localhost:8501`.

Upload any of the synthetic SBI sample PDFs to see the pipeline run end-to-end.

## Project layout

```
banklens/
├── app.py                    # Streamlit UI — the only entry point
├── requirements.txt
├── README.md
├── engine/                   # all scoring logic (deterministic, local-only)
│   ├── __init__.py
│   ├── extractor.py          # pdfplumber-based PDF → text
│   ├── parser.py             # text → transactions DataFrame + category classification
│   ├── features.py           # transactions → financial metrics
│   ├── scorer.py             # metrics → 0-100 health score + confidence + breakdown
│   ├── insights.py           # metrics → human-readable risk flags
│   └── narrative.py          # rule-based health note (optional LLM path)
└── reports/
    ├── __init__.py
    └── exporter.py           # full analysis → multi-sheet .xlsx
```

Each module is imported directly by `app.py` and can also be used from a notebook or script.

## Deploy to Streamlit Cloud

1. Push this repository to GitHub (ensure `.streamlit/secrets.toml` is in `.gitignore` — it already is).
2. Go to [share.streamlit.io](https://share.streamlit.io) → **New app**.
3. Select your repo, branch, and set **Main file path** to `app.py`.
4. Under **Advanced settings → Secrets**, paste the contents of `.streamlit/secrets.toml.example` and fill in your values:
   ```toml
   OPENAI_API_KEY = "sk-..."
   BANKLENS_LLM_MODEL = "gpt-4o-mini"
   ```
   Leave `OPENAI_API_KEY` blank to run in fully rule-based mode (AI narrative toggle will be disabled).
5. Click **Deploy**. Streamlit Cloud installs `requirements.txt` and starts the app.

### Environment variables

| Variable | Required | Default | Purpose |
|---|---|---|---|
| `OPENAI_API_KEY` | No | — | Enables AI-written credit memo |
| `BANKLENS_LLM_MODEL` | No | `gpt-4o-mini` | OpenAI model for AI narrative |

### Local dev with secrets

```bash
cp .streamlit/secrets.toml.example .streamlit/secrets.toml
# Edit secrets.toml and add your OPENAI_API_KEY
streamlit run app.py
```

## Optional: AI narrative

By default, the credit memo on screen is **rule-based** — pure Python templating, no AI, no network. If you want an LLM-written version instead, provide an `OPENAI_API_KEY`. The "AI narrative" toggle in the credit-memo section will then become available. Even if enabled, **only aggregated numerical metrics** are sent to the LLM — never raw PDF text or transaction details.

**Local:** set the key in `.streamlit/secrets.toml` (preferred) or as an environment variable:
```bash
export OPENAI_API_KEY=sk-...
streamlit run app.py
```

**Streamlit Cloud:** add the key in the app's Secrets dashboard (see deployment instructions above).

## Scoring model at a glance

Five sub-signals on 0–100, combined with weights, then surfaced as a 0–100 health score:

| Signal             | Weight | What it measures                                           |
|--------------------|:------:|-------------------------------------------------------------|
| Income Regularity  | 25%    | Share of months with a detected salary/income credit       |
| FOIR               | 30%    | Fixed obligations (EMI + loans) as % of income             |
| Month-end Balance  | 20%    | Average end-balance relative to income, near-zero months   |
| Bounce Events      | 20%    | Count of returns / dishonours / insufficient-fund events   |
| Income Stability   |  5%    | Coefficient of variation of monthly income                 |

Verdict thresholds: `≥ 70 → Healthy`, `≥ 45 → Review`, else `Flag`.

Two hard overrides (regardless of score): FOIR > 65% downgrades a Healthy verdict to Flag, and ≥3 salary-gap months combined with any bounce event downgrades to Flag.

## Scope

**In:** digital SBI PDFs · single file upload · keyword-based category classification · deterministic scoring · Excel export · rule-based narrative

**Out (by design):** OCR / scanned PDFs · multi-bank formats · batch processing · database persistence · authentication · mobile layout · bureau data / CIBIL integration

## Important context

This tool surfaces patterns inside one bank statement. It is useful for catching obvious red flags (bounces, salary gaps, untenable EMI burden) and for giving an analyst a fast first read on a file. It is **not** a substitute for:

- A bureau pull (CIBIL, Experian, Equifax)
- A view across the borrower's other accounts
- Underwriter judgement on KYC, employment verification, end-use, etc.

Use the verdict as a sorting hint, not as a decision.
