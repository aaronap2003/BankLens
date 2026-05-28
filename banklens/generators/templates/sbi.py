"""
SBI Bank statement template.

Recreates the visual structure of a standard SBI Account Statement:
  - "State Bank of India" wordmark logo
  - Account holder details + branch info
  - 6-column table:
      Date | Details | Ref No./Cheque No | Debit | Credit | Balance
  - Date format: dd MMM yyyy (e.g. "01 Aug 2024")
"""
from __future__ import annotations

from datetime import datetime
from reportlab.lib.units import mm
from reportlab.lib.pagesizes import A4
from reportlab.lib.colors import HexColor
from reportlab.pdfgen.canvas import Canvas

from ..base import BankTemplate, AccountHolder, StatementMeta, Transaction


PAGE_W, PAGE_H = A4
L_MAR = 12 * mm
R_MAR = PAGE_W - 12 * mm
BODY_W = R_MAR - L_MAR

SBI_BLUE   = HexColor("#1A237E")
SBI_PURPLE = HexColor("#6A1B9A")
GRID       = HexColor("#888888")
INK        = HexColor("#000000")
HEAD_BG    = HexColor("#E8EAF6")

# 6 cols totalling 186mm:
#   Date: 22mm | Details: 78mm | Ref: 28mm | Debit: 18mm | Credit: 18mm | Bal: 22mm
_CX = {
    "date":    L_MAR + 1*mm,
    "details": L_MAR + 23*mm,
    "ref":     L_MAR + 102*mm,
    "debit":   L_MAR + 130*mm,
    "credit":  L_MAR + 148*mm,
    "balance": L_MAR + 166*mm,
}
_CR = {
    "debit":   L_MAR + 148*mm,
    "credit":  L_MAR + 166*mm,
    "balance": R_MAR - 1*mm,
}

_ROW_LINE_H  = 4.0 * mm
_ROW_PAD_TOP = 1.5 * mm
_ROW_PAD_BOT = 1.5 * mm
_FONT_ROW    = 7.5
_DETAIL_WRAP = 42


def _wrap(text: str, max_ch: int) -> list[str]:
    if len(text) <= max_ch:
        return [text]
    words, lines, cur = text.split(" "), [], ""
    for w in words:
        if len(cur) + len(w) + (1 if cur else 0) <= max_ch:
            cur = (cur + " " + w).strip()
        else:
            if cur: lines.append(cur)
            while len(w) > max_ch:
                lines.append(w[:max_ch]); w = w[max_ch:]
            cur = w
    if cur: lines.append(cur)
    return lines or [text]


def _fmt_inr(amount: float) -> str:
    if amount == 0:
        return "-"
    sign = "-" if amount < 0 else ""
    amount = abs(amount)
    integer, decimal = f"{amount:.2f}".split(".")
    if len(integer) <= 3:
        return f"{sign}{integer}.{decimal}"
    last3 = integer[-3:]
    rest  = integer[:-3]
    groups = []
    while len(rest) > 2:
        groups.insert(0, rest[-2:])
        rest = rest[:-2]
    if rest: groups.insert(0, rest)
    return sign + ",".join(groups) + "," + last3 + "." + decimal


class SBITemplate(BankTemplate):
    BANK_NAME = "STATE BANK OF INDIA"
    BANK_ID   = "sbi"
    SUPPORTS_VALUE_DATE = False

    def fmt_date(self, d) -> str:
        return d.strftime("%d %b %Y").upper()

    def fmt_amount(self, amount: float) -> str:
        return _fmt_inr(amount)

    def page_margins(self) -> dict:
        return {"top": 10, "bottom": 18, "left": 12, "right": 12}

    def render_header(self, c: Canvas, holder: AccountHolder,
                      meta: StatementMeta, page_num: int) -> float:
        # Logo
        c.setFillColor(SBI_BLUE)
        c.setFont("Helvetica-Bold", 14)
        c.drawString(L_MAR, PAGE_H - 13*mm, "State Bank of India")
        c.setFont("Helvetica-Oblique", 8)
        c.setFillColor(SBI_PURPLE)
        c.drawString(L_MAR, PAGE_H - 17*mm, "The Banker to Every Indian")
        c.setFillColor(INK)

        # Page no top right
        c.setFont("Helvetica", 8)
        c.drawRightString(R_MAR, PAGE_H - 13*mm, f"Page {page_num}")

        # Title
        c.setFont("Helvetica-Bold", 11)
        c.drawCentredString(PAGE_W/2, PAGE_H - 24*mm, "Account Statement")

        # Account block — two-column key:value
        c.setFont("Helvetica", 8.5)
        rows = [
            ("Account Name",     holder.name),
            ("Account Number",   holder.account_no),
            ("Account Type",     "Savings"),
            ("Branch",           holder.branch_name),
            ("IFS Code",         holder.ifsc),
            ("MICR Code",        holder.micr),
            ("Statement Period", f"{self.fmt_date(meta.period_from)} to "
                                  f"{self.fmt_date(meta.period_to)}"),
        ]
        ly = PAGE_H - 32*mm
        for label, value in rows:
            c.drawString(L_MAR, ly, f"{label}")
            c.drawString(L_MAR + 38*mm, ly, f": {value}")
            ly -= 4*mm

        # Table header
        tbl_top = PAGE_H - 70*mm
        h = 6*mm
        c.setFillColor(HEAD_BG)
        c.rect(L_MAR, tbl_top - h, BODY_W, h, fill=1, stroke=0)
        c.setStrokeColor(GRID)
        c.setLineWidth(0.4)
        c.rect(L_MAR, tbl_top - h, BODY_W, h, fill=0, stroke=1)
        c.setFillColor(INK)
        c.setFont("Helvetica-Bold", 8)
        mid = tbl_top - h/2
        c.drawString(_CX["date"],    mid - 2.5, "Date")
        c.drawString(_CX["details"], mid - 2.5, "Details")
        c.drawString(_CX["ref"],     mid - 2.5, "Ref No./Cheque No")
        c.drawRightString(_CR["debit"],   mid - 2.5, "Debit")
        c.drawRightString(_CR["credit"],  mid - 2.5, "Credit")
        c.drawRightString(_CR["balance"], mid - 2.5, "Balance")
        return tbl_top - 7*mm

    def render_row(self, c: Canvas, txn: Transaction,
                   y: float, row_idx: int) -> float:
        det_lines = _wrap(txn.description, _DETAIL_WRAP)
        n_lines   = max(len(det_lines), 1)
        row_h     = n_lines * _ROW_LINE_H + _ROW_PAD_TOP + _ROW_PAD_BOT

        c.setStrokeColor(GRID)
        c.setLineWidth(0.3)
        c.line(L_MAR, y - row_h, R_MAR, y - row_h)

        c.setFillColor(INK)
        c.setFont("Helvetica", _FONT_ROW)
        text_y = y - _ROW_PAD_TOP - _ROW_LINE_H * 0.7

        c.drawString(_CX["date"], text_y, self.fmt_date(txn.date))
        for i, ln in enumerate(det_lines):
            c.drawString(_CX["details"], text_y - i*_ROW_LINE_H, ln)
        c.drawString(_CX["ref"], text_y, txn.ref_no[:20] if txn.ref_no else "-")
        c.drawRightString(_CR["debit"],
                          text_y, self.fmt_amount(txn.debit))
        c.drawRightString(_CR["credit"],
                          text_y, self.fmt_amount(txn.credit))
        c.drawRightString(_CR["balance"],
                          text_y, self.fmt_amount(txn.balance))

        return y - row_h

    def render_summary_footer(self, c: Canvas, meta: StatementMeta,
                               y: float) -> None:
        y -= 6*mm
        c.setFont("Helvetica-Bold", 9)
        c.setFillColor(INK)
        c.drawString(L_MAR + 2*mm, y, "Statement Summary :")
        y -= 5*mm
        c.setFont("Helvetica", 8)
        c.drawString(L_MAR + 2*mm, y,
            f"Opening Balance : {self.fmt_amount(meta.opening_balance)}")
        c.drawString(L_MAR + 70*mm, y,
            f"Closing Balance : {self.fmt_amount(meta.closing_balance)}")
        y -= 4*mm
        c.drawString(L_MAR + 2*mm, y,
            f"Total Debits : {self.fmt_amount(meta.total_debits)}  ({meta.dr_count} txns)")
        c.drawString(L_MAR + 70*mm, y,
            f"Total Credits : {self.fmt_amount(meta.total_credits)}  ({meta.cr_count} txns)")

        # Footer
        gen_str = datetime.now().strftime("%d %b %Y %H:%M")
        c.setFont("Helvetica-Oblique", 7)
        c.drawCentredString(PAGE_W/2, 8*mm,
            f"Generated on {gen_str}  |  This is a computer-generated statement.")
