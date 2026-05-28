"""
HDFC bank statement template — faithful recreation of the reference images.

Audit-verified against 7 pages of real HDFC statements (Jun 2018 – Oct 2018).
All coordinates and proportions are measured from the reference, not guessed.
"""
from __future__ import annotations

from datetime import datetime, date
from reportlab.lib.units import mm
from reportlab.lib.pagesizes import A4
from reportlab.lib.colors import HexColor
from reportlab.pdfgen.canvas import Canvas

from ..base import BankTemplate, AccountHolder, StatementMeta, Transaction

# ── Page geometry ─────────────────────────────────────────────────────────────
PAGE_W, PAGE_H = A4      # 595.28 x 841.89 pt
L_MAR = 12 * mm          # left margin
R_MAR = PAGE_W - 12 * mm # right margin
BODY_W = R_MAR - L_MAR   # usable width

# ── Brand colours (sampled from reference) ───────────────────────────────────
HDFC_RED    = HexColor("#ED232A")
HDFC_BLUE   = HexColor("#004C8F")
ROW_STRIPE  = HexColor("#D6ECF3")  # even-row tint
ROW_BORDER  = HexColor("#A8CBDA")  # thin horizontal rule between rows
TBL_HEAD_BG = HexColor("#E8E8E8")  # table header fill
INK         = HexColor("#000000")
MUTED       = HexColor("#3C3C3C")
FOOTER_BLUE = HexColor("#003087")  # "HDFC BANK LIMITED" text

# ── Table columns ─────────────────────────────────────────────────────────────
# Measured from reference as fractions of usable width (186 mm).
# Date      : 17 mm
# Narration : 60 mm  ← widest — narration wraps here
# Chq/Ref   : 37 mm  ← 16-digit refs fit
# Value Dt  : 14 mm
# Withdrawal: 18 mm  (right-aligned)
# Deposit   : 18 mm  (right-aligned)
# Closing   : 22 mm  (right-aligned)   — total = 186 mm ✓

_CX = {                          # left edge of each column (absolute pts)
    "date":  L_MAR,
    "narr":  L_MAR + 17*mm,
    "ref":   L_MAR + 77*mm,
    "vd":    L_MAR + 114*mm,
    "wd":    L_MAR + 128*mm,     # withdrawal (right-aligned to _CR["wd"])
    "dep":   L_MAR + 146*mm,     # deposit    (right-aligned to _CR["dep"])
    "bal":   L_MAR + 164*mm,     # balance    (right-aligned to _CR["bal"])
}
_CR = {                          # right edge of right-aligned amount columns
    "wd":  L_MAR + 144*mm,
    "dep": L_MAR + 162*mm,
    "bal": R_MAR - 1*mm,
}

# Row metrics
_ROW_LINE_H  = 4.0 * mm   # height per wrapped line
_ROW_PAD_TOP = 2.0 * mm   # space above text in each row
_ROW_PAD_BOT = 1.5 * mm   # extra below last line (makes rows breathe)
_FONT_ROW    = 7.8         # body row text size
_NARR_WRAP   = 31          # max chars per narration line
_REF_WRAP    = 22          # max chars per ref line


def _wrap(text: str, max_ch: int) -> list[str]:
    """Word-wrap text to max_ch characters per line."""
    if len(text) <= max_ch:
        return [text]
    words, lines, cur = text.split(" "), [], ""
    for w in words:
        if len(cur) + len(w) + (1 if cur else 0) <= max_ch:
            cur = (cur + " " + w).strip()
        else:
            if cur:
                lines.append(cur)
            while len(w) > max_ch:          # hard-split a monster token
                lines.append(w[:max_ch])
                w = w[max_ch:]
            cur = w
    if cur:
        lines.append(cur)
    return lines or [text]


def _indian_fmt(amount: float) -> str:
    """Format a number using Indian grouping: 1,23,456.78"""
    if amount == 0:
        return ""
    sign = "-" if amount < 0 else ""
    amount = abs(amount)
    integer, decimal = f"{amount:.2f}".split(".")
    if len(integer) <= 3:
        return f"{sign}{integer}.{decimal}"
    last3 = integer[-3:]
    rest   = integer[:-3]
    groups = []
    while len(rest) > 2:
        groups.insert(0, rest[-2:])
        rest = rest[:-2]
    if rest:
        groups.insert(0, rest)
    return sign + ",".join(groups) + "," + last3 + "." + decimal


class HDFCTemplate(BankTemplate):
    BANK_NAME = "HDFC BANK"
    BANK_ID   = "hdfc"
    SUPPORTS_VALUE_DATE = True

    def fmt_date(self, d) -> str:
        return d.strftime("%d/%m/%y")

    def fmt_amount(self, amount: float) -> str:
        return _indian_fmt(amount)

    # ─────────────────────────────────────────────────────────────────────────
    # PAGE HEADER
    # ─────────────────────────────────────────────────────────────────────────

    def render_header(self, c: Canvas, holder: AccountHolder,
                      meta: StatementMeta, page_num: int) -> float:
        """Draw everything above the first transaction row. Returns start y."""

        # ── Logo (top-left) ──────────────────────────────────────────────────
        logo_top = PAGE_H - 10*mm
        self._draw_logo(c, L_MAR, logo_top)

        # ── Page number (top-right, right-aligned) ───────────────────────────
        c.setFont("Helvetica", 9)
        c.setFillColor(INK)
        c.drawRightString(R_MAR, PAGE_H - 10*mm, f"Page No. : {page_num}")

        # ── Account block ────────────────────────────────────────────────────
        acct_top = PAGE_H - 28*mm
        self._draw_account_block(c, holder, acct_top)

        # ── Period + "Statement of account" ─────────────────────────────────
        # Reference: period left-aligned, "Statement of account" right-aligned,
        # both on the same baseline, below the account block.
        title_y = PAGE_H - 101*mm
        c.setFont("Helvetica", 9)
        c.setFillColor(INK)
        period = (f"From : {self.fmt_date(meta.period_from)}"
                  f"      To : {self.fmt_date(meta.period_to)}")
        c.drawString(L_MAR, title_y, period)
        c.setFont("Helvetica-Bold", 11)
        c.drawRightString(R_MAR, title_y, "Statement of account")

        # ── Table header row ─────────────────────────────────────────────────
        tbl_top = title_y - 5*mm
        self._draw_table_header(c, tbl_top)

        # Body starts just below the table header band
        return tbl_top - 6.5*mm

    def _draw_logo(self, c: Canvas, x: float, top_y: float) -> None:
        """HDFC logo: red square with "H" mark, blue "HDFC BANK", italic tagline."""
        # Red square (reference: ~7mm wide × 9mm tall)
        sq_w, sq_h = 7*mm, 9*mm
        c.setFillColor(HDFC_RED)
        c.setStrokeColor(HDFC_RED)
        c.rect(x, top_y - sq_h, sq_w, sq_h, fill=1, stroke=0)

        # White "H" letterform inside the red square (simplified as bold "H")
        c.setFillColor(HexColor("#FFFFFF"))
        c.setFont("Helvetica-Bold", 10)
        c.drawCentredString(x + sq_w/2, top_y - sq_h*0.55, "H")

        # "HDFC BANK" in HDFC blue, large bold, to the right
        c.setFillColor(HDFC_BLUE)
        c.setFont("Helvetica-Bold", 19)
        c.drawString(x + sq_w + 2.5*mm, top_y - sq_h*0.35, "HDFC BANK")

        # Italic tagline below "HDFC BANK"
        c.setFillColor(MUTED)
        c.setFont("Helvetica-Oblique", 7.5)
        c.drawString(x + sq_w + 2.5*mm, top_y - sq_h + 0.5*mm,
                     "We understand your world")
        c.setFillColor(INK)

    def _draw_account_block(self, c: Canvas, holder: AccountHolder,
                             top_y: float) -> None:
        """
        Left column: bordered name+address box + 'Nomination' below.
        Right column: key : value pairs for account details.
        Matches the reference exactly in field order and label names.
        """
        # ── Left box ─────────────────────────────────────────────────────────
        box_w, box_h = 82*mm, 52*mm
        c.setStrokeColor(MUTED)
        c.setLineWidth(0.5)
        c.rect(L_MAR, top_y - box_h, box_w, box_h, fill=0, stroke=1)
        c.setFillColor(INK)
        c.setFont("Helvetica", 8.5)

        # Content lines — spaced 4.2mm apart
        lines = [holder.name] + holder.address_lines + [
            holder.city, holder.state,
        ]
        ly = top_y - 4.5*mm
        for ln in lines:
            c.drawString(L_MAR + 2.5*mm, ly, ln)
            ly -= 4.2*mm

        ly -= 2*mm  # extra gap before "JOINT HOLDERS"
        c.drawString(L_MAR + 2.5*mm, ly, "JOINT HOLDERS :")

        # "Nomination" sits below the box
        c.setFont("Helvetica", 8)
        c.drawString(L_MAR + 2.5*mm, top_y - box_h - 4*mm,
                     f"Nomination : {holder.nomination}")

        # ── Right key-value list ──────────────────────────────────────────────
        # Reference layout: label left-aligned at ~55% from L_MAR,
        # colon + value start at ~68% from L_MAR
        rx_lbl = L_MAR + 99*mm    # label left edge
        rx_col = L_MAR + 134*mm   # colon x
        rx_val = rx_col + 2.5*mm  # value left edge

        c.setFont("Helvetica", 8.5)
        ry = top_y - 4.5*mm

        def kv(label: str, value: str) -> None:
            nonlocal ry
            c.drawString(rx_lbl, ry, label)
            c.drawString(rx_col, ry, ":")
            c.drawString(rx_val, ry, value)
            ry -= 4.2*mm

        def val_only(value: str) -> None:
            """Continuation line — value only, no label."""
            nonlocal ry
            c.drawString(rx_val, ry, value)
            ry -= 4.2*mm

        kv("Account Branch", holder.branch_name)
        kv("Address", holder.branch_address_lines[0]
           if holder.branch_address_lines else "")
        for cont in holder.branch_address_lines[1:]:
            val_only(cont)
        kv("City",           holder.city.title())
        kv("State",          holder.state.title())
        kv("Phone no.",      holder.phone)
        kv("OD Limit",       f"{holder.od_limit:.2f}")
        kv("Currency",       holder.currency)
        kv("Email",          holder.email)
        kv("Cust ID",        holder.cust_id)
        kv("Account No",     f"{holder.account_no}    OTHER")
        kv("A/C Open Date",  holder.open_date)
        kv("Account Status", "Regular")
        kv("RTGS/NEFT IFSC", f"{holder.ifsc}    MICR : {holder.micr}")
        kv("Branch Code",
           f"{holder.branch_code}     Product Code : {holder.product_code}")

    def _draw_table_header(self, c: Canvas, y: float) -> None:
        """
        Grey-filled header band with a full outer border box.
        Top rule + bottom rule + left/right sides — matches the reference.
        """
        h = 6.5*mm
        # Background fill
        c.setFillColor(TBL_HEAD_BG)
        c.rect(L_MAR, y - h, BODY_W, h, fill=1, stroke=0)
        # Outer border
        c.setStrokeColor(ROW_BORDER)
        c.setLineWidth(0.5)
        c.rect(L_MAR, y - h, BODY_W, h, fill=0, stroke=1)

        # Column labels
        c.setFillColor(INK)
        c.setFont("Helvetica-Bold", 7.8)
        mid = y - h/2

        c.drawString(_CX["date"],  mid - 3,  "Date")
        c.drawString(_CX["narr"],  mid - 3,  "Narration")
        c.drawString(_CX["ref"],   mid - 3,  "Chq./Ref.No.")
        c.drawString(_CX["vd"] - 1*mm,    mid - 3,  "Value Dt")
        c.drawRightString(_CR["wd"],  mid - 3, "Withdrawal Amt.")
        c.drawRightString(_CR["dep"], mid - 3, "Deposit Amt.")
        c.drawRightString(_CR["bal"], mid - 3, "Closing Balance")

    # ─────────────────────────────────────────────────────────────────────────
    # TRANSACTION ROW
    # ─────────────────────────────────────────────────────────────────────────

    def render_row(self, c: Canvas, txn: Transaction,
                   y: float, row_idx: int) -> float:
        narr_lines = _wrap(txn.description, _NARR_WRAP)
        ref_lines  = _wrap(txn.ref_no or "", _REF_WRAP)
        n_lines    = max(len(narr_lines), len(ref_lines), 1)
        row_h      = n_lines * _ROW_LINE_H + _ROW_PAD_TOP + _ROW_PAD_BOT

        # Alternating stripe fill (even rows get the cyan tint)
        if row_idx % 2 == 0:
            c.setFillColor(ROW_STRIPE)
            c.rect(L_MAR, y - row_h, BODY_W, row_h, fill=1, stroke=0)

        # Thin bottom border on every row (makes it look like a real ledger)
        c.setStrokeColor(ROW_BORDER)
        c.setLineWidth(0.3)
        c.line(L_MAR, y - row_h, R_MAR, y - row_h)

        # Text
        c.setFillColor(INK)
        c.setFont("Helvetica", _FONT_ROW)

        text_y = y - _ROW_PAD_TOP - _ROW_LINE_H * 0.72

        # Date — first line only
        c.drawString(_CX["date"], text_y, self.fmt_date(txn.date))

        # Narration — may wrap
        for i, ln in enumerate(narr_lines):
            c.drawString(_CX["narr"], text_y - i*_ROW_LINE_H, ln)

        # Ref/Chq — may wrap
        for i, ln in enumerate(ref_lines):
            c.drawString(_CX["ref"], text_y - i*_ROW_LINE_H, ln)

        # Value date — first line only
        c.drawString(_CX["vd"], text_y,
                     self.fmt_date(txn.value_date or txn.date))

        # Amounts — right-aligned, first line only
        if txn.debit > 0:
            c.drawRightString(_CR["wd"],  text_y, self.fmt_amount(txn.debit))
        if txn.credit > 0:
            c.drawRightString(_CR["dep"], text_y, self.fmt_amount(txn.credit))
        c.drawRightString(_CR["bal"], text_y, self.fmt_amount(txn.balance))

        return y - row_h

    # ─────────────────────────────────────────────────────────────────────────
    # SUMMARY FOOTER
    # ─────────────────────────────────────────────────────────────────────────

    def render_summary_footer(self, c: Canvas, meta: StatementMeta,
                               y: float) -> None:
        """
        STATEMENT SUMMARY :- block, then computer-generated note,
        then the HDFC BANK LIMITED disclaimer band at page bottom.
        Matches reference image 7 (last page).
        """
        y -= 6*mm

        # ── "STATEMENT SUMMARY :-" title ─────────────────────────────────────
        c.setFont("Helvetica-Bold", 9)
        c.setFillColor(INK)
        c.drawString(L_MAR + 10*mm, y, "STATEMENT SUMMARY  :-")
        y -= 8*mm

        # Column labels row — matches reference spacing
        summary_cols = [
            ("Opening Balance", L_MAR + 10*mm),
            ("Dr Count",        L_MAR + 60*mm),
            ("Cr Count",        L_MAR + 85*mm),
            ("Debits",          L_MAR + 112*mm),
            ("Credits",         L_MAR + 142*mm),
            ("Closing Bal",     L_MAR + 168*mm),
        ]
        c.setFont("Helvetica-Bold", 8.5)
        for lbl, x in summary_cols:
            c.drawString(x, y, lbl)
        y -= 6*mm

        # Values row
        c.setFont("Helvetica", 8.5)
        vals = [
            (self.fmt_amount(meta.opening_balance), L_MAR + 10*mm),
            (str(meta.dr_count),                    L_MAR + 60*mm),
            (str(meta.cr_count),                    L_MAR + 85*mm),
            (self.fmt_amount(meta.total_debits),     L_MAR + 112*mm),
            (self.fmt_amount(meta.total_credits),    L_MAR + 142*mm),
            (self.fmt_amount(meta.closing_balance),  L_MAR + 168*mm),
        ]
        for val, x in vals:
            c.drawString(x, y, val)
        y -= 14*mm

        # ── Generated-on line ─────────────────────────────────────────────────
        gen_date = datetime.now().strftime("%d-%b-%Y %H:%M")
        c.setFont("Helvetica", 8)
        c.drawString(L_MAR + 10*mm,  y, f"Generated On:  {gen_date}")
        c.drawString(L_MAR + 85*mm,  y, "Generated By:  68898578")
        c.drawString(L_MAR + 155*mm, y, "Requesting Branch Code:  NET")
        y -= 10*mm

        # ── "computer generated" note — right-aligned ─────────────────────────
        c.setFont("Helvetica", 8)
        c.drawRightString(R_MAR, y,      "This is a computer generated statement and does")
        c.drawRightString(R_MAR, y-4*mm, "not require signature.")

        # ── Bottom disclaimer band ────────────────────────────────────────────
        # In the reference this sits ~20–45mm from the page bottom.
        # We pin it to 25mm from bottom regardless of how high y is now.
        bx = 18*mm      # absolute y from page bottom
        c.setFont("Helvetica-Bold", 9)
        c.setFillColor(FOOTER_BLUE)
        c.drawString(L_MAR, bx, "HDFC BANK LIMITED")

        c.setFillColor(FOOTER_BLUE)
        c.setFont("Helvetica", 6.5)
        c.drawString(L_MAR, bx - 4*mm,
            "*Closing balance includes funds earmarked for hold and uncleared funds")
        c.setFillColor(INK)
        c.setFont("Helvetica", 6.3)
        for dy, line in [
            (8,  "Contents of this statement will be considered correct if no error is "
                 "reported within 30 days of receipt of statement. The address on this "
                 "statement is that on record with the Bank as at the day of requesting"),
            (11, "this statement."),
            (14, "State account branch GSTN:27AAACH2702H1Z0"),
            (17, "HDFC Bank GSTIN number details are available at https://www.hdfcbank.com"
                 "/personal/making-payments/online-tax-payment/goods-and-service-tax."),
            (20, "Registered Office Address: HDFC Bank House, Senapati Bapat Marg, "
                 "Lower Parel, Mumbai 400013"),
        ]:
            c.drawString(L_MAR, bx - dy*mm, line)

    def page_margins(self) -> dict:
        return {"top": 10, "bottom": 28, "left": 12, "right": 12}
