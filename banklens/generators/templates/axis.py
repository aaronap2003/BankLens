"""
Axis Bank statement template.

Recreates the visual structure of an Axis Bank "Statement of Account":
  - "AXIS BANK" red+blue logo top-right
  - Account holder details box top-left
  - "Self Service Banking" promo block on right (cosmetic)
  - "SUMMARY OF ACCOUNTS HELD UNDER CUSTOMER ID xxxxxxxx" centered title
  - Relationship summary mini-table (Savings / Current / FD etc.)
  - Account-specific block: "STATEMENT FOR A/C : <account>  BETWEEN <from> to <to>"
  - 7-column transaction table:
      Tran Date | Narration | Cheque No. | Value Date | Withdrawals | Deposits | Balance
  - Date format: dd-mm-yyyy
"""
from __future__ import annotations

from datetime import datetime
from reportlab.lib.units import mm
from reportlab.lib.pagesizes import A4
from reportlab.lib.colors import HexColor
from reportlab.pdfgen.canvas import Canvas

from ..base import BankTemplate, AccountHolder, StatementMeta, Transaction


# ── Page geometry ─────────────────────────────────────────────────────────────
PAGE_W, PAGE_H = A4
L_MAR = 12 * mm
R_MAR = PAGE_W - 12 * mm
BODY_W = R_MAR - L_MAR

# ── Brand colours ─────────────────────────────────────────────────────────────
AXIS_RED   = HexColor("#9D1B26")
AXIS_BLUE  = HexColor("#0E3B5E")
GRID       = HexColor("#444444")
INK        = HexColor("#000000")
MUTED      = HexColor("#3C3C3C")

# ── Column geometry ──────────────────────────────────────────────────────────
# 7-col table totalling 186 mm:
#   Tran Date  : 18mm | Narration : 65mm | Cheque No : 15mm | Value Date : 18mm
#   Withdrawal : 22mm | Deposit   : 22mm | Balance   : 26mm
_CX = {
    "tdate":  L_MAR + 1*mm,
    "narr":   L_MAR + 18*mm,
    "chq":    L_MAR + 84*mm,
    "vdate":  L_MAR + 102*mm,
    "wdr":    L_MAR + 122*mm,    # right-aligned to _CR["wdr"]
    "dep":    L_MAR + 144*mm,
    "bal":    L_MAR + 166*mm,
}
_CR = {
    "wdr": L_MAR + 142*mm,
    "dep": L_MAR + 164*mm,
    "bal": R_MAR - 1*mm,
}

_ROW_LINE_H  = 4.0 * mm
_ROW_PAD_TOP = 1.5 * mm
_ROW_PAD_BOT = 1.5 * mm
_FONT_ROW    = 7.5
_NARR_WRAP   = 38


def _wrap(text: str, max_ch: int) -> list[str]:
    if len(text) <= max_ch:
        return [text]
    words, lines, cur = text.split(" "), [], ""
    for w in words:
        if len(cur) + len(w) + (1 if cur else 0) <= max_ch:
            cur = (cur + " " + w).strip()
        else:
            if cur:
                lines.append(cur)
            while len(w) > max_ch:
                lines.append(w[:max_ch])
                w = w[max_ch:]
            cur = w
    if cur:
        lines.append(cur)
    return lines or [text]


def _fmt_inr(amount: float) -> str:
    if amount == 0:
        return ""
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
    if rest:
        groups.insert(0, rest)
    return sign + ",".join(groups) + "," + last3 + "." + decimal


class AxisTemplate(BankTemplate):
    BANK_NAME = "AXIS BANK"
    BANK_ID   = "axis"
    SUPPORTS_VALUE_DATE = True

    def fmt_date(self, d) -> str:
        return d.strftime("%d-%m-%Y")

    def fmt_amount(self, amount: float) -> str:
        return _fmt_inr(amount)

    def page_margins(self) -> dict:
        return {"top": 10, "bottom": 18, "left": 12, "right": 12}

    # ── Header ────────────────────────────────────────────────────────────────

    def render_header(self, c: Canvas, holder: AccountHolder,
                      meta: StatementMeta, page_num: int) -> float:
        # Top-left: holder block
        self._draw_holder_block(c, holder, PAGE_H - 14*mm)

        # Top-right: AXIS BANK logo
        self._draw_logo(c, R_MAR - 35*mm, PAGE_H - 14*mm)

        # "SUMMARY OF ACCOUNTS HELD UNDER CUSTOMER ID xxxxxxx" centered title
        c.setFillColor(INK)
        c.setFont("Helvetica-Bold", 9)
        c.drawCentredString(PAGE_W / 2, PAGE_H - 50*mm,
            f"SUMMARY OF ACCOUNTS HELD UNDER CUSTOMER ID {holder.cust_id}")

        # Mini relationship summary table (matches reference)
        self._draw_relationship_summary(c, holder, meta, PAGE_H - 56*mm)

        # Statement-for block above the table
        period_y = PAGE_H - 92*mm
        c.setStrokeColor(GRID)
        c.setLineWidth(0.4)
        c.rect(L_MAR, period_y - 4*mm, BODY_W, 8*mm, fill=0, stroke=1)
        c.setFont("Helvetica", 8.5)
        c.drawString(L_MAR + 2*mm, period_y - 1.5*mm,
            f"STATEMENT FOR A/C : {holder.account_no}    BETWEEN  "
            f"{self.fmt_date(meta.period_from)}    to    {self.fmt_date(meta.period_to)}")

        # Sub-header block
        c.setFont("Helvetica", 7.5)
        sub_y = period_y - 8*mm
        c.drawString(L_MAR + 2*mm, sub_y, f"Scheme : SAPPM")
        c.drawString(L_MAR + 70*mm, sub_y, f"Joint Holder Name :")
        sub_y -= 4*mm
        c.drawString(L_MAR + 2*mm, sub_y, f"Lien Amount : 0.00")
        c.drawString(L_MAR + 70*mm, sub_y, f"Nomination : NOMINATION REGISTERED")
        sub_y -= 4*mm
        c.drawString(L_MAR + 2*mm, sub_y, f"IFSC Code : {holder.ifsc}")
        c.drawString(L_MAR + 70*mm, sub_y, f"Nominee Name : NARAYANARAO")
        sub_y -= 4*mm
        c.drawString(L_MAR + 2*mm, sub_y, f"MICR Code : {holder.micr}")

        # Table header
        tbl_top = sub_y - 4*mm
        self._draw_table_header(c, tbl_top)
        return tbl_top - 7*mm

    def _draw_logo(self, c: Canvas, x: float, top_y: float) -> None:
        # Red diamond shape
        c.setFillColor(AXIS_RED)
        c.setFont("Helvetica-Bold", 17)
        c.drawString(x, top_y - 4*mm, "AXIS BANK")
        # Underline accent
        c.setStrokeColor(AXIS_RED)
        c.setLineWidth(1.5)
        c.line(x, top_y - 5*mm, x + 33*mm, top_y - 5*mm)
        c.setFillColor(INK)

    def _draw_holder_block(self, c: Canvas, holder: AccountHolder,
                            top_y: float) -> None:
        c.setFillColor(INK)
        c.setFont("Helvetica", 8.5)
        ly = top_y
        c.drawString(L_MAR, ly, holder.name)
        ly -= 4*mm
        c.setFont("Helvetica", 8)
        for line in holder.address_lines:
            c.drawString(L_MAR, ly, line)
            ly -= 3.5*mm
        c.drawString(L_MAR, ly, holder.city)
        ly -= 3.5*mm
        c.drawString(L_MAR, ly, f", {holder.state}")
        ly -= 3.5*mm
        c.drawString(L_MAR, ly, "INDIA")
        ly -= 4*mm
        c.drawString(L_MAR, ly, f"PIN :  400001")
        ly -= 3.5*mm
        c.drawString(L_MAR, ly, f"Phone No :")
        ly -= 3.5*mm
        c.drawString(L_MAR, ly, f"Email   :  {holder.email}")

    def _draw_relationship_summary(self, c: Canvas, holder: AccountHolder,
                                     meta: StatementMeta, top_y: float) -> None:
        """The "Relationship Summary" mini-table on page 1."""
        # Caption
        c.setFont("Helvetica-Bold", 8)
        c.drawString(L_MAR + 2*mm, top_y, "Relationship Summary as on")
        c.drawString(L_MAR + 50*mm, top_y, datetime.now().strftime("%d %B %Y"))

        y = top_y - 5*mm
        c.setStrokeColor(GRID)
        c.setLineWidth(0.4)

        # Two side-by-side mini-tables
        col_w = (BODY_W - 4*mm) / 2
        # Left
        c.rect(L_MAR, y - 18*mm, col_w, 18*mm, fill=0, stroke=1)
        c.setFont("Helvetica-Bold", 7.5)
        c.drawString(L_MAR + 2*mm, y - 3*mm, "Bank Account")
        c.drawString(L_MAR + 30*mm, y - 3*mm, "CRN")
        c.drawString(L_MAR + 60*mm, y - 3*mm, "Amount")
        c.line(L_MAR, y - 4*mm, L_MAR + col_w, y - 4*mm)
        c.setFont("Helvetica", 7.5)
        c.drawString(L_MAR + 2*mm, y - 8*mm, "Savings")
        c.drawString(L_MAR + 30*mm, y - 8*mm, "INR")
        c.drawRightString(L_MAR + col_w - 2*mm, y - 8*mm,
                          self.fmt_amount(meta.opening_balance))
        c.drawString(L_MAR + 2*mm, y - 12*mm, "Current")
        c.drawString(L_MAR + 30*mm, y - 12*mm, "INR")
        c.drawRightString(L_MAR + col_w - 2*mm, y - 12*mm, "0.00")
        c.drawString(L_MAR + 2*mm, y - 16*mm, "Fixed Deposit")
        c.drawString(L_MAR + 30*mm, y - 16*mm, "INR")
        c.drawRightString(L_MAR + col_w - 2*mm, y - 16*mm, "0.00")

        # Right
        rx = L_MAR + col_w + 4*mm
        c.rect(rx, y - 18*mm, col_w, 18*mm, fill=0, stroke=1)
        c.setFont("Helvetica-Bold", 7.5)
        c.drawString(rx + 2*mm, y - 3*mm, "Other Account")
        c.drawString(rx + 30*mm, y - 3*mm, "CRN")
        c.drawString(rx + 60*mm, y - 3*mm, "Outstanding Amount")
        c.line(rx, y - 4*mm, rx + col_w, y - 4*mm)
        c.setFont("Helvetica", 7.5)
        c.drawString(rx + 2*mm, y - 8*mm, "Loan Against Share")
        c.drawString(rx + 30*mm, y - 8*mm, "INR")
        c.drawRightString(rx + col_w - 2*mm, y - 8*mm, "0.00")
        c.drawString(rx + 2*mm, y - 12*mm, "Loan Against Deposit")
        c.drawString(rx + 30*mm, y - 12*mm, "INR")
        c.drawRightString(rx + col_w - 2*mm, y - 12*mm, "0.00")
        c.drawString(rx + 2*mm, y - 16*mm, "Overdraft Account/s")
        c.drawString(rx + 30*mm, y - 16*mm, "INR")
        c.drawRightString(rx + col_w - 2*mm, y - 16*mm, "0.00")

    def _draw_table_header(self, c: Canvas, y: float) -> None:
        h = 6*mm
        c.setStrokeColor(GRID)
        c.setLineWidth(0.5)
        c.rect(L_MAR, y - h, BODY_W, h, fill=0, stroke=1)

        # Vertical column dividers
        for col in ["narr", "chq", "vdate", "wdr", "dep", "bal"]:
            x = _CX[col] - 1*mm
            c.line(x, y, x, y - h)

        c.setFillColor(INK)
        c.setFont("Helvetica-Bold", 7.5)
        mid = y - h/2
        c.drawString(_CX["tdate"], mid - 2.5, "Tran Date")
        c.drawString(_CX["narr"],  mid - 2.5, "Narration")
        c.drawString(_CX["chq"],   mid - 2.5, "Cheque No.")
        c.drawString(_CX["vdate"], mid - 2.5, "Value Date")
        c.drawRightString(_CR["wdr"], mid - 2.5, "Withdrawals")
        c.drawRightString(_CR["dep"], mid - 2.5, "Deposits")
        c.drawRightString(_CR["bal"], mid - 2.5, "Balance")

    # ── Body row ──────────────────────────────────────────────────────────────

    def render_row(self, c: Canvas, txn: Transaction,
                   y: float, row_idx: int) -> float:
        narr_lines = _wrap(txn.description, _NARR_WRAP)
        n_lines = max(len(narr_lines), 1)
        row_h   = n_lines * _ROW_LINE_H + _ROW_PAD_TOP + _ROW_PAD_BOT

        c.setStrokeColor(GRID)
        c.setLineWidth(0.3)
        # Row outline
        c.line(L_MAR, y, L_MAR, y - row_h)
        c.line(R_MAR, y, R_MAR, y - row_h)
        c.line(L_MAR, y - row_h, R_MAR, y - row_h)
        # Vertical column dividers
        for col in ["narr", "chq", "vdate", "wdr", "dep", "bal"]:
            x = _CX[col] - 1*mm
            c.line(x, y, x, y - row_h)

        c.setFillColor(INK)
        c.setFont("Helvetica", _FONT_ROW)
        text_y = y - _ROW_PAD_TOP - _ROW_LINE_H * 0.7

        c.drawString(_CX["tdate"], text_y, self.fmt_date(txn.date))
        for i, ln in enumerate(narr_lines):
            c.drawString(_CX["narr"], text_y - i*_ROW_LINE_H, ln)
        c.drawString(_CX["chq"],   text_y, txn.ref_no[:10] if txn.ref_no else "-")
        c.drawString(_CX["vdate"], text_y,
                     self.fmt_date(txn.value_date or txn.date))
        if txn.debit > 0:
            c.drawRightString(_CR["wdr"], text_y, self.fmt_amount(txn.debit))
        if txn.credit > 0:
            c.drawRightString(_CR["dep"], text_y, self.fmt_amount(txn.credit))
        c.drawRightString(_CR["bal"], text_y, self.fmt_amount(txn.balance))

        return y - row_h

    # ── Summary footer ────────────────────────────────────────────────────────

    def render_summary_footer(self, c: Canvas, meta: StatementMeta,
                               y: float) -> None:
        y -= 6*mm
        c.setStrokeColor(GRID)
        c.setLineWidth(0.4)
        c.rect(L_MAR, y - 12*mm, BODY_W, 12*mm, fill=0, stroke=1)

        c.setFillColor(INK)
        c.setFont("Helvetica-Bold", 8)
        c.drawString(L_MAR + 2*mm, y - 3*mm, "TRANSACTION TOTAL :")
        c.drawRightString(_CR["wdr"], y - 3*mm,
                          self.fmt_amount(meta.total_debits))
        c.drawRightString(_CR["dep"], y - 3*mm,
                          self.fmt_amount(meta.total_credits))

        c.drawString(L_MAR + 2*mm, y - 8*mm, "CLOSING BALANCE :")
        c.drawRightString(_CR["bal"], y - 8*mm,
                          self.fmt_amount(meta.closing_balance))

        # Footer band
        y_footer = 25*mm
        c.setFont("Helvetica-Bold", 7)
        c.setFillColor(AXIS_BLUE)
        c.drawString(L_MAR, y_footer, "IMPORTANT MESSAGE")
        c.setFillColor(INK)
        c.setFont("Helvetica", 6.5)
        for i, ln in enumerate([
            "Service Tax Code :  AAACU2414KST001",
            "Unless the constituent notifies the bank immediately of any discrepancy "
            "found by him in this statement of Account, it will be taken that he has "
            "found the account",
            "correct. The closing balance as shown/displayed includes not only the "
            "credit balance and / or overdraft limit, but also funds which are under "
            "clearing. It excludes",
            "the amount marked as lien, if any. Hence the closing balance displayed "
            "may not be the effective available balance. For any further clarifications, "
            "please contact",
            "the Branch.",
            'TDS shall be applicable for interest earned above Rs.10,000/- during the '
            'Financial Year.',
            "This is a system generated output and requires no signature",
        ]):
            c.drawString(L_MAR, y_footer - (i+1)*3*mm, ln)
