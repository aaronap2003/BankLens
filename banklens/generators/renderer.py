"""
Statement renderer — bank-agnostic driver for page layout.
"""
from __future__ import annotations

from datetime import date
from reportlab.pdfgen import canvas
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm

from .base import AccountHolder, BankTemplate, StatementMeta, Transaction


def render_statement(
    output_path: str,
    template: BankTemplate,
    holder: AccountHolder,
    transactions: list[Transaction],
    period_from: date,
    period_to: date,
    opening_balance: float,
) -> None:
    c = canvas.Canvas(output_path, pagesize=A4)

    meta = StatementMeta(
        period_from=period_from,
        period_to=period_to,
        opening_balance=opening_balance,
        closing_balance=transactions[-1].balance if transactions else opening_balance,
        dr_count=sum(1 for t in transactions if t.debit > 0),
        cr_count=sum(1 for t in transactions if t.credit > 0),
        total_debits=round(sum(t.debit for t in transactions), 2),
        total_credits=round(sum(t.credit for t in transactions), 2),
    )

    margins  = template.page_margins()
    # Rows stop here to leave room for the summary + footer band
    body_bot = margins["bottom"] * mm + 55 * mm
    # Summary needs at least this much vertical space to render cleanly
    summ_min = margins["bottom"] * mm + 65 * mm

    page_num = 1
    y        = template.render_header(c, holder, meta, page_num)
    row_idx  = 0

    for txn in transactions:
        # Pre-flight: if even a single-line row would go past body_bot, new page
        if y - 10 * mm < body_bot:
            c.showPage()
            page_num += 1
            y       = template.render_header(c, holder, meta, page_num)
            row_idx = 0

        y = template.render_row(c, txn, y, row_idx)
        row_idx += 1

    # Summary needs a clean page if too little space remains
    if y < summ_min:
        c.showPage()
        page_num += 1
        y = template.render_header(c, holder, meta, page_num)

    template.render_summary_footer(c, meta, y)
    c.save()
