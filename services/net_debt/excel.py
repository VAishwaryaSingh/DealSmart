"""Excel databook with live formulas. Blue = hard-coded input, black = same-sheet
formula, green = cross-sheet link."""
import io

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill

from services.net_debt import schedule

BLUE, BLACK, GREEN = "0000FF", "000000", "008000"
MONEY = '#,##0;(#,##0);"–"'


def _put(ws, row, col, value, fmt=None, bold=False):
    cell = ws.cell(row=row, column=col)
    cell.value = value
    if isinstance(value, str) and value.startswith("="):
        color = GREEN if "!" in value else BLACK
    elif isinstance(value, (int, float)):
        color = BLUE
    else:
        color = BLACK
        if isinstance(value, str):
            cell.data_type = "s"
    cell.font = Font(color=color, bold=bold)
    if fmt:
        cell.number_format = fmt
    return cell


def _text(ws, row, col, value, bold=False):
    """User-supplied text: never interpreted as a formula."""
    cell = ws.cell(row=row, column=col, value=str(value or ""))
    cell.data_type = "s"
    cell.font = Font(bold=bold)


def _head(ws, labels, widths):
    for c, (label, width) in enumerate(zip(labels, widths), 1):
        _text(ws, 1, c, label, bold=True)
        ws.cell(row=1, column=c).fill = PatternFill("solid", fgColor="F3E7CE")
        ws.cell(row=1, column=c).alignment = Alignment(wrap_text=True)
        ws.column_dimensions[chr(64 + c)].width = width
    ws.freeze_panes = "B2"


def build(data):
    s, items = data["settings"], data["items"]
    wb = Workbook()
    inp = wb.active
    inp.title = "Inputs"
    _head(inp, ["Input (£'000)", *s["dates"]], [34, 20, 20, 24])
    labels = [("Post-IFRS 16 EBITDA", s["ebitda_post"]), ("IFRS 16 rent", s["rent"]), ("Cash interest", s["interest"])]
    for r, (label, vals) in enumerate(labels, 2):
        _text(inp, r, 1, label)
        for c, v in enumerate(vals, 2):
            _put(inp, r, c, v, MONEY)
    locked = s["mechanism"] == "locked_box"
    singles = [("EV / EBITDA multiple", s["multiple"], '0.0"x"'), ("Actual NWC", s["nwc_actual"], MONEY),
               ("NWC peg", s["nwc_peg"], MONEY), ("Daily value accrual", s["daily_accrual"] if locked else 0, MONEY),
               ("Days to completion", s["days"] if locked else 0, "0"), ("Leakage", s["leakage"] if locked else 0, MONEY)]
    for r, (label, v, fmt) in enumerate(singles, 5):  # rows 5-10
        _text(inp, r, 1, label)
        _put(inp, r, 4, v, fmt)

    nd = wb.create_sheet("Net_Debt_Bridge")
    _head(nd, ["Line item", "Ref", *s["dates"], "Rationale"], [44, 10, 18, 18, 22, 70])
    base = schedule.build(items, s)
    row, subtotal, lease_rows = 2, {}, []

    def formula_row(label, formulas, bold=True):
        nonlocal row
        _text(nd, row, 1, label, bold)
        for c, f in zip("CDE", formulas):
            _put(nd, row, " CDE".index(c) + 2, f.format(c=c), MONEY, bold)
        row += 1
        return row - 1

    for section, title in schedule.SECTIONS.items():
        _text(nd, row, 1, title, bold=True)
        row += 1
        first = row
        for item in base["rows"][section]:
            _text(nd, row, 1, item["name"])
            _text(nd, row, 2, item["ref"])
            _text(nd, row, 6, item["rationale"])
            for c, v in enumerate(item["values"], 3):
                if item["id"] is None:  # the IFRS 16 reversal links to the lease rows
                    col = "CDE"[c - 3]
                    v = "=-(" + "+".join(f"{col}{n}" for n in lease_rows) + ")"
                _put(nd, row, c, v, MONEY)
            if section == "debt" and item["tag"] == schedule.LEASE:
                lease_rows.append(row)
            row += 1
        body = f"SUM({{c}}{first}:{{c}}{row - 1})" if row > first else "0"
        subtotal[section] = formula_row(f"Total: {title.lower()}", ["=" + body] * 3)
        if section == "cash":
            reported = formula_row("Reported net debt", [f"={{c}}{subtotal['debt']}+{{c}}{subtotal['cash']}"] * 3)
    parts = "+".join(f"{{c}}{subtotal[k]}" for k in ("debt_like", "cash_adj", "cash_like"))
    adjusted = formula_row("Adjusted net debt", [f"={{c}}{reported}+{parts}"] * 3)

    ev = wb.create_sheet("EV_Bridge")
    _head(ev, ["Bridge component", "£'000"], [46, 18])
    ebitda = "=Inputs!D2-Inputs!D3" if s["basis"] == "pre" else "=Inputs!D2"
    lines = [
        (f"EBITDA ({'pre' if s['basis'] == 'pre' else 'post'}-IFRS 16)", ebitda, MONEY),
        ("Headline multiple", "=Inputs!D5", '0.0"x"'),
        ("Headline enterprise value", "=B2*B3", MONEY),
        ("Less: adjusted net debt", f"=-Net_Debt_Bridge!E{adjusted}", MONEY),
        ("Actual NWC", "=Inputs!D6", MONEY),
        ("Normalised target NWC (peg)", "=Inputs!D7", MONEY),
        ("NWC surplus / (shortfall)", "=B6-B7", MONEY),
        ("Implied equity value (100% of shares)", "=B4+B5+B8", MONEY),
        ("Value accrual", "=Inputs!D8*Inputs!D9", MONEY),
        ("Less: leakage", "=-Inputs!D10", MONEY),
        ("Consideration", "=B9+B10+B11", MONEY),
    ]
    for r, (label, f, fmt) in enumerate(lines, 2):
        _text(ev, r, 1, label)
        _put(ev, r, 2, f, fmt)

    ra = wb.create_sheet("Ratios")
    _head(ra, ["Ratio", *s["dates"]], [38, 18, 18, 22])
    n = "Net_Debt_Bridge!{c}"
    for r, label in enumerate((x[0] for x in base["ratios"]), 2):
        _text(ra, r, 1, label)
    for i, (src, out) in enumerate(zip("CDE", "BCD")):
        icol = "BCD"[i]
        post = f"Inputs!{icol}2"
        deal = f"(Inputs!{icol}2-Inputs!{icol}3)" if s["basis"] == "pre" else post
        rep, adj = f"Net_Debt_Bridge!{src}{reported}", f"Net_Debt_Bridge!{src}{adjusted}"
        cash, trap = f"Net_Debt_Bridge!{src}{subtotal['cash']}", f"Net_Debt_Bridge!{src}{subtotal['cash_adj']}"
        formulas = [
            (f"=IF({post}>0,{rep}/{post},\"n/a\")", '0.00"x"'),
            (f"=IF({deal}>0,{adj}/{deal},\"n/a\")", '0.00"x"'),
            (f"=IF(EV_Bridge!B4>0,{adj}/EV_Bridge!B4,\"n/a\")" if i == 2 else "n/a", "0.0%"),
            (f"=IF(Inputs!{icol}4>0,{deal}/Inputs!{icol}4,\"n/a\")", '0.00"x"'),
            (f"=IF({cash}<0,{trap}/-{cash},\"n/a\")", "0.0%"),
            (f"={adj}-{rep}", MONEY),
        ]
        for r, (f, fmt) in enumerate(formulas, 2):
            _put(ra, r, i + 2, f, fmt)

    mp = wb.create_sheet("Mapping")
    _head(mp, ["Ref", "Account", "Net debt", "NWC", "Excluded", "Check"], [12, 40, 12, 12, 12, 12])
    for r, m in enumerate(schedule.mapping_check(data["mapping"], items), 2):
        _text(mp, r, 1, m["ref"])
        _text(mp, r, 2, m["name"])
        for c, key in enumerate(("net_debt", "nwc", "excluded"), 3):
            _text(mp, r, c, "Yes" if m[key] else "No")
            mp.cell(row=r, column=c).font = Font(color=BLUE)
        _put(mp, r, 6, f'=IF(COUNTIF(C{r}:E{r},"Yes")<>1,"ERROR","OK")')

    bs = wb.create_sheet("Buyer_vs_Seller")
    _head(bs, ["Disputed item", "Buyer", "Seller", "Equity at stake"], [44, 14, 14, 18])
    disputed = schedule.negotiation(items)
    for r, d in enumerate(disputed, 2):
        _text(bs, r, 1, d["name"])
        _put(bs, r, 2, d["buyer_value"], MONEY)
        _put(bs, r, 3, d["seller_value"], MONEY)
        _put(bs, r, 4, f"=B{r}-C{r}", MONEY)
    if disputed:
        end = len(disputed) + 1
        _text(bs, end + 1, 1, "Total", True)
        _put(bs, end + 1, 4, f"=SUM(D2:D{end})", MONEY, True)

    if s.get("illustrative"):
        _text(inp, 12, 1, "ILLUSTRATIVE WORKED EXAMPLE: not a real company.", True)
    buffer = io.BytesIO()
    wb.save(buffer)
    buffer.seek(0)
    return buffer
