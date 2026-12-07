"""DealScout Excel databook. Blue = value from the ledger or typed in, black =
same-sheet formula, green = cross-sheet formula. Uploaded text is always written as
text, so nothing in a ledger can become a live formula."""
import io

import openpyxl
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from flask import send_file

from services.dealscout_fdd.db import ADJUSTMENT_TYPE_LABELS

MONEY = '#,##0;(#,##0);"–"'
SOURCE_LABELS = {"rule": "Keyword rule", "ai": "Claude", "manual": "Manual"}
SHEET_NAMES = {"p0": "LTM", "p1": "Prior_12m", "all": "All_months"}


def _text(ws, row, col, value, bold=False, wrap=False):
    cell = ws.cell(row=row, column=col, value=ILLEGAL_CHARACTERS_RE.sub("", str(value if value is not None else "")))
    cell.data_type = "s"
    cell.font = Font(bold=bold)
    cell.alignment = Alignment(vertical="top", wrap_text=wrap)


def _number(ws, row, col, value, fmt=MONEY, bold=False):
    cell = ws.cell(row=row, column=col, value=value)
    if isinstance(value, str):  # a formula written by this module
        color = "008000" if "!" in value else "000000"
    else:
        color = "0000FF"
    cell.font = Font(color=color, bold=bold)
    cell.number_format = fmt


def _header(ws, row, labels, widths):
    for col, (label, width) in enumerate(zip(labels, widths), 1):
        _text(ws, row, col, label, bold=True)
        ws.cell(row=row, column=col).fill = PatternFill("solid", fgColor="F3E7CE")
        ws.column_dimensions[get_column_letter(col)].width = width


def _adjustment_sheet(wb, adjustments, dates):
    ws = wb.create_sheet("Adjustments")
    _header(ws, 1, ["Date", "Account", "Type", "Proposed by", "Description", "EBITDA effect",
                    "Included (Yes/No)", "Rationale"], [12, 28, 32, 14, 48, 16, 18, 70])
    rows = {}
    for r, a in enumerate(adjustments, 2):
        rows[a["id"]] = r
        _text(ws, r, 1, dates.get(a["transaction_id"], ""))
        _text(ws, r, 2, a["account_name"])
        _text(ws, r, 3, ADJUSTMENT_TYPE_LABELS.get(a["adjustment_type"], a["adjustment_type"]))
        _text(ws, r, 4, SOURCE_LABELS.get(a["source"], a["source"]))
        _text(ws, r, 5, a["label"], wrap=True)
        _number(ws, r, 6, a["impact_amount"])
        _text(ws, r, 7, "Yes" if a["included"] else "No")
        _text(ws, r, 8, a.get("rationale"), wrap=True)
    ws.freeze_panes = "A2"
    return rows


def _statement_sheet(wb, deal, period, rows, adjustment_rows):
    ws = wb.create_sheet(SHEET_NAMES.get(period["key"], f"Period_{period['key']}"))
    _text(ws, 1, 1, f"{deal['name']}: EBITDA statement, {period['label']} (GBP)", bold=True)
    _header(ws, 2, ["Line", "Reported", "Change", "Adjusted"], [46, 18, 18, 18])
    r, section, members, totals = 3, [], {}, {}

    def total_formula(col, key):
        if key in ("revenue", "cogs", "opex"):
            cells = members.get(key, [])
            return "=" + (f"SUM({col}{cells[0]}:{col}{cells[-1]})" if cells else "0")
        if key == "gross_profit":
            return f"={col}{totals['revenue']}+{col}{totals['cogs']}"
        extra = f"+{col}{totals['unallocated']}" if "unallocated" in totals else ""
        return f"={col}{totals['gross_profit']}+{col}{totals['opex']}{extra}"

    for row in rows:
        if row["kind"] == "header":
            _text(ws, r, 1, row["label"], bold=True)
            section = []
        else:
            bold = row["kind"] == "total"
            _text(ws, r, 1, row["label"], bold=bold)
            if row["kind"] == "total":
                totals[row["key"]] = r
                if row["key"] in ("revenue", "cogs", "opex"):
                    members[row["key"]] = section
                _number(ws, r, 2, total_formula("B", row["key"]), bold=True)
                _number(ws, r, 3, total_formula("C", row["key"]), bold=True)
            else:
                if row["kind"] == "account":
                    section.append(r)
                else:
                    totals["unallocated"] = r
                _number(ws, r, 2, round(row["reported"], 2))
                parts = [f'IF(Adjustments!G{n}="Yes",Adjustments!F{n},0)'
                         for n in (adjustment_rows[a["id"]] for a in row["items"])]
                _number(ws, r, 3, "=" + "+".join(parts) if parts else "=0")
            _number(ws, r, 4, f"=B{r}+C{r}", bold=bold)
        r += 1
    ws.freeze_panes = "B3"
    return ws.title, totals


def export_fdd_report(deal, views, adjustments, dates, concentration, tieouts):
    """views: [(period, statement rows)], latest first. tieouts: {period label: figures}."""
    wb = openpyxl.Workbook()
    wb.remove(wb.active)
    adjustment_ws_rows = _adjustment_sheet(wb, adjustments, dates)
    sheets = {p["label"]: _statement_sheet(wb, deal, p, rows, adjustment_ws_rows) for p, rows in views}

    if concentration:
        ws = wb.create_sheet("Customers_LTM")
        _header(ws, 1, ["Customer", "Revenue", "% of customer revenue"], [34, 18, 22])
        for r, c in enumerate(concentration, 2):
            _text(ws, r, 1, c["customer"])
            _number(ws, r, 2, c["revenue"])
            _number(ws, r, 3, c["pct_of_total"] / 100, "0.0%")

    if tieouts:
        ws = wb.create_sheet("Reconciliation")
        _header(ws, 1, ["Period / line", "Per ledger", "Per accounts", "Difference", "Accounts source"],
                [40, 18, 18, 18, 46])
        r = 2
        for label, figures in tieouts.items():
            if label not in sheets:
                continue
            name, totals = sheets[label]
            _text(ws, r, 1, label, bold=True)
            _text(ws, r, 5, figures["source"])
            r += 1
            for title, key, sign in (("Revenue", "revenue", 1), ("Cost of sales", "cogs", -1),
                                     ("Operating expenses", "opex", -1)):
                _text(ws, r, 1, title)
                _number(ws, r, 2, f"={'-' if sign < 0 else ''}{name}!B{totals[key]}")
                _number(ws, r, 3, figures[key])
                _number(ws, r, 4, f"=B{r}-C{r}")
                r += 1

    # statements first, supporting schedules after
    wb.move_sheet("Adjustments", offset=len(views))
    wb.active = 0
    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    safe_name = "".join(c if c.isalnum() or c in " -_" else "_" for c in (deal.get("name") or "deal"))
    return send_file(
        buf, as_attachment=True, download_name=f"DealScout_{safe_name}_databook.xlsx",
        mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )
