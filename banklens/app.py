"""
BankLens — Streamlit UI.

Run locally:
    streamlit run app.py

The UI is one page, top-down, with clearly separated sections:
    1. Upload
    2. Headline score + verdict + confidence
    3. Key metrics (card strip)
    4. Score breakdown (per signal)
    5. Risk insights
    6. Monthly cashflow chart
    7. Category spend chart
    8. Full transactions table
    9. Credit memo + Excel download

All processing runs locally. The only optional network call is the
opt-in AI narrative, which sends only aggregated numbers.
"""
from __future__ import annotations

import html
import os
from datetime import datetime

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from engine.extractor import ExtractionError, extract_text
from engine.features import compute_metrics
from engine.insights import generate_insights
from engine.narrative import generate_ai_credit_note, generate_credit_note
from engine.scorer import compute_score
from parsers import sbi_parser, hdfc_parser, icici_parser, axis_parser
from utils.bank_detector import detect_bank, supported_banks
from reports.exporter import build_excel_report


# ==============================================================================
# Page config
# ==============================================================================

st.set_page_config(
    page_title="BankLens — Bank Statement Credit Engine",
    page_icon="◐",
    layout="wide",
    initial_sidebar_state="collapsed",
)


# ==============================================================================
# Security helpers
# ==============================================================================

def esc(value: object) -> str:
    """Escape PDF-derived strings before HTML interpolation."""
    return html.escape(str(value))


# ==============================================================================
# Styling — editorial credit-memo aesthetic
# ==============================================================================

CUSTOM_CSS = """
<style>
    /* ─────────────────────────────────────────────────────────────────────────
     * BankLens V7 — Swiss Financial Precision
     *
     * Direction: Authoritative, structured, premium financial document aesthetic.
     *            Light ground, deep navy structure, cream panels.
     * Fonts:     Libre Baskerville (headings/numbers), IBM Plex Sans (body),
     *            IBM Plex Mono (data labels/refs)
     * Palette:   Off-white ground (#f8f6f1), cream panels (#ffffff),
     *            navy structure (#1c2b4a), gold accent (#b8922a)
     * Layout:    Panel-based, 2-column compositions, grouped sections
     * ─────────────────────────────────────────────────────────────────────── */

    @import url('https://fonts.googleapis.com/css2?family=Libre+Baskerville:ital,wght@0,400;0,700;1,400&family=IBM+Plex+Sans:wght@300;400;500;600&family=IBM+Plex+Mono:wght@400;500&display=swap');

    /* ── Design tokens ── */
    :root {
        --page-bg:      #f4f1eb;
        --panel-bg:     #fefcf8;
        --panel-bg-alt: #f8f5ee;
        --navy:         #1c2b4a;
        --navy-mid:     #2e4070;
        --navy-light:   #e8ecf4;
        --ink:          #1a1f2e;
        --ink-mid:      #4a5568;
        --ink-light:    #8a9ab5;
        --border:       #ddd9d0;
        --border-strong:#b8b0a4;
        --gold:         #b8922a;
        --gold-light:   #f5ead6;
        --green:        #2a7a52;
        --green-light:  #e8f5ee;
        --amber:        #c07020;
        --amber-light:  #fdf0e0;
        --red:          #c03040;
        --red-light:    #fdecea;
        --blue:         #2860a8;
        --blue-light:   #e8f0fa;
        --shadow-sm:    0 1px 3px rgba(28,43,74,0.08), 0 1px 2px rgba(28,43,74,0.05);
        --shadow:       0 4px 12px rgba(28,43,74,0.10), 0 2px 4px rgba(28,43,74,0.06);
        --shadow-lg:    0 8px 24px rgba(28,43,74,0.12), 0 4px 8px rgba(28,43,74,0.07);
        --radius-sm:    3px;
        --radius:       6px;
        --radius-lg:    10px;
    }

    /* ── Base ── */
    .stApp {
        background: var(--page-bg) !important;
        color: var(--ink);
    }
    html, body, [class*="css"] {
        font-family: 'IBM Plex Sans', system-ui, sans-serif;
        color: var(--ink);
        background: var(--page-bg);
    }
    h1, h2, h3 {
        font-family: 'Libre Baskerville', Georgia, serif !important;
        letter-spacing: -0.01em;
        color: var(--navy) !important;
    }

    /* ── Layout ── */
    .block-container {
        padding-top: 0 !important;
        padding-bottom: 4rem !important;
        max-width: 1280px !important;
    }

    /* ─────────────────────────────────────────────────────────
     * MASTHEAD
     * ───────────────────────────────────────────────────────── */
    .masthead {
        background: var(--navy);
        padding: 0;
        margin-bottom: 2rem;
    }
    .masthead-inner {
        display: flex;
        align-items: center;
        gap: 0;
        min-height: 52px;
    }
    .masthead-logo-block {
        background: var(--gold);
        padding: 0 1.4rem;
        height: 52px;
        display: flex;
        align-items: center;
        flex-shrink: 0;
    }
    .masthead-logo {
        font-family: 'Libre Baskerville', Georgia, serif;
        font-size: 1.25rem;
        font-weight: 700;
        color: #fff;
        letter-spacing: -0.02em;
        white-space: nowrap;
    }
    .masthead-divider {
        width: 1px;
        height: 52px;
        background: rgba(255,255,255,0.12);
    }
    .masthead-tagline {
        padding: 0 1.4rem;
        font-family: 'IBM Plex Sans', sans-serif;
        font-size: 0.76rem;
        font-weight: 300;
        color: rgba(255,255,255,0.45);
        letter-spacing: 0.02em;
        white-space: nowrap;
    }
    .masthead-spacer { flex: 1; }
    .masthead-chips {
        display: flex;
        gap: 0.5rem;
        padding-right: 1.2rem;
        align-items: center;
    }
    .masthead-chip {
        font-family: 'IBM Plex Mono', monospace;
        font-size: 0.58rem;
        letter-spacing: 0.12em;
        text-transform: uppercase;
        padding: 0.2rem 0.5rem;
        border-radius: 2px;
        border: 1px solid rgba(255,255,255,0.15);
        color: rgba(255,255,255,0.5);
    }
    .masthead-chip.lit {
        background: rgba(184,146,42,0.18);
        border-color: var(--gold);
        color: var(--gold);
    }
    /* Hero text — appears below the nav bar */
    .masthead-hero {
        padding: 1.6rem 1.8rem 1.8rem 1.8rem;
        border-top: 1px solid rgba(255,255,255,0.08);
    }
    .masthead-hero-title {
        font-family: 'Libre Baskerville', Georgia, serif;
        font-size: 2.6rem;
        font-weight: 700;
        color: #fff;
        letter-spacing: -0.03em;
        line-height: 1;
        margin: 0 0 0.5rem 0;
    }
    .masthead-hero-sub {
        font-family: 'IBM Plex Sans', sans-serif;
        font-size: 0.85rem;
        font-weight: 300;
        color: rgba(255,255,255,0.5);
        line-height: 1.6;
        max-width: 680px;
        margin: 0;
    }

    /* ─────────────────────────────────────────────────────────
     * PANELS — the core layout unit. Every section lives inside
     * a panel. Panels have shadows, rounded corners, clear bg.
     * ───────────────────────────────────────────────────────── */
    .panel {
        background: var(--panel-bg);
        border-radius: var(--radius-lg);
        box-shadow: var(--shadow);
        padding: 1.6rem 1.8rem;
        margin-bottom: 1.25rem;
    }
    .panel-alt {
        background: var(--panel-bg-alt);
    }
    .panel-flush {
        padding: 0;
        overflow: hidden;
    }
    .panel-header {
        display: flex;
        align-items: center;
        justify-content: space-between;
        padding-bottom: 1rem;
        margin-bottom: 1rem;
        border-bottom: 1px solid var(--border);
    }
    .panel-title {
        font-family: 'IBM Plex Mono', monospace;
        font-size: 0.65rem;
        letter-spacing: 0.22em;
        text-transform: uppercase;
        color: var(--ink-light);
        font-weight: 500;
    }
    .panel-title-serif {
        font-family: 'Libre Baskerville', Georgia, serif;
        font-size: 1rem;
        font-weight: 700;
        color: var(--navy);
        letter-spacing: -0.01em;
    }

    /* ─────────────────────────────────────────────────────────
     * DISCLAIMER — subtle navy-light, not amber/orange
     * ───────────────────────────────────────────────────────── */
    .disclaimer-banner {
        display: flex;
        align-items: flex-start;
        gap: 0.8rem;
        background: var(--navy-light);
        border: 1px solid #c8d0e0;
        border-left: 3px solid var(--navy-mid);
        padding: 0.75rem 1rem;
        margin: 0 0 1.5rem 0;
        border-radius: 0 var(--radius-sm) var(--radius-sm) 0;
        font-size: 0.82rem;
        color: var(--navy-mid);
        line-height: 1.5;
    }
    .disclaimer-banner strong { color: var(--navy); font-weight: 600; }

    /* ─────────────────────────────────────────────────────────
     * UPLOAD ZONE
     * ───────────────────────────────────────────────────────── */
    .upload-hint {
        font-size: 0.83rem;
        color: var(--ink-mid);
        margin-top: 0.4rem;
        line-height: 1.55;
    }
    div[data-testid="stFileUploader"] section {
        background: var(--panel-bg) !important;
        border: 2px dashed var(--border-strong) !important;
        border-radius: var(--radius) !important;
        transition: border-color 0.2s, box-shadow 0.2s;
    }
    div[data-testid="stFileUploader"] section:hover {
        border-color: var(--gold) !important;
        box-shadow: 0 0 0 3px var(--gold-light) !important;
    }

    /* ─────────────────────────────────────────────────────────
     * OVERVIEW CARD — single HTML block, score + metrics grid
     * CSS grid ensures both columns share height automatically
     * ───────────────────────────────────────────────────────── */
    .overview-card {
        background: var(--panel-bg);
        border-radius: var(--radius-lg);
        box-shadow: var(--shadow);
        overflow: hidden;
        margin-bottom: 1.25rem;
    }
    /* Borrower strip — navy top bar */
    .overview-strip {
        background: var(--navy);
        padding: 0.85rem 1.5rem;
        display: flex;
        align-items: center;
        gap: 1.2rem;
        flex-wrap: wrap;
    }
    .borrower-strip-name {
        font-family: 'Libre Baskerville', Georgia, serif;
        font-size: 1.05rem;
        font-weight: 700;
        color: #fff;
        letter-spacing: -0.01em;
        flex: 1;
        min-width: 120px;
    }
    .borrower-strip-meta {
        font-family: 'IBM Plex Mono', monospace;
        font-size: 0.62rem;
        color: rgba(255,255,255,0.45);
        letter-spacing: 0.08em;
    }
    .strip-verdict {
        font-family: 'IBM Plex Mono', monospace;
        font-size: 0.65rem;
        letter-spacing: 0.14em;
        text-transform: uppercase;
        padding: 0.3rem 0.8rem;
        border-radius: 2px;
        font-weight: 500;
        border: 1px solid;
    }
    .strip-healthy { color: #6ddeaa; border-color: #6ddeaa; background: rgba(109,222,170,0.12); }
    .strip-review  { color: #f0b970; border-color: #f0b970; background: rgba(240,185,112,0.12); }
    .strip-flag    { color: #f08080; border-color: #f08080; background: rgba(240,128,128,0.12); }
    /* Body: score left, metric grid right — CSS grid */
    .overview-body {
        display: grid;
        grid-template-columns: 220px 1fr;
        /* DO NOT use align-items:stretch — let children control their own height */
        /* Instead give score-col a min-height so it is never shorter than metrics */
    }
    .score-col {
        padding: 1.8rem 1.5rem 1.8rem 1.8rem;
        border-right: 1px solid var(--border);
        display: flex;
        flex-direction: column;
        justify-content: space-between;
        /* Match height of metrics grid (2 rows × ~105px) */
        min-height: 210px;
    }
    .score-eyebrow {
        font-family: 'IBM Plex Mono', monospace;
        font-size: 0.6rem;
        letter-spacing: 0.24em;
        text-transform: uppercase;
        color: var(--ink-light);
        margin-bottom: 0.4rem;
    }
    .score-number-wrap { line-height: 1; }
    .score-number {
        font-family: 'Libre Baskerville', Georgia, serif;
        font-size: 6.5rem;
        font-weight: 700;
        line-height: 0.88;
        letter-spacing: -0.04em;
        color: var(--navy);
    }
    .score-number.healthy { color: var(--green); }
    .score-number.review  { color: var(--amber); }
    .score-number.flag    { color: var(--red);   }
    .score-denom {
        font-family: 'IBM Plex Mono', monospace;
        font-size: 0.85rem;
        color: var(--ink-light);
        margin-left: 0.2rem;
    }
    .verdict-pill {
        display: inline-flex;
        align-items: center;
        font-family: 'IBM Plex Mono', monospace;
        font-size: 0.7rem;
        letter-spacing: 0.14em;
        text-transform: uppercase;
        padding: 0.4rem 0.9rem;
        border-radius: 3px;
        font-weight: 500;
        margin-top: 0.8rem;
        margin-bottom: 0.6rem;
        width: fit-content;
        border: 1px solid;
    }
    .verdict-pill.healthy { color: var(--green); background: var(--green-light); border-color: var(--green); }
    .verdict-pill.review  { color: var(--amber); background: var(--amber-light); border-color: var(--amber); }
    .verdict-pill.flag    { color: var(--red);   background: var(--red-light);   border-color: var(--red);   }
    .score-meta {
        font-size: 0.8rem;
        color: var(--ink-mid);
        line-height: 1.6;
    }
    .score-meta strong { color: var(--ink); font-weight: 600; }

    /* Metric grid — right side of overview-body */
    .metrics-grid {
        display: grid;
        grid-template-columns: 1fr 1fr 1fr;
        gap: 0;
    }
    .metric-tile {
        padding: 1.1rem 1.2rem;
        border-right: 1px solid var(--border);
        border-bottom: 1px solid var(--border);
        position: relative;
        transition: background 0.15s;
        min-height: 0;
    }
    .metric-tile:hover { background: var(--panel-bg-alt); }
    .metric-tile:nth-child(3n) { border-right: none; }
    .metric-tile:nth-last-child(-n+3) { border-bottom: none; }
    .metric-tile-accent {
        position: absolute;
        top: 0; left: 0;
        width: 100%; height: 3px;
    }
    .metric-tile-label {
        font-family: 'IBM Plex Mono', monospace;
        font-size: 0.56rem;
        letter-spacing: 0.2em;
        text-transform: uppercase;
        color: var(--ink-light);
        margin-bottom: 0.4rem;
        padding-top: 0.2rem;
    }
    .metric-tile-value {
        font-family: 'Libre Baskerville', Georgia, serif;
        font-size: 1.4rem;
        font-weight: 700;
        color: var(--navy);
        line-height: 1.05;
        letter-spacing: -0.02em;
    }
    .metric-tile-hint {
        font-size: 0.72rem;
        color: var(--ink-light);
        margin-top: 0.25rem;
        line-height: 1.4;
    }

    /* ─────────────────────────────────────────────────────────
     * RISK FLAGS — label on own line, chips wrap below
     * ───────────────────────────────────────────────────────── */
    .flags-panel {
        background: var(--panel-bg);
        border-radius: var(--radius);
        box-shadow: var(--shadow-sm);
        padding: 0.9rem 1.4rem 1rem 1.4rem;
        margin-bottom: 1.25rem;
    }
    .flags-panel-label {
        font-family: 'IBM Plex Mono', monospace;
        font-size: 0.58rem;
        letter-spacing: 0.22em;
        text-transform: uppercase;
        color: var(--ink-light);
        margin-bottom: 0.6rem;
        display: block;   /* own line — never inline with chips */
    }
    .flags-chips-row {
        display: flex;
        flex-wrap: wrap;
        gap: 0.5rem;
    }
    .flag-chip {
        display: inline-flex;
        align-items: flex-start;
        gap: 0.5rem;
        padding: 0.5rem 0.85rem;
        border-radius: var(--radius-sm);
        font-size: 0.82rem;
        line-height: 1.45;
        border: 1px solid;
        font-family: 'IBM Plex Sans', sans-serif;
    }
    .flag-chip-dot {
        width: 6px; height: 6px;
        border-radius: 50%;
        flex-shrink: 0;
        margin-top: 0.35rem;
    }
    .flag-red   { color: var(--red);   background: var(--red-light);   border-color: #e4b0b5; }
    .flag-amber { color: var(--amber); background: var(--amber-light); border-color: #e4c090; }
    .flag-blue  { color: var(--blue);  background: var(--blue-light);  border-color: #b0c8e8; }
    .flag-green { color: var(--green); background: var(--green-light); border-color: #a0c8b8; }
    .flag-dot-red   { background: var(--red);   }
    .flag-dot-amber { background: var(--amber); }
    .flag-dot-blue  { background: var(--blue);  }
    .flag-dot-green { background: var(--green); }

    /* ─────────────────────────────────────────────────────────
     * DISCLAIMER — subtle navy-light, not amber
     * ───────────────────────────────────────────────────────── */
    .disclaimer-banner {
        display: flex;
        align-items: flex-start;
        gap: 0.8rem;
        background: var(--navy-light);
        border: 1px solid #c8d0e0;
        border-left: 3px solid var(--navy-mid);
        padding: 0.75rem 1rem;
        margin: 0 0 1.5rem 0;
        border-radius: 0 var(--radius-sm) var(--radius-sm) 0;
        font-size: 0.82rem;
        color: var(--navy-mid);
        line-height: 1.5;
    }
    .disclaimer-banner strong { color: var(--navy); font-weight: 600; }

    /* Score breakdown rows */
    .sb-row {
        display: grid;
        grid-template-columns: 170px 1fr 52px 62px;
        gap: 0.75rem;
        align-items: center;   /* center within row height */
        padding: 0.75rem 0.9rem;
        border-radius: var(--radius-sm);
        margin-bottom: 0.3rem;
        border: 1px solid transparent;
        transition: background 0.12s, border-color 0.12s;
    }
    .sb-row:hover {
        background: var(--panel-bg-alt);
        border-color: var(--border);
    }
    .sb-signal-name {
        font-family: 'IBM Plex Sans', sans-serif;
        font-size: 0.86rem;
        font-weight: 500;
        color: var(--ink);
        line-height: 1.3;
    }
    .sb-score-wrap { display: flex; align-items: center; gap: 0.55rem; }
    .sb-score-track {
        flex: 1;
        height: 5px;
        background: var(--border);
        border-radius: 3px;
        overflow: hidden;
        min-width: 40px;
    }
    .sb-score-fill {
        height: 100%;
        border-radius: 3px;
        transition: width 0.5s cubic-bezier(.4,0,.2,1);
    }
    .sb-score-num {
        font-family: 'Libre Baskerville', Georgia, serif;
        font-size: 1rem;
        font-weight: 700;
        min-width: 26px;
        text-align: right;
        flex-shrink: 0;
    }
    .sb-weight-badge {
        font-family: 'IBM Plex Mono', monospace;
        font-size: 0.63rem;
        padding: 0.15rem 0.4rem;
        background: var(--navy-light);
        border-radius: 2px;
        color: var(--navy-mid);
        white-space: nowrap;
        text-align: center;
    }
    .sb-contrib {
        font-family: 'Libre Baskerville', Georgia, serif;
        font-size: 0.92rem;
        font-weight: 700;
        color: var(--navy);
        text-align: right;
        white-space: nowrap;
    }
    .sb-contrib-unit {
        font-family: 'IBM Plex Mono', monospace;
        font-size: 0.58rem;
        color: var(--ink-light);
    }
    .sb-explanation {
        grid-column: 1 / -1;
        padding: 0.2rem 0.1rem 0 0.1rem;
        font-size: 0.78rem;
        color: var(--ink-mid);
        line-height: 1.5;
        font-style: italic;
        display: none;
    }
    .sb-row:hover .sb-explanation { display: block; }
    .sb-header-row {
        display: grid;
        grid-template-columns: 170px 1fr 52px 62px;
        gap: 0.75rem;
        padding: 0 0.9rem 0.5rem 0.9rem;
        border-bottom: 1.5px solid var(--navy);
        margin-bottom: 0.4rem;
        font-family: 'IBM Plex Mono', monospace;
        font-size: 0.57rem;
        letter-spacing: 0.2em;
        text-transform: uppercase;
        color: var(--ink-light);
    }
    .sb-total-row {
        display: flex;
        justify-content: space-between;
        align-items: baseline;
        padding: 0.8rem 0.9rem;
        border-top: 1.5px solid var(--navy);
        margin-top: 0.3rem;
        background: var(--navy-light);
        border-radius: 0 0 var(--radius-sm) var(--radius-sm);
    }
    .sb-total-label {
        font-family: 'IBM Plex Mono', monospace;
        font-size: 0.62rem;
        letter-spacing: 0.2em;
        text-transform: uppercase;
        color: var(--navy-mid);
    }
    .sb-total-value {
        font-family: 'Libre Baskerville', Georgia, serif;
        font-size: 1.7rem;
        font-weight: 700;
        color: var(--navy);
        letter-spacing: -0.02em;
    }
    .sb-total-unit {
        font-family: 'IBM Plex Mono', monospace;
        font-size: 0.75rem;
        color: var(--ink-light);
    }

    /* ─────────────────────────────────────────────────────────
     * SECTION DIVIDERS — lighter than the panel-based sections
     * ───────────────────────────────────────────────────────── */
    .section-header {
        display: flex;
        align-items: center;
        gap: 1rem;
        margin: 2rem 0 0.9rem 0;
        padding-bottom: 0.6rem;
        border-bottom: 1px solid var(--border);
    }
    .section-num {
        font-family: 'IBM Plex Mono', monospace;
        font-size: 0.58rem;
        letter-spacing: 0.22em;
        text-transform: uppercase;
        color: var(--gold);
    }
    .section-label {
        font-family: 'IBM Plex Mono', monospace;
        font-size: 0.65rem;
        letter-spacing: 0.22em;
        text-transform: uppercase;
        color: var(--ink-light);
        flex: 1;
    }

    /* ─────────────────────────────────────────────────────────
     * NARRATIVE / CREDIT MEMO
     * ───────────────────────────────────────────────────────── */
    .narrative-wrap {
        background: var(--panel-bg);
        border: 1px solid var(--border);
        border-radius: var(--radius);
        padding: 1.5rem 1.8rem;
        font-size: 0.9rem;
        line-height: 1.7;
        color: var(--ink);
    }
    .narrative-wrap h2 {
        font-size: 1.2rem !important;
        margin-top: 0 !important;
        color: var(--navy) !important;
    }
    .narrative-wrap h3 {
        font-size: 0.9rem !important;
        font-weight: 700 !important;
        margin-top: 1rem !important;
        margin-bottom: 0.2rem !important;
        color: var(--gold) !important;
        text-transform: uppercase;
        letter-spacing: 0.08em;
        font-family: 'IBM Plex Mono', monospace !important;
    }
    .narrative-wrap em { color: var(--ink-mid); }

    /* ─────────────────────────────────────────────────────────
     * ACCORDION HEADERS (batch mode)
     * ───────────────────────────────────────────────────────── */
    .acc-header {
        background: var(--panel-bg);
        border: 1px solid var(--border);
        border-radius: var(--radius);
        padding: 1rem 1.3rem 0.85rem 1.3rem;
        margin-bottom: 0;
        box-shadow: var(--shadow-sm);
        transition: box-shadow 0.15s, border-color 0.15s;
    }
    .acc-header:hover {
        border-color: var(--border-strong);
        box-shadow: var(--shadow);
    }
    .acc-header-top {
        display: flex;
        align-items: baseline;
        gap: 0.7rem;
        flex-wrap: wrap;
        margin-bottom: 0.55rem;
    }
    .acc-score {
        font-family: 'Libre Baskerville', Georgia, serif;
        font-size: 2.4rem;
        font-weight: 700;
        line-height: 1;
        letter-spacing: -0.03em;
        flex-shrink: 0;
    }
    .acc-score-unit {
        font-family: 'IBM Plex Mono', monospace;
        font-size: 0.65rem;
        color: var(--ink-light);
        letter-spacing: 0.04em;
        margin-left: 0.1rem;
    }
    .acc-verdict-pill {
        font-family: 'IBM Plex Mono', monospace;
        font-size: 0.62rem;
        letter-spacing: 0.14em;
        text-transform: uppercase;
        padding: 0.25rem 0.65rem;
        border-radius: 2px;
        border: 1px solid;
        flex-shrink: 0;
        align-self: center;
        font-weight: 500;
    }
    .acc-name {
        font-family: 'Libre Baskerville', Georgia, serif;
        font-size: 1.2rem;
        font-weight: 700;
        color: var(--navy);
        line-height: 1.1;
        flex-shrink: 0;
    }
    .acc-filename {
        font-family: 'IBM Plex Mono', monospace;
        font-size: 0.6rem;
        color: var(--ink-light);
        margin-left: auto;
        white-space: nowrap;
    }
    .acc-stats-row {
        display: flex;
        align-items: center;
        gap: 1.5rem;
        flex-wrap: wrap;
    }
    .acc-stat { display: flex; flex-direction: column; flex-shrink: 0; }
    .acc-stat-wide { flex: 1; min-width: 0; }
    .acc-stat-label {
        font-family: 'IBM Plex Mono', monospace;
        font-size: 0.55rem;
        letter-spacing: 0.2em;
        text-transform: uppercase;
        color: var(--ink-light);
        margin-bottom: 0.1rem;
    }
    .acc-stat-val {
        font-family: 'IBM Plex Mono', monospace;
        font-size: 0.82rem;
        font-weight: 500;
        color: var(--ink);
    }
    .acc-flag-chip {
        display: inline-block;
        font-family: 'IBM Plex Sans', sans-serif;
        font-size: 0.72rem;
        padding: 0.18rem 0.5rem;
        border: 1px solid;
        border-radius: 2px;
        margin-right: 0.3rem;
        margin-bottom: 0.2rem;
        white-space: nowrap;
        overflow: hidden;
        text-overflow: ellipsis;
        max-width: 340px;
    }
    .acc-error { border-left: 4px solid var(--red) !important; background: var(--red-light) !important; }
    .acc-error-msg { font-family: 'IBM Plex Mono', monospace; font-size: 0.75rem; color: var(--red); margin-top: 0.25rem; }
    .acc-body {
        background: var(--page-bg);
        border: 1px solid var(--border);
        border-top: none;
        border-radius: 0 0 var(--radius) var(--radius);
        padding: 1.5rem 1rem 1rem 1rem;
        margin-bottom: 1rem;
    }

    /* ─────────────────────────────────────────────────────────
     * BATCH SUMMARY BAR — centred stats
     * ───────────────────────────────────────────────────────── */
    .batch-summary {
        background: var(--navy);
        border-radius: var(--radius);
        padding: 1.1rem 2rem;
        display: flex;
        align-items: center;
        justify-content: center;
        gap: 2.5rem;
        margin-bottom: 1.25rem;
        box-shadow: var(--shadow-sm);
        flex-wrap: wrap;
    }
    .batch-summary-stat {
        display: flex;
        flex-direction: column;
        align-items: center;
        text-align: center;
    }
    .batch-summary-label {
        font-family: 'IBM Plex Mono', monospace;
        font-size: 0.55rem;
        letter-spacing: 0.2em;
        text-transform: uppercase;
        color: rgba(255,255,255,0.4);
        margin-bottom: 0.2rem;
    }
    .batch-summary-value {
        font-family: 'Libre Baskerville', Georgia, serif;
        font-size: 1.55rem;
        font-weight: 700;
        color: #fff;
        line-height: 1;
        letter-spacing: -0.02em;
    }
    .batch-summary-value.green { color: #6ddeaa; }
    .batch-summary-value.amber { color: #f0c060; }
    .batch-summary-value.red   { color: #f08080; }
    .batch-summary-divider {
        width: 1px;
        height: 38px;
        background: rgba(255,255,255,0.12);
        flex-shrink: 0;
    }

    /* ─────────────────────────────────────────────────────────
     * BUTTON BOTTOM ALIGN — for controls rows
     * Using padding-top to match approximate label height.
     * Streamlit adds ~28px label + 4px gap = ~32px above widgets.
     * ───────────────────────────────────────────────────────── */
    .btn-bottom-align {
        padding-top: 1.85rem;
    }
    .btn-bottom-align div[data-testid="stButton"] button,
    .btn-bottom-align div[data-testid="stDownloadButton"] button {
        width: 100%;
    }

    /* ─────────────────────────────────────────────────────────
     * COMPARATIVE CREDIT ASSESSMENT — distinct tinted backgrounds
     * ───────────────────────────────────────────────────────── */
    .cca-item {
        border-left: 4px solid var(--border-strong);
        padding: 0.85rem 1.1rem;
        margin-bottom: 0.5rem;
        border-radius: 0 var(--radius-sm) var(--radius-sm) 0;
        background: var(--panel-bg-alt);
    }
    .cca-positive {
        border-left-color: var(--green);
        background: #edf7f2;    /* clean green tint */
    }
    .cca-warning {
        border-left-color: var(--amber);
        background: #fef6e8;    /* clean amber tint */
    }
    .cca-neutral {
        border-left-color: var(--navy-mid);
        background: var(--navy-light);
    }
    .cca-tag {
        font-family: 'IBM Plex Mono', monospace;
        font-size: 0.58rem;
        letter-spacing: 0.2em;
        text-transform: uppercase;
        color: var(--ink-light);
        margin-bottom: 0.3rem;
        display: block;
    }
    .cca-text { font-size: 0.88rem; line-height: 1.58; color: var(--ink); }
    .cca-text strong { color: var(--navy); font-weight: 600; }

    /* ─────────────────────────────────────────────────────────
     * COMPARISON COMPONENTS
     * ───────────────────────────────────────────────────────── */
    .compare-empty {
        background: var(--panel-bg);
        border: 1px dashed var(--border-strong);
        border-radius: var(--radius);
        padding: 1.2rem 1.4rem;
        color: var(--ink-light);
        font-size: 0.87rem;
        font-style: italic;
        text-align: center;
    }
    .compare-block-label {
        font-family: 'IBM Plex Mono', monospace;
        font-size: 0.6rem;
        letter-spacing: 0.22em;
        text-transform: uppercase;
        color: var(--ink-light);
        margin: 0.2rem 0 0.7rem 0;
    }
    .compare-divider { border-top: 1px solid var(--border); margin: 1.4rem 0 1rem 0; }
    .compare-chart-title {
        font-family: 'Libre Baskerville', Georgia, serif;
        font-size: 0.95rem;
        font-weight: 700;
        color: var(--navy);
        margin: 0 0 0.3rem 0;
    }
    .compare-matrix {
        width: 100%;
        border-collapse: separate;
        border-spacing: 0;
        margin-bottom: 0.5rem;
        font-family: 'IBM Plex Sans', sans-serif;
        border-radius: var(--radius-sm);
        overflow: hidden;
    }
    .compare-matrix thead th {
        text-align: left;
        padding: 0.6rem 0.9rem;
        border-bottom: 2px solid var(--navy);
        background: var(--navy-light);
    }
    .compare-matrix .cm-metric-head {
        font-family: 'IBM Plex Mono', monospace;
        font-size: 0.62rem;
        letter-spacing: 0.18em;
        text-transform: uppercase;
        color: var(--ink-light);
        font-weight: 500;
        width: 28%;
    }
    .compare-matrix .cm-borrower-head {
        font-family: 'Libre Baskerville', Georgia, serif;
        font-size: 0.95rem;
        font-weight: 700;
        color: var(--navy);
    }
    .compare-matrix tbody tr { border-bottom: 1px solid var(--border); }
    .compare-matrix tbody tr:nth-child(even) { background: var(--panel-bg-alt); }
    .compare-matrix tbody tr:hover { background: var(--navy-light); }
    .compare-matrix .cm-metric-label {
        padding: 0.65rem 0.9rem;
        font-family: 'IBM Plex Mono', monospace;
        font-size: 0.75rem;
        color: var(--ink-mid);
        font-weight: 500;
        letter-spacing: 0.03em;
    }
    .compare-matrix .cm-cell {
        padding: 0.65rem 0.9rem;
        font-family: 'Libre Baskerville', Georgia, serif;
        font-size: 1rem;
        font-weight: 700;
        color: var(--navy);
    }
    .compare-matrix .cm-best  { color: var(--green); }
    .compare-matrix .cm-mid   { color: var(--amber); }
    .compare-matrix .cm-worst { color: var(--red);   }

    /* ─────────────────────────────────────────────────────────
     * STREAMLIT WIDGET OVERRIDES
     * ───────────────────────────────────────────────────────── */
    /* Primary buttons */
    div[data-testid="stButton"] button[kind="primary"],
    div[data-testid="stDownloadButton"] button[kind="primary"] {
        background: var(--navy) !important;
        border-color: var(--navy) !important;
        color: #fff !important;
        font-family: 'IBM Plex Mono', monospace !important;
        font-size: 0.73rem !important;
        font-weight: 500 !important;
        letter-spacing: 0.1em;
        text-transform: uppercase;
        padding: 0.5rem 1.2rem !important;
        border-radius: var(--radius-sm) !important;
        transition: background 0.15s, box-shadow 0.15s !important;
        box-shadow: var(--shadow-sm) !important;
    }
    div[data-testid="stButton"] button[kind="primary"]:hover,
    div[data-testid="stDownloadButton"] button[kind="primary"]:hover {
        background: var(--navy-mid) !important;
        border-color: var(--navy-mid) !important;
        box-shadow: var(--shadow) !important;
    }
    /* Secondary buttons */
    div[data-testid="stButton"] button[kind="secondary"] {
        font-family: 'IBM Plex Mono', monospace !important;
        font-size: 0.68rem !important;
        letter-spacing: 0.1em;
        text-transform: uppercase;
        background: var(--panel-bg) !important;
        border: 1px solid var(--border-strong) !important;
        color: var(--ink-mid) !important;
        border-radius: var(--radius-sm) !important;
    }
    div[data-testid="stButton"] button[kind="secondary"]:hover {
        border-color: var(--navy) !important;
        color: var(--navy) !important;
        background: var(--navy-light) !important;
    }
    /* Chevron toggle */
    div[data-testid="stButton"] button[key^="toggle_"] {
        background: var(--panel-bg) !important;
        border: 1px solid var(--border) !important;
        color: var(--ink-light) !important;
        font-size: 0.7rem !important;
        padding: 0.3rem 0.55rem !important;
        min-height: unset !important;
        border-radius: var(--radius-sm) !important;
        transition: border-color 0.15s, color 0.15s !important;
    }
    div[data-testid="stButton"] button[key^="toggle_"]:hover {
        color: var(--navy) !important;
        border-color: var(--navy) !important;
        background: var(--navy-light) !important;
    }
    /* Selects */
    div[data-baseweb="select"] > div {
        border-color: var(--border-strong) !important;
        background: var(--panel-bg) !important;
        border-radius: var(--radius-sm) !important;
    }
    div[data-baseweb="select"] > div:focus-within {
        border-color: var(--navy) !important;
        box-shadow: 0 0 0 2px var(--navy-light) !important;
    }
    div[data-baseweb="popover"] div[data-baseweb="menu"] {
        background: var(--panel-bg) !important;
        border: 1px solid var(--border-strong) !important;
        border-radius: var(--radius-sm) !important;
        box-shadow: var(--shadow-lg) !important;
    }
    div[data-baseweb="select"] [data-highlighted],
    div[data-baseweb="select"] [data-baseweb="option"]:hover {
        background: var(--navy-light) !important;
        color: var(--navy) !important;
    }
    div[data-baseweb="tag"] {
        background: var(--navy) !important;
        border-color: var(--navy) !important;
        border-radius: 2px !important;
        outline: none !important;
    }
    div[data-baseweb="tag"] span {
        color: #fff !important;
        font-family: 'IBM Plex Mono', monospace !important;
        font-size: 0.67rem !important;
    }
    div[data-baseweb="tag"] [role="button"],
    div[data-baseweb="tag"] svg {
        color: rgba(255,255,255,0.65) !important;
        fill: rgba(255,255,255,0.65) !important;
    }
    div[data-baseweb="tag"]:focus,
    div[data-baseweb="tag"]:hover {
        background: var(--navy-mid) !important;
        border-color: var(--navy-mid) !important;
        box-shadow: none !important;
        outline: none !important;
    }
    /* Dataframe */
    .stDataFrame {
        border: 1px solid var(--border) !important;
        border-radius: var(--radius) !important;
        overflow: hidden;
        box-shadow: var(--shadow-sm) !important;
    }
    /* Alerts */
    div[data-testid="stAlert"] {
        background: var(--panel-bg) !important;
        border: 1px solid var(--border) !important;
        border-radius: var(--radius-sm) !important;
    }
    /* Expander */
    div[data-testid="stExpander"] {
        border: 1px solid var(--border) !important;
        border-radius: var(--radius-sm) !important;
        background: var(--panel-bg) !important;
        box-shadow: var(--shadow-sm) !important;
    }
    div[data-testid="stExpander"] summary {
        font-family: 'IBM Plex Mono', monospace !important;
        font-size: 0.72rem !important;
        color: var(--ink-mid) !important;
        letter-spacing: 0.06em;
    }
    div[data-testid="stExpander"] summary svg { color: var(--ink-light) !important; }
    .stCaption { color: var(--ink-light) !important; font-size: 0.78rem !important; }
    div[data-testid="stProgress"] > div > div { background: var(--gold) !important; }
    div[data-testid="stFileUploader"] label { color: var(--ink-mid) !important; }
    ::-webkit-scrollbar { width: 5px; height: 5px; }
    ::-webkit-scrollbar-track { background: var(--page-bg); }
    ::-webkit-scrollbar-thumb { background: var(--border-strong); border-radius: 3px; }
    ::-webkit-scrollbar-thumb:hover { background: var(--navy); }
</style>
"""

st.markdown(CUSTOM_CSS, unsafe_allow_html=True)


# ==============================================================================
# Helpers
# ==============================================================================

def fmt_inr(amount: float) -> str:
    """₹1,23,456 (Indian grouping)."""
    if amount is None:
        return "—"
    sign = "-" if amount < 0 else ""
    amount = abs(amount)
    whole = int(round(amount))
    s = str(whole)
    if len(s) <= 3:
        return f"{sign}₹{s}"
    last3 = s[-3:]
    rest = s[:-3]
    groups = []
    while len(rest) > 2:
        groups.insert(0, rest[-2:])
        rest = rest[:-2]
    if rest:
        groups.insert(0, rest)
    return f"{sign}₹{','.join(groups)},{last3}"


def fmt_inr_compact(amount: float) -> str:
    """Compact Indian-format for chart labels: ₹95K, ₹1.5L, ₹2.3Cr.
    Keeps charts readable when numbers would otherwise crowd the bars."""
    if amount is None or amount == 0:
        return "₹0"
    sign = "-" if amount < 0 else ""
    a = abs(amount)
    if a >= 1_00_00_000:           # >= 1 crore
        return f"{sign}₹{a / 1_00_00_000:.1f}Cr"
    if a >= 1_00_000:              # >= 1 lakh
        return f"{sign}₹{a / 1_00_000:.1f}L"
    if a >= 1_000:                 # >= 1 thousand
        return f"{sign}₹{a / 1_000:.0f}K"
    return f"{sign}₹{int(round(a))}"


def fmt_month(ym: str) -> str:
    """'2025-03' -> 'Mar 2025'"""
    try:
        return datetime.strptime(ym, "%Y-%m").strftime("%b %Y")
    except ValueError:
        return ym


def masthead() -> None:
    st.markdown(
        """
        <div class="masthead">
            <div class="masthead-inner">
                <div class="masthead-logo-block">
                    <span class="masthead-logo">BankLens</span>
                </div>
                <div class="masthead-divider"></div>
                <span class="masthead-tagline">Bank Statement Cash-Flow Analysis</span>
                <div class="masthead-spacer"></div>
                <div class="masthead-chips">
                    <span class="masthead-chip lit">SBI</span>
                    <span class="masthead-chip lit">HDFC</span>
                    <span class="masthead-chip lit">ICICI</span>
                    <span class="masthead-chip lit">Axis</span>
                    <span class="masthead-chip">Rule-based · v7</span>
                </div>
            </div>
            <div class="masthead-hero">
                <div class="masthead-hero-title">BankLens</div>
                <div class="masthead-hero-sub">Upload a digital bank statement to get a transparent, rule-based read on income stability, repayment capacity, and payment behaviour. Supports SBI, HDFC, ICICI and Axis. No data leaves your machine.</div>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def section(label: str) -> None:
    parts = label.split("·", 1)
    num_html = f'<span class="section-num">{parts[0].strip()}</span>' if len(parts) > 1 else ''
    lbl_text = parts[1].strip() if len(parts) > 1 else label
    st.markdown(
        f'<div class="section-header">{num_html}'
        f'<span class="section-label">{lbl_text}</span></div>',
        unsafe_allow_html=True,
    )


# ==============================================================================
# Pipeline runner (cached on the uploaded file bytes)
# ==============================================================================

# Map bank ID → parser module. New banks: just register here.
_PARSER_REGISTRY = {
    "sbi":   sbi_parser,
    "hdfc":  hdfc_parser,
    "icici": icici_parser,
    "axis":  axis_parser,
}


_BANK_LABELS = {
    "sbi":   "SBI",
    "hdfc":  "HDFC",
    "icici": "ICICI",
    "axis":  "Axis",
}


@st.cache_data(show_spinner=False)
def run_pipeline(file_bytes: bytes) -> dict:
    """Run the full extraction → scoring pipeline on raw PDF bytes."""
    import io as _io

    text = extract_text(_io.BytesIO(file_bytes))

    # Bank auto-detection
    bank = detect_bank(text)

    if bank in _PARSER_REGISTRY:
        transactions = _PARSER_REGISTRY[bank].parse(text)
        bank_label   = _BANK_LABELS[bank]
    else:
        # Fallback: try all parsers in priority order, keep the one with most rows
        bank_label = "Unknown"
        transactions = None
        for trial_id, parser_mod in _PARSER_REGISTRY.items():
            try:
                df = parser_mod.parse(text)
                if not df.empty and (transactions is None or len(df) > len(transactions)):
                    transactions = df
                    bank_label = _BANK_LABELS[trial_id] + " (auto)"
            except Exception:
                continue
        if transactions is None or transactions.empty:
            raise ValueError(
                "No transactions could be parsed. "
                f"BankLens supports {', '.join(_BANK_LABELS.values())} digital "
                f"statements. Please ensure the PDF is a digital "
                "(non-scanned) bank statement."
            )

    if transactions.empty:
        raise ValueError(
            f"No transactions could be extracted from this {bank_label} "
            "statement. The format may have changed or the PDF may be a scan."
        )

    metrics = compute_metrics(transactions)
    score_result = compute_score(metrics, len(transactions))
    insights = generate_insights(metrics)

    months = sorted(transactions["month_year"].unique().tolist())
    period = (
        f"{fmt_month(months[0])} to {fmt_month(months[-1])}" if months else "—"
    )
    return {
        "transactions": transactions,
        "metrics": metrics,
        "score_result": score_result,
        "insights": insights,
        "statement_period": period,
        "months": months,
        "bank": bank_label,
        "raw_text": text,          # used by name extractor
    }


# ==============================================================================
# UI sections
# ==============================================================================

def render_overview_panel(
    score_result: dict,
    metrics: dict,
    statement_period: str,
    borrower_label: str,
) -> None:
    """
    Unified overview panel rendered as a single HTML block.
    Score column and metric grid are a CSS grid — both children
    stretch to the same height automatically.
    """
    verdict       = score_result["verdict"]
    verdict_lower = verdict.lower()
    score         = score_result["final_score"]
    conf          = score_result["confidence"]
    conf_label    = score_result["confidence_label"]

    foir_val     = (metrics["foir"] or 0) * 100
    foir_display = f"{foir_val:.1f}%" if metrics["foir"] else "N/A"
    foir_color   = (
        "var(--red)"   if foir_val > 50 else
        "var(--amber)" if foir_val > 35 else
        "var(--green)"
    )
    bounce_val   = metrics["total_bounces"]
    bounce_color = "var(--red)" if bounce_val > 0 else "var(--green)"
    nz           = metrics["months_near_zero"]
    nz_color     = "var(--red)" if nz > 0 else "var(--navy)"
    nz_accent    = "var(--red)" if nz > 0 else "var(--border-strong)"

    tiles_data = [
        ("Avg. Monthly Income",
         fmt_inr(metrics["avg_monthly_income"]),
         f"{metrics['months_with_salary']}/{metrics['months_total']} months with salary",
         "var(--green)", "var(--navy)"),
        ("Avg. Monthly Obligations",
         fmt_inr(metrics["avg_monthly_obligations"]),
         "EMI + loan repayments",
         "var(--amber)", "var(--navy)"),
        ("FOIR",
         foir_display,
         "Fixed obligations ÷ income",
         foir_color, foir_color),
        ("Avg. Month-End Balance",
         fmt_inr(metrics["avg_month_end_balance"]),
         f"Min: {fmt_inr(metrics['min_month_end_balance'])}",
         "var(--blue)", "var(--navy)"),
        ("Bounce Events",
         str(bounce_val),
         "Returns / dishonours in period",
         bounce_color, bounce_color),
        ("Near-Zero Months",
         str(nz),
         "End-balance below 10% of income",
         nz_accent, nz_color),
    ]

    tiles_html = ""
    for label, val, hint, accent, vcolor in tiles_data:
        tiles_html += f"""
        <div class="metric-tile">
            <div class="metric-tile-accent" style="background:{accent};"></div>
            <div class="metric-tile-label">{label}</div>
            <div class="metric-tile-value" style="color:{vcolor};">{val}</div>
            <div class="metric-tile-hint">{hint}</div>
        </div>"""

    st.markdown(
        f"""
        <div class="overview-card">
            <div class="overview-strip">
                <span class="borrower-strip-name">{esc(borrower_label)}</span>
                <span class="borrower-strip-meta">{esc(statement_period)}</span>
                <span class="strip-verdict strip-{verdict_lower}">{verdict}</span>
            </div>
            <div class="overview-body">
                <div class="score-col">
                    <div>
                        <div class="score-eyebrow">Cash-Flow Health</div>
                        <div class="score-number-wrap">
                            <span class="score-number {verdict_lower}">{score}</span><span class="score-denom">&thinsp;/ 100</span>
                        </div>
                        <div class="verdict-pill {verdict_lower}">{verdict}</div>
                    </div>
                    <div class="score-meta">
                        Confidence &nbsp;<strong>{conf}%</strong>
                        &nbsp;·&nbsp; {conf_label}
                    </div>
                </div>
                <div class="metrics-grid">
                    {tiles_html}
                </div>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )


# Keep the old functions as thin wrappers (used by expander body which calls them separately)
def render_score_hero(score_result: dict, statement_period: str) -> None:
    """Legacy — use render_overview_panel for new layout."""
    verdict = score_result["verdict"]
    verdict_lower = verdict.lower()
    score = score_result["final_score"]
    score_color = {"Healthy": "var(--green)", "Review": "var(--amber)", "Flag": "var(--red)"}.get(verdict, "var(--navy)")
    conf = score_result["confidence"]
    st.markdown(
        f"""<div class="panel" style="border-left:4px solid {score_color};">
            <div class="score-eyebrow">Cash-Flow Health Score</div>
            <div>
                <span class="score-number {verdict_lower}">{score}</span>
                <span class="score-denom">&thinsp;/ 100</span>
            </div>
            <span class="verdict-pill {verdict_lower}">{verdict}</span>
            <div class="score-meta" style="margin-top:0.5rem;">
                Confidence <strong>{conf}%</strong>
                &nbsp;·&nbsp; {score_result['confidence_label']}
                &nbsp;·&nbsp; {statement_period}
            </div>
        </div>""",
        unsafe_allow_html=True,
    )


def render_metric_cards(metrics: dict) -> None:
    """Legacy — use render_overview_panel for new layout."""
    foir_val = (metrics["foir"] or 0) * 100
    foir_display = f"{foir_val:.1f}%" if metrics["foir"] else "N/A"
    foir_color = "var(--red)" if foir_val > 50 else "var(--amber)" if foir_val > 35 else "var(--green)"
    bounce_val = metrics["total_bounces"]
    bounce_color = "var(--red)" if bounce_val > 0 else "var(--green)"
    nz = metrics["months_near_zero"]
    tiles = [
        ("Avg. Income",       fmt_inr(metrics["avg_monthly_income"]),       "var(--green)", "var(--navy)"),
        ("Obligations",       fmt_inr(metrics["avg_monthly_obligations"]),  "var(--amber)", "var(--navy)"),
        ("FOIR",              foir_display,                                  foir_color,     foir_color),
        ("Month-End Balance", fmt_inr(metrics["avg_month_end_balance"]),    "var(--blue)",  "var(--navy)"),
        ("Bounces",           str(bounce_val),                               bounce_color,   bounce_color),
        ("Near-Zero Months",  str(nz), "var(--red)" if nz > 0 else "var(--border-strong)", "var(--navy)"),
    ]
    cols = st.columns(3)
    for i, (lbl, val, accent, vc) in enumerate(tiles):
        with cols[i % 3]:
            st.markdown(
                f"""<div class="panel" style="padding:1rem 1.2rem;margin-bottom:0.5rem;border-top:3px solid {accent};">
                    <div class="metric-tile-label">{lbl}</div>
                    <div class="metric-tile-value" style="color:{vc};">{val}</div>
                </div>""",
                unsafe_allow_html=True,
            )


def render_score_breakdown(score_result: dict) -> None:
    breakdown = score_result["signal_breakdown"]

    def score_tone(score: int) -> str:
        if score >= 80: return "var(--green)"
        if score >= 50: return "var(--gold)"
        if score >= 25: return "var(--amber)"
        return "var(--red)"

    # Header row
    st.markdown(
        """<div class="sb-header-row">
            <div>Signal</div>
            <div>Score</div>
            <div style="text-align:right">Wt.</div>
            <div style="text-align:right">Contrib.</div>
        </div>""",
        unsafe_allow_html=True,
    )

    for s in breakdown:
        score = s["score_0_100"]
        weight_pct = int(round(s["weight"] * 100))
        contrib = s["weighted_contribution"]
        bar_color = score_tone(score)
        st.markdown(
            f"""<div class="sb-row">
                <div class="sb-signal-name">{s['signal']}</div>
                <div class="sb-score-wrap">
                    <div class="sb-score-track">
                        <div class="sb-score-fill" style="width:{score}%;background:{bar_color};"></div>
                    </div>
                    <div class="sb-score-num" style="color:{bar_color};">{score}</div>
                </div>
                <div style="text-align:right"><span class="sb-weight-badge">{weight_pct}%</span></div>
                <div class="sb-contrib" style="text-align:right">{contrib:.1f}<span class="sb-contrib-unit">pt</span></div>
                <div class="sb-explanation">{s['explanation']}</div>
            </div>""",
            unsafe_allow_html=True,
        )

    total = score_result["final_score"]
    st.markdown(
        f"""<div class="sb-total-row">
            <div class="sb-total-label">Total cash-flow health score</div>
            <div class="sb-total-value">{total}<span class="sb-total-unit"> / 100</span></div>
        </div>""",
        unsafe_allow_html=True,
    )


def render_insights(insights: list[dict]) -> None:
    if not insights:
        st.markdown(
            "<div class='flags-panel'>"
            "<div class='flags-panel-label'>Risk Flags</div>"
            "<div class='flags-chips-row'>"
            "<span style='font-size:0.82rem;color:var(--ink-light);font-style:italic;'>"
            "No significant risk flags detected.</span>"
            "</div></div>",
            unsafe_allow_html=True,
        )
        return

    sev_map = {
        "red":   ("flag-red",   "flag-dot-red"),
        "amber": ("flag-amber", "flag-dot-amber"),
        "blue":  ("flag-blue",  "flag-dot-blue"),
        "green": ("flag-green", "flag-dot-green"),
    }
    chips_html = ""
    for ins in insights:
        sev = ins.get("severity", "blue")
        chip_cls, dot_cls = sev_map.get(sev, sev_map["blue"])
        chips_html += (
            f'<div class="flag-chip {chip_cls}">'
            f'<span class="flag-chip-dot {dot_cls}"></span>'
            f'{esc(ins["text"])}'
            f'</div>'
        )

    st.markdown(
        f'<div class="flags-panel">'
        f'<div class="flags-panel-label">Risk Flags</div>'
        f'<div class="flags-chips-row">{chips_html}</div>'
        f'</div>',
        unsafe_allow_html=True,
    )


def render_monthly_cashflow(metrics: dict, months: list[str]) -> None:
    credits = [metrics["monthly_credits"].get(m, 0) for m in months]
    debits = [metrics["monthly_debits"].get(m, 0) for m in months]
    balances = [metrics["monthly_end_balance"].get(m, 0) for m in months]
    labels = [fmt_month(m) for m in months]

    # Pre-compute compact data labels
    credit_labels  = [fmt_inr_compact(v) for v in credits]
    debit_labels   = [fmt_inr_compact(v) for v in debits]
    balance_labels = [fmt_inr_compact(v) for v in balances]

    fig = go.Figure()
    fig.add_trace(
        go.Bar(
            name="Credits",
            x=labels,
            y=credits,
            marker_color="#2a7a52",
            text=credit_labels,
            textposition="outside",
            textfont=dict(family="IBM Plex Mono", size=10, color="#2a7a52"),
            cliponaxis=False,
            hovertemplate="%{x}<br>Credits: ₹%{y:,.0f}<extra></extra>",
        )
    )
    fig.add_trace(
        go.Bar(
            name="Debits",
            x=labels,
            y=debits,
            marker_color="#c03040",
            text=debit_labels,
            textposition="outside",
            textfont=dict(family="IBM Plex Mono", size=10, color="#c03040"),
            cliponaxis=False,
            hovertemplate="%{x}<br>Debits: ₹%{y:,.0f}<extra></extra>",
        )
    )
    fig.add_trace(
        go.Scatter(
            name="End balance",
            x=labels,
            y=balances,
            mode="lines+markers+text",
            line=dict(color="#b8922a", width=2),
            marker=dict(size=8, color="#b8922a",
                        line=dict(color="#fefcf8", width=2)),
            text=balance_labels,
            textposition="top center",
            textfont=dict(family="IBM Plex Mono", size=10, color="#b8922a"),
            yaxis="y2",
            hovertemplate="%{x}<br>End balance: ₹%{y:,.0f}<extra></extra>",
            cliponaxis=False,
        )
    )
    fig.update_layout(
        barmode="group",
        height=400,
        margin=dict(l=10, r=10, t=36, b=10),
        legend=dict(
            orientation="h", y=1.1, x=0,
            bgcolor="rgba(0,0,0,0)",
            font=dict(color="#8a9ab5", size=11),
        ),
        yaxis=dict(
            title="Cash flow (INR)",
            gridcolor="#ddd9d0",
            color="#8a9ab5",
            zerolinecolor="#ddd9d0",
        ),
        yaxis2=dict(
            title="End balance (INR)",
            overlaying="y",
            side="right",
            gridcolor="rgba(0,0,0,0)",
            color="#8a9ab5",
        ),
        xaxis=dict(gridcolor="#ddd9d0", color="#8a9ab5"),
        plot_bgcolor="#fefcf8",
        paper_bgcolor="#fefcf8",
        font=dict(family="IBM Plex Sans", size=12, color="#1c2b4a"),
    )
    st.plotly_chart(fig, use_container_width=True)


def render_category_chart(metrics: dict) -> None:
    spend = metrics["category_spend"]
    if not spend:
        st.info("No categorised spending detected.")
        return

    # Sort descending so the largest category is at the top of the chart.
    # (Plotly horizontal bars draw bottom-up, so we ascending-sort here
    # but the visual result is largest-at-top.)
    df = (
        pd.DataFrame(
            [{"Category": k, "Amount": v} for k, v in spend.items()]
        )
        .sort_values("Amount", ascending=True)
        .reset_index(drop=True)
    )

    total = df["Amount"].sum()
    df["pct"] = df["Amount"] / total * 100
    # Rich data label: "₹38K  ·  18.2%"
    df["label"] = [
        f"{fmt_inr_compact(amt)}  ·  {pct:.1f}%"
        for amt, pct in zip(df["Amount"], df["pct"])
    ]

    fig = go.Figure(
        go.Bar(
            x=df["Amount"],
            y=df["Category"],
            orientation="h",
            marker=dict(
                color="#b8922a",
                line=dict(color="#7a6030", width=0.5),
            ),
            text=df["label"],
            textposition="outside",
            textfont=dict(family="IBM Plex Mono", size=11, color="#b8922a"),
            cliponaxis=False,
            hovertemplate="<b>%{y}</b><br>"
                          "Total: ₹%{x:,.0f}<br>"
                          "%{customdata:.1f}% of spend<extra></extra>",
            customdata=df["pct"],
        )
    )

    x_max = df["Amount"].max() * 1.26

    fig.update_layout(
        height=max(300, 42 * len(df) + 40),
        margin=dict(l=10, r=80, t=20, b=10),
        xaxis=dict(
            title="Total debit (INR)",
            gridcolor="#ddd9d0",
            color="#8a9ab5",
            range=[0, x_max],
            zerolinecolor="#ddd9d0",
        ),
        yaxis=dict(title="", color="#1c2b4a", tickfont=dict(size=12)),
        plot_bgcolor="#fefcf8",
        paper_bgcolor="#fefcf8",
        font=dict(family="IBM Plex Sans", size=12, color="#1c2b4a"),
        showlegend=False,
    )
    st.plotly_chart(fig, use_container_width=True)


def render_transactions_table(transactions: pd.DataFrame) -> None:
    tx = transactions.copy()
    tx["Date"] = tx["date"].dt.strftime("%d %b %Y")
    tx["Debit"] = tx["debit"].apply(lambda v: fmt_inr(v) if v > 0 else "—")
    tx["Credit"] = tx["credit"].apply(lambda v: fmt_inr(v) if v > 0 else "—")
    tx["Balance"] = tx["balance"].apply(fmt_inr)
    display = tx[
        ["Date", "description", "category", "Debit", "Credit", "Balance"]
    ].rename(columns={"description": "Description", "category": "Category"})

    # Category filter
    with st.expander("Filter", expanded=False):
        categories = ["(all)"] + sorted(display["Category"].unique().tolist())
        selected = st.selectbox("Category", categories, index=0)
        if selected != "(all)":
            display = display[display["Category"] == selected]

    st.dataframe(
        display,
        hide_index=True,
        use_container_width=True,
        height=min(520, 45 + 36 * len(display)),
    )
    st.caption(f"{len(display)} transaction(s) shown")


def render_narrative(
    metrics: dict,
    score_result: dict,
    insights: list[dict],
    statement_period: str,
    widget_key_suffix: str = "",
) -> None:
    ai_available = bool(os.environ.get("OPENAI_API_KEY"))
    left, right = st.columns([4, 1])
    with right:
        use_ai = st.toggle(
            "AI narrative",
            value=False,
            disabled=not ai_available,
            key=f"ai_toggle_{widget_key_suffix}" if widget_key_suffix else None,
            help=(
                "Sends only aggregated metrics (no transaction details) to an LLM."
                if ai_available
                else "Set OPENAI_API_KEY in your environment to enable."
            ),
        )

    note_md = None
    if use_ai and ai_available:
        with st.spinner("Generating AI narrative (aggregated metrics only)…"):
            note_md = generate_ai_credit_note(
                metrics, score_result, insights, statement_period
            )
        if note_md is None:
            st.warning("AI narrative failed — falling back to the rule-based memo.")

    if note_md is None:
        note_md = generate_credit_note(
            metrics, score_result, insights, statement_period
        )

    st.markdown(
        f"<div class='narrative-wrap'>\n\n{note_md}\n\n</div>",
        unsafe_allow_html=True,
    )


def render_download(
    transactions: pd.DataFrame,
    metrics: dict,
    score_result: dict,
    insights: list[dict],
    statement_period: str,
    filename_stem: str,
) -> None:
    xlsx_bytes = build_excel_report(
        transactions, metrics, score_result, insights, statement_period
    )
    st.download_button(
        label="Download full Excel report",
        data=xlsx_bytes,
        file_name=f"BankLens_{filename_stem}_{datetime.now():%Y%m%d_%H%M}.xlsx",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        type="primary",
        key=f"dl_{filename_stem}",
    )


# ==============================================================================
# App
# ==============================================================================

# ==============================================================================
# Batch mode — multi-borrower upload, ranking, comparison, drill-down
# ==============================================================================

def _init_batch_state() -> None:
    """Initialise session state keys used by batch mode (idempotent)."""
    if "batch_results" not in st.session_state:
        # dict: borrower_id (filename stem) -> result dict + metadata
        st.session_state.batch_results = {}
    if "batch_view" not in st.session_state:
        # "overview" or "drilldown"
        st.session_state.batch_view = "overview"
    if "batch_drilldown_id" not in st.session_state:
        st.session_state.batch_drilldown_id = None


def _borrower_display_name(filename: str, parsed_text: str = "") -> str:
    """
    Derive the borrower's display name from the PDF text first, then filename.

    Bank-specific patterns recognised:
      HDFC : "MR. RAJESH KUMAR Account Branch : ..."
      Axis : "MR. SURESH PATEL" (standalone line)
      SBI  : "Account Name : MR. RAJESH KUMAR"
      ICICI: "Account Number XXXXXXXX0490 - RAJESH KUMAR IFSC : ..."

    All four are tried in turn. Falls back to filename cleanup if none match.
    """
    import re as _re

    TITLES = {"MR.", "MR", "MS.", "MS", "DR.", "DR", "MRS.", "MRS", "SHRI", "SMT"}
    SKIP_NEXT_TO_TITLE = {
        "BANK", "PAGE", "NO", "FROM", "TO", "DATE", "NARRATION",
        "STATEMENT", "ACCOUNT", "ADDRESS", "NUMBER", "BRANCH",
    }

    def _looks_like_name(words: list[str]) -> bool:
        """A name has 2-5 words, no skip-tokens, mostly upper-case letters."""
        if not (2 <= len(words) <= 5):
            return False
        if any(w.upper() in SKIP_NEXT_TO_TITLE for w in words):
            return False
        # Must be mostly alpha (allow a trailing dot for titles)
        return all(_re.fullmatch(r"[A-Z][A-Z.]*", w) for w in words)

    def _title_case(words: list[str]) -> str:
        return " ".join(
            w.title() if w.endswith(".") else w.capitalize()
            for w in words
        )

    if parsed_text:
        lines = [ln.strip() for ln in parsed_text.split("\n") if ln.strip()]

        for ln in lines[:80]:
            # ── Pattern 1 (SBI): "Account Name : MR. RAJESH KUMAR" ──────────
            m = _re.match(r"(?i)^Account Name\s*:\s*(.+)$", ln)
            if m:
                words = m.group(1).strip().split()
                if words and (words[0].upper().rstrip(".") + ".") in TITLES:
                    name_words = []
                    for w in words:
                        if w.upper() in SKIP_NEXT_TO_TITLE:
                            break
                        name_words.append(w)
                    if _looks_like_name(name_words):
                        return _title_case(name_words)

            # ── Pattern 2 (ICICI): "Account Number XXXX...XXXX - RAJESH KUMAR IFSC : ..."
            m = _re.match(
                r"(?i)^Account Number\s+\S+\s+-\s+([A-Z][A-Z.\s]+?)\s+(IFSC|Period|Email|Account)",
                ln,
            )
            if m:
                words = m.group(1).strip().split()
                if _looks_like_name(words):
                    return _title_case(words)

            # ── Pattern 3 (HDFC, Axis): "MR. NAME ..." at line start ─────────
            clean = ln.split("  ")[0].strip()
            clean = clean.split(" Account Branch")[0].strip()
            clean = clean.split(" Address")[0].strip()
            words = clean.split()
            if 2 <= len(words) <= 6:
                first = words[0].upper().rstrip(".")
                if (first + ".") in TITLES or first in TITLES:
                    if not any(w.upper() in SKIP_NEXT_TO_TITLE for w in words[1:]):
                        return _title_case(words)

    # ── Fallback: filename cleanup ──────────────────────────────────────────
    stem = os.path.splitext(filename)[0]
    # Strip bank-prefix duplications and statement prefixes
    for prefix in ("hdfc_hdfc_", "hdfc_sbi_", "sbi_sbi_", "statement_",
                   "sbi_", "hdfc_", "icici_", "axis_", "bank_"):
        if stem.lower().startswith(prefix):
            stem = stem[len(prefix):]
    # Strip descriptive quality tags (only the first one, so we don't eat real names)
    for p in ("good_", "risky_", "stress_", "freelancer_", "pensioner_",
              "jobloss_", "high_foir_", "nearperfect_", "healthy_", "flag_",
              "renter_", "distressed_", "steady_"):
        if stem.lower().startswith(p):
            stem = stem[len(p):]
            break
    return stem.replace("_", " ").replace("-", " ").title() or "Borrower"


def _verdict_color(verdict: str) -> str:
    return {
        "Healthy": "#2a7a52",
        "Review":  "#c07020",
        "Flag":    "#c03040",
    }.get(verdict, "#2860a8")


def _process_single_file(uploaded_file) -> tuple[bool, dict | str]:
    """Process one uploaded file. Returns (success, result_dict_or_error_msg)."""
    try:
        file_bytes = uploaded_file.getvalue()
        result = run_pipeline(file_bytes)
        return True, result
    except ExtractionError as e:
        return False, f"PDF extraction failed: {e}"
    except ValueError as e:
        return False, f"Parsing failed: {e}"
    except Exception as e:
        return False, f"{type(e).__name__}: {e}"


def render_batch_overview() -> None:
    """
    Ranked overview for 2+ borrowers.
    Each row is an st.expander — summary stats in the header,
    full report inline when expanded. No separate navigation needed.
    """
    batch = st.session_state.batch_results
    if not batch:
        return

    # ── Build summary DataFrame ───────────────────────────────────────────
    rows = []
    for fname, entry in batch.items():
        if not entry["success"]:
            rows.append({
                "filename": fname,
                "Borrower": entry["borrower_name"],
                "Status": "Error",
                "Score": None, "Verdict": "—", "Confidence": None,
                "FOIR": None, "Income": None, "Bounces": None, "Flags": 0,
                "_flags_list": [{"severity": "red", "text": entry["error"]}],
            })
            continue
        r = entry["result"]
        sc = r["score_result"]
        m = r["metrics"]
        ins = r["insights"]
        foir = m.get("foir")
        rows.append({
            "filename": fname,
            "Borrower": entry["borrower_name"],
            "Status": "OK",
            "Score": sc["final_score"],
            "Verdict": sc["verdict"],
            "Confidence": sc["confidence"],
            "FOIR": round(foir * 100, 1) if foir is not None else None,
            "Income": m.get("avg_monthly_income", 0),
            "Bounces": m.get("total_bounces", 0),
            "Flags": len(ins),
            "_flags_list": ins,
        })

    df = pd.DataFrame(rows)

    # ── Aggregate summary bar ────────────────────────────────────────────
    ok_df = df[df["Status"] == "OK"]
    n_total   = len(df)
    n_ok      = len(ok_df)
    avg_score = int(ok_df["Score"].mean()) if n_ok > 0 else 0
    n_healthy = int((ok_df["Verdict"] == "Healthy").sum()) if n_ok > 0 else 0
    n_review  = int((ok_df["Verdict"] == "Review").sum())  if n_ok > 0 else 0
    n_flag    = int((ok_df["Verdict"] == "Flag").sum())    if n_ok > 0 else 0
    total_flags = int(ok_df["Flags"].sum()) if n_ok > 0 else 0

    st.markdown(
        f"""
        <div class="batch-summary">
            <div class="batch-summary-stat">
                <span class="batch-summary-label">Statements</span>
                <span class="batch-summary-value">{n_total}</span>
            </div>
            <div class="batch-summary-divider"></div>
            <div class="batch-summary-stat">
                <span class="batch-summary-label">Avg. Score</span>
                <span class="batch-summary-value">{avg_score}</span>
            </div>
            <div class="batch-summary-divider"></div>
            <div class="batch-summary-stat">
                <span class="batch-summary-label">Healthy</span>
                <span class="batch-summary-value green">{n_healthy}</span>
            </div>
            <div class="batch-summary-stat">
                <span class="batch-summary-label">Review</span>
                <span class="batch-summary-value amber">{n_review}</span>
            </div>
            <div class="batch-summary-stat">
                <span class="batch-summary-label">Flag</span>
                <span class="batch-summary-value red">{n_flag}</span>
            </div>
            <div class="batch-summary-divider"></div>
            <div class="batch-summary-stat">
                <span class="batch-summary-label">Total Risk Flags</span>
                <span class="batch-summary-value {'red' if total_flags > 3 else 'amber' if total_flags > 0 else 'green'}">{total_flags}</span>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    # ── 02 · Overview header + sort controls (all on one row) ────────────
    section("02 · Statements overview")

    col_sort, col_order, col_clear, col_dl = st.columns([2, 1, 1.2, 1.8])
    with col_sort:
        sort_by = st.selectbox(
            "Sort by",
            options=["Score", "Confidence", "FOIR", "Income", "Bounces", "Flags", "Borrower"],
            index=0,
            label_visibility="visible",
            key="batch_sort_by",
        )
    with col_order:
        ascending = st.selectbox(
            "Order",
            options=["Desc", "Asc"],
            index=0,
            label_visibility="visible",
            key="batch_sort_order",
        ) == "Asc"
    with col_clear:
        st.write("")   # spacer row — aligns button baseline with selectboxes
        if st.button("✕  Clear all", key="clear_batch_btn"):
            st.session_state.batch_results = {}
            st.session_state.batch_view = "overview"
            st.session_state.batch_drilldown_id = None
            st.session_state.pop("_batch_xlsx", None)
            st.rerun()
    with col_dl:
        st.write("")   # spacer row
        _render_batch_excel_download_primary()

    # ── Sort ──────────────────────────────────────────────────────────────
    df_sorted = df.sort_values(
        by=sort_by, ascending=ascending, na_position="last"
    ).reset_index(drop=True)

    st.caption(
        f"{len(df_sorted)} statement(s) loaded · "
        f"sorted by {sort_by} {'↑' if ascending else '↓'} · "
        "click any row to expand the full report"
    )

    # ── Expander rows ─────────────────────────────────────────────────────
    for _, row in df_sorted.iterrows():
        _render_expander_row(row, batch)

    # ── 03 · Comparison panel ─────────────────────────────────────────────
    _render_comparison_panel(df_sorted)


def _render_expander_row(row: pd.Series, batch: dict) -> None:
    """
    Custom accordion row.
    Header: fully styled HTML card with score, verdict color, key stats.
    Body:   full report, shown/hidden via session_state toggle button.
    This gives us full typographic and color control over the header,
    which st.expander does not allow.
    """
    fname = row["filename"]
    expand_key = f"expanded_{fname}"
    if expand_key not in st.session_state:
        st.session_state[expand_key] = False

    is_open = st.session_state[expand_key]

    if row["Status"] == "Error":
        err_msg = row["_flags_list"][0]["text"] if row["_flags_list"] else "Unknown error"
        st.markdown(
            f"""<div class="acc-header acc-error">
                <div class="acc-name">⚠ {esc(row['Borrower'])}</div>
                <div class="acc-error-msg">{esc(err_msg)}</div>
            </div>""",
            unsafe_allow_html=True,
        )
        return

    score   = int(row["Score"])
    verdict = row["Verdict"]
    vc      = _verdict_color(verdict)
    foir_str   = f"{row['FOIR']:.1f}%" if pd.notna(row["FOIR"]) else "—"
    income_str = fmt_inr_compact(row["Income"])
    bounces    = int(row["Bounces"])
    flags      = int(row["Flags"])

    # Flag severity summary (most severe first) — shown in header
    flag_summary = ""
    if row["_flags_list"]:
        sev_order = {"red": 0, "amber": 1, "blue": 2, "green": 3}
        top_flags = sorted(row["_flags_list"],
                           key=lambda f: sev_order.get(f.get("severity","blue"), 2))[:2]
        parts = []
        for f in top_flags:
            sev = f.get("severity", "blue")
            color = {"red": "#c03040", "amber": "#c07020",
                     "blue": "#2860a8", "green": "#2a7a52"}.get(sev, "#8a9ab5")
            # Truncate long flag text so it fits on one line
            text = f["text"][:72] + ("…" if len(f["text"]) > 72 else "")
            parts.append(
                f'<span class="acc-flag-chip" style="border-color:{color};'
                f'color:{color};">{esc(text)}</span>'
            )
        flag_summary = "".join(parts)

    chevron = "▲" if is_open else "▼"

    # ── Header card ───────────────────────────────────────────────────────
    col_header, col_toggle = st.columns([11, 1])
    with col_header:
        st.markdown(
            f"""
            <div class="acc-header" style="border-left: 5px solid {vc};">
                <div class="acc-header-top">
                    <div class="acc-score" style="color:{vc};">{score}
                        <span class="acc-score-unit">/100</span>
                    </div>
                    <div class="acc-verdict-pill"
                         style="background:{vc}18; color:{vc};
                                border:1px solid {vc};">{verdict}</div>
                    <div class="acc-name">{esc(row['Borrower'])}</div>
                    <div class="acc-filename">{esc(fname)}</div>
                </div>
                <div class="acc-stats-row">
                    <div class="acc-stat">
                        <span class="acc-stat-label">FOIR</span>
                        <span class="acc-stat-val">{foir_str}</span>
                    </div>
                    <div class="acc-stat">
                        <span class="acc-stat-label">Income</span>
                        <span class="acc-stat-val">{income_str}/mo</span>
                    </div>
                    <div class="acc-stat">
                        <span class="acc-stat-label">Bounces</span>
                        <span class="acc-stat-val"
                              style="color:{'#c03040' if bounces > 0 else '#2a7a52'};"
                        >{bounces}</span>
                    </div>
                    <div class="acc-stat">
                        <span class="acc-stat-label">Flags</span>
                        <span class="acc-stat-val"
                              style="color:{'#c03040' if flags > 2 else '#c07020' if flags > 0 else '#2a7a52'};"
                        >{flags}</span>
                    </div>
                    <div class="acc-stat acc-stat-wide">
                        {flag_summary}
                    </div>
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )
    with col_toggle:
        # Invisible-ish toggle button — just the chevron, aligns right of card
        st.markdown(
            "<div style='padding-top:1.1rem;text-align:right;'>",
            unsafe_allow_html=True,
        )
        if st.button(
            chevron,
            key=f"toggle_{fname}",
            help="Expand / collapse report",
        ):
            st.session_state[expand_key] = not is_open
            st.rerun()
        st.markdown("</div>", unsafe_allow_html=True)

    # ── Body — only rendered when expanded ───────────────────────────────
    if is_open:
        with st.container():
            st.markdown(
                "<div class='acc-body'>",
                unsafe_allow_html=True,
            )
            entry = batch[fname]
            if entry["success"]:
                r = entry["result"]
                safe_key = fname.replace(".", "_").replace(" ", "_")
                # Overview panel (score + metrics unified)
                render_overview_panel(
                    r["score_result"], r["metrics"],
                    r["statement_period"], entry["borrower_name"],
                )
                # Risk flags
                render_insights(r["insights"])
                # Analysis row: breakdown + cashflow
                section("Score Breakdown & Cashflow")
                col_sb, col_cf = st.columns([1, 1.6], gap="medium")
                with col_sb:
                    st.markdown(
                        '<div class="panel-title" style="margin-bottom:0.6rem;">Signal breakdown</div>',
                        unsafe_allow_html=True,
                    )
                    render_score_breakdown(r["score_result"])
                with col_cf:
                    st.markdown(
                        '<div class="panel-title" style="margin-bottom:0.6rem;">Monthly cashflow</div>',
                        unsafe_allow_html=True,
                    )
                    render_monthly_cashflow(r["metrics"], r["months"])
                section("Spend by Category")
                render_category_chart(r["metrics"])
                section("Transactions Ledger")
                render_transactions_table(r["transactions"])
                section("Credit Memo")
                render_narrative(
                    r["metrics"], r["score_result"], r["insights"],
                    r["statement_period"],
                    widget_key_suffix=safe_key,
                )
                section("Export")
                render_download(
                    r["transactions"], r["metrics"], r["score_result"],
                    r["insights"], r["statement_period"],
                    os.path.splitext(fname)[0],
                )
            st.markdown("</div>", unsafe_allow_html=True)


def _render_comparison_panel(df: pd.DataFrame) -> None:
    """
    Unified "Borrower Comparison" section:
      - Cohesive card-style container wrapping everything
      - Styled metric matrix (not a basic dataframe)
      - Side-by-side comparison charts
      - Comparative credit assessment (dynamic analyst notes)
    """
    ok_df = df[df["Status"] == "OK"]
    if len(ok_df) < 2:
        return  # comparison needs at least 2 successfully processed borrowers

    section("03 · Borrower Comparison")
    st.caption(
        "Select 1–3 borrowers to compare side-by-side. "
        "Metrics, charts, and comparative insights update live."
    )
    options = ok_df["Borrower"].tolist()
    selected = st.multiselect(
        "Borrowers",
        options=options,
        default=[],
        max_selections=3,
        label_visibility="collapsed",
        key="batch_compare_select",
    )

    if not selected:
        st.markdown(
            "<div class='compare-empty'>"
            "No borrowers selected yet. Pick up to 3 from the list above "
            "to see side-by-side metrics, charts, and comparative insights."
            "</div>",
            unsafe_allow_html=True,
        )
        return

    sub = ok_df[ok_df["Borrower"].isin(selected)].copy()

    with st.container():
        # --- Block 1: Metric matrix
        _render_comparison_metric_matrix(sub)

        # --- Block 2: Charts (only shown if 2+ borrowers)
        if len(selected) >= 2:
            st.markdown(
                '<div class="compare-divider"></div>'
                '<div class="compare-block-label">Visual comparison</div>',
                unsafe_allow_html=True,
            )
            _render_comparison_charts(sub)

        # --- Block 3: Comparative credit assessment
        st.markdown(
            '<div class="compare-divider"></div>'
            '<div class="compare-block-label">Comparative credit assessment</div>',
            unsafe_allow_html=True,
        )
        _render_comparative_assessment(sub)


def _render_comparison_metric_matrix(sub: pd.DataFrame) -> None:
    """
    Custom-styled metric matrix (HTML table, not st.dataframe).
    Borrowers as columns, metrics as rows. Cells can carry color hints.
    """
    # For coloring decisions: find best/worst per metric
    scores   = sub["Score"].tolist()
    foirs    = [f for f in sub["FOIR"].tolist() if pd.notna(f)]
    incomes  = sub["Income"].tolist()
    bounces  = sub["Bounces"].tolist()
    flags    = sub["Flags"].tolist()

    # Helper: color class based on relative rank within the row
    def rel_tone(value, all_values, higher_is_better: bool) -> str:
        if value is None or pd.isna(value) or not all_values:
            return ""
        vals = [v for v in all_values if v is not None and not pd.isna(v)]
        if len(set(vals)) < 2:
            return ""  # all equal, no visual distinction
        best = max(vals) if higher_is_better else min(vals)
        worst = min(vals) if higher_is_better else max(vals)
        if value == best:
            return "cm-best"
        if value == worst:
            return "cm-worst"
        return ""

    # Metric specs: (label, value_formatter, tone_resolver)
    borrowers = sub["Borrower"].tolist()

    def score_tone(v, row):
        if v >= 70: return "cm-best"
        if v >= 45: return "cm-mid"
        return "cm-worst"

    def verdict_tone(v, row):
        return {"Healthy": "cm-best", "Review": "cm-mid", "Flag": "cm-worst"}.get(v, "")

    def foir_tone(v, row):
        if v is None or pd.isna(v): return ""
        if v <= 30: return "cm-best"
        if v <= 50: return "cm-mid"
        return "cm-worst"

    def bounces_tone(v, row):
        if v == 0: return "cm-best"
        if v <= 1: return "cm-mid"
        return "cm-worst"

    def flags_tone(v, row):
        if v == 0: return "cm-best"
        if v <= 2: return "cm-mid"
        return "cm-worst"

    def income_tone(v, row):
        return rel_tone(v, incomes, higher_is_better=True)

    def conf_tone(v, row):
        if v >= 85: return "cm-best"
        if v >= 60: return "cm-mid"
        return "cm-worst"

    metrics = [
        ("Health score",  lambda r: str(int(r["Score"])),
                          lambda r: score_tone(r["Score"], r)),
        ("Verdict",       lambda r: r["Verdict"],
                          lambda r: verdict_tone(r["Verdict"], r)),
        ("Confidence",    lambda r: f"{int(r['Confidence'])}%",
                          lambda r: conf_tone(r["Confidence"], r)),
        ("Monthly income", lambda r: fmt_inr_compact(r["Income"]),
                          lambda r: income_tone(r["Income"], r)),
        ("FOIR",          lambda r: f"{r['FOIR']:.1f}%" if pd.notna(r["FOIR"]) else "—",
                          lambda r: foir_tone(r["FOIR"], r)),
        ("Bounces",       lambda r: str(int(r["Bounces"])),
                          lambda r: bounces_tone(r["Bounces"], r)),
        ("Risk flags",    lambda r: str(int(r["Flags"])),
                          lambda r: flags_tone(r["Flags"], r)),
    ]

    # Build the HTML matrix
    rows = sub.to_dict("records")
    header_cells = (
        '<th class="cm-metric-head">Metric</th>'
        + "".join(f'<th class="cm-borrower-head">{b}</th>' for b in borrowers)
    )
    body_rows = []
    for label, val_fn, tone_fn in metrics:
        cells = [f'<td class="cm-metric-label">{label}</td>']
        for r in rows:
            tone = tone_fn(r)
            val = val_fn(r)
            cells.append(f'<td class="cm-cell {tone}">{val}</td>')
        body_rows.append("<tr>" + "".join(cells) + "</tr>")

    st.markdown(
        f"""
        <div class="compare-block-label">Side-by-side metrics</div>
        <table class="compare-matrix">
            <thead><tr>{header_cells}</tr></thead>
            <tbody>{"".join(body_rows)}</tbody>
        </table>
        """,
        unsafe_allow_html=True,
    )


def _render_comparison_charts(sub: pd.DataFrame) -> None:
    """Two charts side-by-side: scores, and FOIR vs Income as side-by-side bars."""
    col_a, col_b = st.columns(2)

    # --- Chart 1: Health scores
    with col_a:
        st.markdown(
            "<div class='compare-chart-title'>Health score</div>",
            unsafe_allow_html=True,
        )
        fig = go.Figure(go.Bar(
            x=sub["Borrower"],
            y=sub["Score"],
            marker=dict(
                color=[_verdict_color(v) for v in sub["Verdict"]],
                line=dict(color="#fefcf8", width=1),
            ),
            text=[f"{int(s)}" for s in sub["Score"]],
            textposition="outside",
            textfont=dict(family="Libre Baskerville", size=15, color="#1c2b4a"),
            cliponaxis=False,
            width=0.55,
            hovertemplate="<b>%{x}</b><br>Score: %{y}/100<extra></extra>",
        ))
        fig.update_layout(
            height=320,
            margin=dict(l=10, r=10, t=25, b=10),
            yaxis=dict(title="Score (0-100)", range=[0, 118],
                       gridcolor="#ddd9d0", color="#8a9ab5",
                       tickfont=dict(size=11), zerolinecolor="#ddd9d0"),
            xaxis=dict(color="#1c2b4a", tickfont=dict(size=12)),
            plot_bgcolor="#fefcf8",
            paper_bgcolor="#fefcf8",
            font=dict(family="IBM Plex Sans", size=12, color="#1c2b4a"),
            showlegend=False,
        )
        st.plotly_chart(fig, use_container_width=True)

    # --- Chart 2: FOIR vs Income — side-by-side subplots
    with col_b:
        st.markdown(
            "<div class='compare-chart-title'>FOIR &amp; income</div>",
            unsafe_allow_html=True,
        )
        from plotly.subplots import make_subplots
        fig2 = make_subplots(
            rows=1, cols=2,
            subplot_titles=("FOIR (%)", "Monthly income"),
            horizontal_spacing=0.18,
        )
        fig2.add_trace(
            go.Bar(
                x=sub["Borrower"],
                y=sub["FOIR"].fillna(0),
                marker_color="#c07020",
                marker_line=dict(color="#fefcf8", width=0.5),
                text=[f"{v:.1f}%" if pd.notna(v) else "—" for v in sub["FOIR"]],
                textposition="outside",
                textfont=dict(family="IBM Plex Mono", size=11, color="#d4923a"),
                cliponaxis=False,
                width=0.55,
                hovertemplate="<b>%{x}</b><br>FOIR: %{y:.1f}%<extra></extra>",
                showlegend=False,
            ),
            row=1, col=1,
        )
        fig2.add_trace(
            go.Bar(
                x=sub["Borrower"],
                y=sub["Income"],
                marker_color="#2a7a52",
                marker_line=dict(color="#fefcf8", width=0.5),
                text=[fmt_inr_compact(v) for v in sub["Income"]],
                textposition="outside",
                textfont=dict(family="IBM Plex Mono", size=11, color="#2a7a52"),
                cliponaxis=False,
                width=0.55,
                hovertemplate="<b>%{x}</b><br>Income: ₹%{y:,.0f}<extra></extra>",
                showlegend=False,
            ),
            row=1, col=2,
        )
        foir_max = max([v for v in sub["FOIR"].fillna(0)] + [10])
        inc_max  = max(sub["Income"].tolist() + [1])
        fig2.update_yaxes(
            range=[0, foir_max * 1.28], row=1, col=1,
            gridcolor="#ddd9d0", color="#8a9ab5", tickfont=dict(size=10),
            zerolinecolor="#ddd9d0",
        )
        fig2.update_yaxes(
            range=[0, inc_max * 1.22], row=1, col=2,
            gridcolor="#ddd9d0", color="#8a9ab5", tickfont=dict(size=10),
            tickformat=",", zerolinecolor="#ddd9d0",
        )
        fig2.update_xaxes(color="#1c2b4a", tickfont=dict(size=11))
        for ann in fig2["layout"]["annotations"]:
            ann["font"] = dict(family="IBM Plex Mono", size=11, color="#8a9ab5")
        fig2.update_layout(
            height=320,
            margin=dict(l=10, r=10, t=35, b=10),
            plot_bgcolor="#fefcf8",
            paper_bgcolor="#fefcf8",
            font=dict(family="IBM Plex Sans", size=11, color="#1c2b4a"),
        )
        st.plotly_chart(fig2, use_container_width=True)


def _render_comparative_assessment(sub: pd.DataFrame) -> None:
    """
    Generate 2–4 comparative insight statements dynamically from the
    selected borrowers' metrics. Neutral analyst tone, references numbers,
    avoids direct "preferable" language.
    """
    insights = _compute_comparative_insights(sub)

    if not insights:
        st.markdown(
            "<div class='compare-empty'>Selected borrowers have very similar "
            "profiles — no material differences to highlight.</div>",
            unsafe_allow_html=True,
        )
        return

    blocks = []
    for ins in insights:
        tone = ins.get("tone", "neutral")
        blocks.append(
            f"""<div class="cca-item cca-{tone}">
                <div class="cca-tag">{ins['tag']}</div>
                <div class="cca-text">{ins['text']}</div>
            </div>"""
        )
    st.markdown("".join(blocks), unsafe_allow_html=True)


def _compute_comparative_insights(sub: pd.DataFrame) -> list[dict]:
    """
    Pure-Python logic that produces comparative analyst notes.
    Each returned dict: {tag, text, tone: "positive"|"warning"|"neutral"}.
    """
    out: list[dict] = []
    if len(sub) < 2:
        return out

    rows = sub.to_dict("records")

    def name(r): return r["Borrower"]
    def inr(v): return fmt_inr_compact(v)

    # --- 1. Repayment capacity (income and FOIR combined) -----------------
    # Strongest repayment capacity = highest income with lowest FOIR
    # We rank by (income normalised) minus (foir normalised)
    incomes = [r["Income"] for r in rows]
    foirs = [r["FOIR"] if pd.notna(r["FOIR"]) else 0 for r in rows]
    inc_max, inc_min = max(incomes), min(incomes)
    foir_max, foir_min = max(foirs), min(foirs)

    def capacity_score(r):
        inc = r["Income"]
        foir = r["FOIR"] if pd.notna(r["FOIR"]) else 0
        inc_n = (inc - inc_min) / (inc_max - inc_min) if inc_max > inc_min else 0.5
        foir_n = (foir - foir_min) / (foir_max - foir_min) if foir_max > foir_min else 0.5
        return inc_n - foir_n

    cap_ranked = sorted(rows, key=capacity_score, reverse=True)
    top_cap = cap_ranked[0]
    bot_cap = cap_ranked[-1]
    if top_cap["Borrower"] != bot_cap["Borrower"] and (
        top_cap["Income"] != bot_cap["Income"] or top_cap["FOIR"] != bot_cap["FOIR"]
    ):
        top_foir = f"{top_cap['FOIR']:.1f}%" if pd.notna(top_cap["FOIR"]) else "N/A"
        bot_foir = f"{bot_cap['FOIR']:.1f}%" if pd.notna(bot_cap["FOIR"]) else "N/A"
        out.append({
            "tag": "Repayment capacity",
            "text": (
                f"<strong>{name(top_cap)}</strong> shows the strongest repayment "
                f"capacity of this group — income of {inr(top_cap['Income'])}/month "
                f"against a FOIR of {top_foir}. "
                f"<strong>{name(bot_cap)}</strong> is on the weaker end with "
                f"{inr(bot_cap['Income'])}/month and a FOIR of {bot_foir}, "
                "leaving less headroom for new obligations."
            ),
            "tone": "neutral",
        })

    # --- 2. Payment-history contrast (bounces) ----------------------------
    zero_bounce = [r for r in rows if r["Bounces"] == 0]
    any_bounce = [r for r in rows if r["Bounces"] > 0]
    if zero_bounce and any_bounce:
        zb_names = ", ".join(name(r) for r in zero_bounce)
        worst = max(any_bounce, key=lambda r: r["Bounces"])
        out.append({
            "tag": "Payment history",
            "text": (
                f"{zb_names} had zero bounce events in the period covered, "
                f"indicating clean payment behaviour. "
                f"<strong>{name(worst)}</strong> recorded "
                f"{int(worst['Bounces'])} bounce"
                f"{'s' if worst['Bounces'] != 1 else ''}, "
                "which is a material signal that merits clarification before "
                "any decision is made."
            ),
            "tone": "warning",
        })

    # --- 3. FOIR-specific flag --------------------------------------------
    # If any borrower has FOIR > 50%, that's worth calling out explicitly
    high_foir = [r for r in rows if pd.notna(r["FOIR"]) and r["FOIR"] > 50]
    if high_foir:
        worst_foir = max(high_foir, key=lambda r: r["FOIR"])
        others = [r for r in rows if r["Borrower"] != worst_foir["Borrower"]]
        if others:
            comp = min(others, key=lambda r: r["FOIR"] if pd.notna(r["FOIR"]) else 999)
            comp_foir = f"{comp['FOIR']:.1f}%" if pd.notna(comp["FOIR"]) else "N/A"
            out.append({
                "tag": "Debt burden",
                "text": (
                    f"<strong>{name(worst_foir)}</strong>'s FOIR of "
                    f"{worst_foir['FOIR']:.1f}% exceeds the 50% warning threshold, "
                    "signalling an elevated debt-service burden in this account. "
                    f"By contrast, <strong>{name(comp)}</strong> sits at {comp_foir} — "
                    "a meaningfully lower obligation load in the statement period."
                ),
                "tone": "warning",
            })

    # --- 4. Score gap / verdict divergence --------------------------------
    scores = [r["Score"] for r in rows]
    score_gap = max(scores) - min(scores)
    verdicts = {r["Verdict"] for r in rows}
    if score_gap >= 20 and len(verdicts) > 1:
        top = max(rows, key=lambda r: r["Score"])
        bot = min(rows, key=lambda r: r["Score"])
        out.append({
            "tag": "Overall profile",
            "text": (
                f"<strong>{name(top)}</strong> scores "
                f"{int(top['Score'])}/100 ({top['Verdict']}), while "
                f"<strong>{name(bot)}</strong> scores "
                f"{int(bot['Score'])}/100 ({bot['Verdict']}). "
                f"A {int(score_gap)}-point gap across "
                "different verdict bands suggests these files should not be "
                "compared on equal footing during prioritisation."
            ),
            "tone": "neutral",
        })

    # --- 5. Risk-flag volume contrast -------------------------------------
    flag_counts = [r["Flags"] for r in rows]
    if max(flag_counts) - min(flag_counts) >= 2:
        top_clean = min(rows, key=lambda r: r["Flags"])
        top_risky = max(rows, key=lambda r: r["Flags"])
        if top_clean["Borrower"] != top_risky["Borrower"]:
            out.append({
                "tag": "Flag volume",
                "text": (
                    f"<strong>{name(top_risky)}</strong> has "
                    f"{int(top_risky['Flags'])} risk flags raised by the engine "
                    f"versus {int(top_clean['Flags'])} for "
                    f"<strong>{name(top_clean)}</strong>. "
                    "Higher flag volume typically indicates multiple overlapping "
                    "issues that each require follow-up rather than a single "
                    "isolated concern."
                ),
                "tone": "neutral",
            })

    # --- 6. If all borrowers are clean -- surface a positive statement ----
    if not out:
        if all(r["Verdict"] == "Healthy" for r in rows) and \
           all(r["Bounces"] == 0 for r in rows):
            names = ", ".join(name(r) for r in rows)
            out.append({
                "tag": "Group outlook",
                "text": (
                    f"{names} all present healthy cash-flow profiles with "
                    "no bounces and FOIR within acceptable bands. Standard "
                    "follow-up checks apply equally across the group."
                ),
                "tone": "positive",
            })

    # Cap at 4 insights (prioritise by severity)
    return out[:4]


def _render_batch_excel_download_primary() -> None:
    """
    Primary-action styled download button — lives in the sort-controls row.
    Uses session_state to persist bytes across reruns.
    """
    from reports.exporter import build_batch_excel_report

    batch = st.session_state.batch_results
    successful = {k: v for k, v in batch.items() if v["success"]}
    if not successful:
        return

    if "_batch_xlsx" in st.session_state:
        st.download_button(
            label="⬇  Download batch report",
            data=st.session_state["_batch_xlsx"],
            file_name="banklens_batch_report.xlsx",
            mime=(
                "application/vnd.openxmlformats-officedocument"
                ".spreadsheetml.sheet"
            ),
            key="batch_excel_dl",
            type="primary",
        )
    else:
        if st.button("⬇  Generate batch report", key="batch_excel_btn",
                     type="primary"):
            with st.spinner("Building Excel report…"):
                entries = [
                    {
                        "borrower_name": v["borrower_name"],
                        "filename": k,
                        "transactions": v["result"]["transactions"],
                        "metrics":      v["result"]["metrics"],
                        "score_result": v["result"]["score_result"],
                        "insights":     v["result"]["insights"],
                        "statement_period": v["result"]["statement_period"],
                    }
                    for k, v in successful.items()
                ]
                st.session_state["_batch_xlsx"] = build_batch_excel_report(entries)
            st.rerun()


def _render_batch_excel_download() -> None:
    """Legacy small download — kept for compatibility, delegates to primary."""
    _render_batch_excel_download_primary()


def render_unified_flow() -> None:
    """
    The single unified flow — no mode toggle.
    1 file  → process immediately → show full report directly.
    2+ files → process all → show ranked overview with inline expanders.
    Files persist in session_state; new uploads append to existing batch.
    """
    _init_batch_state()

    # ── 01 · Upload ───────────────────────────────────────────────────────
    section("01 · Upload")
    st.markdown(
        "<div class='upload-hint'>Upload one or more digital bank statement PDFs (HDFC, SBI, ICICI, or Axis). "
        "New files are added to the current session — existing results are preserved. "
        "Nothing is uploaded to a server; all processing happens locally.</div>",
        unsafe_allow_html=True,
    )
    uploaded_files = st.file_uploader(
        "Choose PDF bank statement(s)",
        type=["pdf"],
        accept_multiple_files=True,
        label_visibility="collapsed",
        key="unified_uploader",
    )

    _MAX_UPLOAD_MB = 50
    if uploaded_files:
        existing_ids = set(st.session_state.batch_results.keys())
        new_files = [f for f in uploaded_files if f.name not in existing_ids]
        oversized = [f.name for f in new_files if f.size > _MAX_UPLOAD_MB * 1024 * 1024]
        if oversized:
            st.error(
                f"File(s) exceed the {_MAX_UPLOAD_MB} MB limit and were skipped: "
                + ", ".join(oversized)
            )
            new_files = [f for f in new_files if f.name not in oversized]
        if new_files:
            with st.spinner(f"Processing {len(new_files)} file(s)…"):
                prog = st.progress(0.0)
                for i, f in enumerate(new_files):
                    ok, result_or_err = _process_single_file(f)
                    raw_text = result_or_err.get("raw_text", "") if ok else ""
                    st.session_state.batch_results[f.name] = {
                        "filename":      f.name,
                        "borrower_name": _borrower_display_name(f.name, raw_text),
                        "success":       ok,
                        "result":        result_or_err if ok else None,
                        "error":         result_or_err if not ok else None,
                    }
                    prog.progress((i + 1) / len(new_files))
                prog.empty()

    batch = st.session_state.batch_results
    if not batch:
        st.info(
            "No statements loaded yet. Upload one or more SBI PDF statements above. "
            "Five synthetic test profiles are included in the zip for testing."
        )
        return

    # ── Route: 1 file → full report directly; 2+ files → ranked overview ──
    successful = {k: v for k, v in batch.items() if v["success"]}

    if len(batch) == 1:
        _render_single_result(list(batch.values())[0])
    else:
        render_batch_overview()


def _render_single_result(entry: dict) -> None:
    """Full report for a single file — no overview table needed."""
    if not entry["success"]:
        st.error(f"Processing failed: {entry['error']}")
        return
    stem = os.path.splitext(entry["filename"])[0]
    render_full_report(
        entry["result"],
        borrower_label=entry["borrower_name"],
        filename_stem=stem,
        section_offset=1,
    )


def render_full_report(
    result: dict,
    borrower_label: str,
    filename_stem: str,
    section_offset: int = 1,
) -> None:
    """
    Full single-borrower report with V7 panel-based layout.

    Structure:
      - Overview panel: borrower strip + score (left) + metrics grid (right)
      - Risk flags: horizontal chip strip
      - Analysis row: score breakdown (left col) + cashflow chart (right col)
      - Category spend: full-width panel
      - Transactions ledger: full-width panel
      - Credit memo + Export
    """
    transactions  = result["transactions"]
    metrics       = result["metrics"]
    score_result  = result["score_result"]
    insights      = result["insights"]
    statement_period = result["statement_period"]
    months        = result["months"]

    def sec_num(n: int) -> str:
        return f"{n + section_offset - 1:02d}"

    # ── 1 · Overview: score + metrics unified ────────────────────────────
    render_overview_panel(score_result, metrics, statement_period, borrower_label)

    # ── 2 · Risk flags (horizontal chips) ────────────────────────────────
    render_insights(insights)

    # ── 3 · Analysis row: breakdown (left) + cashflow (right) ────────────
    section(f"{sec_num(3)} · Score Breakdown & Monthly Cashflow")
    col_sb, col_cf = st.columns([1, 1.6], gap="medium")
    with col_sb:
        st.markdown(
            '<div class="panel-title" style="margin-bottom:0.7rem;">Signal breakdown</div>',
            unsafe_allow_html=True,
        )
        st.caption("Hover a row to see explanation · Score 0–100 per signal")
        render_score_breakdown(score_result)
    with col_cf:
        st.markdown(
            '<div class="panel-title" style="margin-bottom:0.7rem;">Monthly cashflow</div>',
            unsafe_allow_html=True,
        )
        render_monthly_cashflow(metrics, months)

    # ── 4 · Category spend ────────────────────────────────────────────────
    section(f"{sec_num(4)} · Spend by Category")
    render_category_chart(metrics)

    # ── 5 · Transactions ledger ───────────────────────────────────────────
    section(f"{sec_num(5)} · Transactions Ledger")
    render_transactions_table(transactions)

    # ── 6 · Credit memo + Export ─────────────────────────────────────────
    section(f"{sec_num(6)} · Credit Memo")
    render_narrative(metrics, score_result, insights, statement_period)

    section(f"{sec_num(7)} · Export")
    render_download(
        transactions, metrics, score_result, insights,
        statement_period, filename_stem,
    )


# ==============================================================================
# Single-file mode (the existing flow, unchanged behaviourally)
# ==============================================================================


def main() -> None:
    masthead()

    st.markdown(
        """
        <div class="disclaimer-banner">
            <strong>Not a credit score.</strong> This is a cash-flow health
            check based on a single bank statement. It does not use bureau
            data (CIBIL, Experian, etc.), does not see other accounts or
            credit cards, and does not measure total indebtedness. Use it as
            an analyst aid alongside a full bureau pull and underwriter review
            — never as a standalone lending decision.
        </div>
        """,
        unsafe_allow_html=True,
    )

    render_unified_flow()


if __name__ == "__main__":
    main()
