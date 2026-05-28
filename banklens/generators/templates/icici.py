"""
ICICI bank statement template.

Recreates the visual structure of an ICICI Bank "DETAILED STATEMENT":
  - "ICICI Bank" orange/red wordmark logo top-left
  - "DETAILED STATEMENT" centered title to the right
  - Branch / Account-Number / Date-range key-value list
  - 8-column transaction table:
      S.No | Value Date | Transaction Date | Cheque Number
        | Transaction Remarks | Withdrawal Amount (INR)
        | Deposit Amount (INR) | Balance (INR)
  - Date format: dd/mm/yyyy
  - Header row in light grey, body rows uncoloured with thin grid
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
ICICI_ORANGE = HexColor("#F37920")
ICICI_RED    = HexColor("#B12028")
GRID         = HexColor("#888888")
HEAD_BG      = HexColor("#F0F0F0")
INK          = HexColor("#000000")
MUTED        = HexColor("#3C3C3C")

# ── Column geometry (left edges, absolute) ────────────────────────────────────
# 8 columns totaling 186 mm:
#   S.No: 8mm | Value Date: 18mm | Txn Date: 18mm | Cheque No: 32mm
#   Remarks: 50mm | Withdrawal: 20mm | Deposit: 20mm | Balance: 20mm
_CX = {
    "sno":     L_MAR + 1*mm,
    "vdate":   L_MAR + 9*mm,
    "tdate":   L_MAR + 28*mm,
    "chq":     L_MAR + 47*mm,
    "remarks": L_MAR + 80*mm,
    "wdr":     L_MAR + 132*mm,
    "dep":     L_MAR + 152*mm,
    "bal":     L_MAR + 172*mm,
}
_CR = {
    "wdr":  L_MAR + 150*mm,
    "dep":  L_MAR + 170*mm,
    "bal":  R_MAR - 1*mm,
}

_ROW_LINE_H  = 4.0 * mm
_ROW_PAD_TOP = 1.6 * mm
_ROW_PAD_BOT = 1.4 * mm
_FONT_ROW    = 7.4
_REMARK_WRAP = 32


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
        return "0.00"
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


class ICICITemplate(BankTemplate):
    BANK_NAME = "ICICI BANK"
    BANK_ID   = "icici"
    SUPPORTS_VALUE_DATE = True

    def fmt_date(self, d) -> str:
        return d.strftime("%d/%m/%Y")

    def fmt_amount(self, amount: float) -> str:
        return _fmt_inr(amount)

    def page_margins(self) -> dict:
        return {"top": 10, "bottom": 18, "left": 12, "right": 12}

    # ── Header ────────────────────────────────────────────────────────────────

    def render_header(self, c: Canvas, holder: AccountHolder,
                      meta: StatementMeta, page_num: int) -> float:
        # Logo top-left
        self._draw_logo(c, L_MAR, PAGE_H - 10*mm)

        # "DETAILED STATEMENT" centered
        c.setFillColor(INK)
        c.setFont("Helvetica-Bold", 12)
        c.drawCentredString(PAGE_W / 2, PAGE_H - 18*mm, "DETAILED STATEMENT")

        # Account search-style key-value block (matches reference)
        self._draw_account_block(c, holder, meta, PAGE_H - 28*mm)

        # Table headers
        tbl_top = PAGE_H - 80*mm
        self._draw_table_header(c, tbl_top)

        return tbl_top - 6.5*mm

    def _draw_logo(self, c: Canvas, x: float, top_y: float) -> None:
        """ICICI Bank wordmark — orange "ICICI" in italic + grey "Bank"."""
        c.setFillColor(ICICI_ORANGE)
        c.setFont("Helvetica-BoldOblique", 18)
        c.drawString(x, top_y - 5*mm, "ICICI")

        c.setFillColor(MUTED)
        c.setFont("Helvetica", 11)
        c.drawString(x + 26*mm, top_y - 5*mm, "Bank")
        c.setFillColor(INK)

    def _draw_account_block(self, c: Canvas, holder: AccountHolder,
                              meta: StatementMeta, top_y: float) -> None:
        """
        Two-column key-value block matching ICICI reference layout.
        Left:  Search / Account Number / Transaction Date / etc.
        """
        c.setFillColor(INK)
        c.setFont("Helvetica", 8.5)

        rows_left = [
            ("Search",                   ""),
            ("Account Number",           f"XXXXXXXX{holder.account_no[-4:]}"
                                          f" - {holder.name.replace('MR. ','').replace('MS. ','')}"),
            ("Transaction Date from",    holder.open_date.replace('/','/')),
            ("Transaction in Portal",    "Today"),
            ("Advanced Search",          ""),
            ("Amount from",              "NA      to     NA"),
            ("Cheque number from",       "NA      to     NA"),
            ("Transaction remarks",      "NA"),
            ("Transaction type",         "All"),
            ("Transactions List",        f"- {holder.name.replace('MR. ','').replace('MS. ','')}-"),
        ]

        # Period info on right side
        rows_right = [
            ("Account Branch",  holder.branch_name),
            ("IFSC",            holder.ifsc),
            ("Period",          f"{self.fmt_date(meta.period_from)} to "
                                 f"{self.fmt_date(meta.period_to)}"),
            ("Email",           holder.email),
        ]

        y_left = top_y
        for label, value in rows_left:
            c.drawString(L_MAR + 1*mm, y_left, label)
            c.drawString(L_MAR + 38*mm, y_left, value)
            y_left -= 4.2*mm

        y_right = top_y
        for label, value in rows_right:
            c.drawString(L_MAR + 110*mm, y_right, label)
            c.drawString(L_MAR + 140*mm, y_right, ":")
            c.drawString(L_MAR + 143*mm, y_right, str(value))
            y_right -= 4.2*mm

    def _draw_table_header(self, c: Canvas, y: float) -> None:
        h = 7.5*mm
        c.setFillColor(HEAD_BG)
        c.rect(L_MAR, y - h, BODY_W, h, fill=1, stroke=0)
        c.setStrokeColor(GRID)
        c.setLineWidth(0.5)
        c.rect(L_MAR, y - h, BODY_W, h, fill=0, stroke=1)

        # Vertical grid lines for header (ICICI has explicit column dividers)
        for col in ["vdate", "tdate", "chq", "remarks", "wdr", "dep", "bal"]:
            x = _CX[col] - 1*mm
            c.line(x, y, x, y - h)

        c.setFillColor(INK)
        c.setFont("Helvetica-Bold", 6.5)

        # Two-line header — value/transaction date wrap, withdrawal/deposit too
        c.drawString(_CX["sno"],     y - 3*mm, "S No.")
        c.drawString(_CX["vdate"],   y - 3*mm, "Value")
        c.drawString(_CX["vdate"],   y - 6*mm, "Date")
        c.drawString(_CX["tdate"],   y - 3*mm, "Transaction")
        c.drawString(_CX["tdate"],   y - 6*mm, "Date")
        c.drawString(_CX["chq"],     y - 3*mm, "Cheque")
        c.drawString(_CX["chq"],     y - 6*mm, "Number")
        c.drawString(_CX["remarks"], y - 4.5*mm, "Transaction Remarks")
        c.drawRightString(_CR["wdr"], y - 3*mm, "Withdrawal")
        c.drawRightString(_CR["wdr"], y - 6*mm, "Amt (INR)")
        c.drawRightString(_CR["dep"], y - 3*mm, "Deposit")
        c.drawRightString(_CR["dep"], y - 6*mm, "Amt (INR)")
        c.drawRightString(_CR["bal"], y - 3*mm, "Balance")
        c.drawRightString(_CR["bal"], y - 6*mm, "(INR)")

    # ── Body row ──────────────────────────────────────────────────────────────

    def render_row(self, c: Canvas, txn: Transaction,
                   y: float, row_idx: int) -> float:
        remark_lines = _wrap(txn.description, _REMARK_WRAP)
        n_lines = max(len(remark_lines), 1)
        row_h   = n_lines * _ROW_LINE_H + _ROW_PAD_TOP + _ROW_PAD_BOT

        # ICICI doesn't use alternating fills — just thin grid lines
        c.setStrokeColor(GRID)
        c.setLineWidth(0.3)

        # Row outline (sides + bottom)
        c.line(L_MAR, y, L_MAR, y - row_h)
        c.line(R_MAR, y, R_MAR, y - row_h)
        c.line(L_MAR, y - row_h, R_MAR, y - row_h)

        # Vertical grid lines between columns
        for col in ["vdate", "tdate", "chq", "remarks", "wdr", "dep", "bal"]:
            x = _CX[col] - 1*mm
            c.line(x, y, x, y - row_h)

        # Cell text
        c.setFillColor(INK)
        c.setFont("Helvetica", _FONT_ROW)
        text_y = y - _ROW_PAD_TOP - _ROW_LINE_H * 0.7

        c.drawString(_CX["sno"],   text_y, str(row_idx + 1))
        c.drawString(_CX["vdate"], text_y, self.fmt_date(txn.value_date or txn.date))
        c.drawString(_CX["tdate"], text_y, self.fmt_date(txn.date))
        c.drawString(_CX["chq"],   text_y, txn.ref_no[:14] if txn.ref_no else "-")

        for i, ln in enumerate(remark_lines):
            c.drawString(_CX["remarks"], text_y - i*_ROW_LINE_H, ln)

        if txn.debit > 0:
            c.drawRightString(_CR["wdr"], text_y, self.fmt_amount(txn.debit))
        else:
            c.drawRightString(_CR["wdr"], text_y, "0.00")
        if txn.credit > 0:
            c.drawRightString(_CR["dep"], text_y, self.fmt_amount(txn.credit))
        else:
            c.drawRightString(_CR["dep"], text_y, "0.00")
        c.drawRightString(_CR["bal"], text_y, self.fmt_amount(txn.balance))

        return y - row_h

    # ── Summary footer ────────────────────────────────────────────────────────

    def render_summary_footer(self, c: Canvas, meta: StatementMeta,
                               y: float) -> None:
        y -= 6*mm
        c.setFont("Helvetica-Bold", 9)
        c.setFillColor(INK)
        c.drawString(L_MAR + 5*mm, y, "TRANSACTION TOTAL :")
        c.drawRightString(_CR["wdr"], y, self.fmt_amount(meta.total_debits))
        c.drawRightString(_CR["dep"], y, self.fmt_amount(meta.total_credits))

        y -= 6*mm
        c.drawString(L_MAR + 5*mm, y, "CLOSING BALANCE :")
        c.drawRightString(_CR["bal"], y, self.fmt_amount(meta.closing_balance))

        # Legends footer (matches the reference long text block at the bottom)
        y_legend = 28*mm
        c.setFont("Helvetica-Bold", 7.5)
        c.drawString(L_MAR, y_legend, "Legends used in Account Statement")
        c.setFont("Helvetica", 6.5)
        legends = [
            "BIL - Internet Bill payment       NEFT - National Electronic Funds Transfer",
            "IMPS - Immediate Payment Service  UPI - Unified Payments Interface",
            "ACH - Automated Clearing House    NACH - National Automated Clearing House",
            "POS - Point of Sale (Card)        ATM - Automated Teller Machine withdrawal",
            "RTGS - Real Time Gross Settlement INF - Internal Funds Transfer",
        ]
        for i, line in enumerate(legends):
            c.drawString(L_MAR, y_legend - (i+1)*3.5*mm, line)

        # Generated date
        gen_str = datetime.now().strftime("%d/%m/%Y %H:%M")
        c.setFont("Helvetica-Oblique", 7)
        c.drawRightString(R_MAR, 6*mm,
            f"Generated on {gen_str}  |  This is a computer generated statement.")
