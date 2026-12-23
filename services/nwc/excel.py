"""Excel databook for CapCurve. Blue = input, black = same-sheet formula, green = cross-sheet link."""
import io

from openpyxl import Workbook
from openpyxl.styles import Font

from services.net_debt.excel import BLUE, BLACK, GREEN, MONEY, _put

DAYS = "(365/12)"


def _head(ws, labels, widths):
    for c, (label, w) in enumerate(zip(labels, widths), 1):
        ws.cell(row=1, column=c, value=label).font = Font(bold=True)
        ws.column_dimensions[ws.cell(row=1, column=c).column_letter].width = w
    ws.freeze_panes = "B2"


def build(data):
    a = data["analysis"]
    series = a["series"]
    wb = Workbook()
    ws = wb.active
    ws.title = "Monthly"
    _head(ws, ["Month", "Revenue", "COGS", "Trade receivables", "Inventory", "Trade payables", "Other current assets",
               "Other current liabilities", "NWC", "Rolling 12m average", "DSO", "DIO", "DPO", "Flagged"],
          [10, 11, 11, 16, 11, 14, 18, 20, 11, 18, 8, 8, 8, 28])
    flagged = {f["month"]: f["kind"].replace("_", " ") for f in a["flags"]}
    for r, row in enumerate(series, 2):
        _put(ws, r, 1, row["month"])
        for c, key in enumerate(("revenue", "cogs", "receivables", "inventory", "payables", "other_ca", "other_cl"), 2):
            _put(ws, r, c, round(row[key], 3), MONEY)
        _put(ws, r, 9, f"=D{r}+E{r}+G{r}-F{r}-H{r}", MONEY)
        if r >= 13:
            _put(ws, r, 10, f"=AVERAGE(I{r - 11}:I{r})", MONEY)
        lo = max(2, r - 2)
        window = f"(ROWS(B{lo}:B{r})*{DAYS})"
        _put(ws, r, 11, f"=D{r}/SUM(B{lo}:B{r})*{window}", "0.0")
        _put(ws, r, 12, f"=E{r}/SUM(C{lo}:C{r})*{window}", "0.0")
        _put(ws, r, 13, f"=F{r}/SUM(C{lo}:C{r})*{window}", "0.0")
        _put(ws, r, 14, flagged.get(row["month"], ""))
    n = len(series) + 1

    sz = wb.create_sheet("Seasonality")
    _head(sz, ["Calendar month", "Seasonal index (as reported)", "Seasonal index (anomalies removed)"], [16, 28, 32])
    for m in range(1, 13):
        _put(sz, m + 1, 1, m)
        _put(sz, m + 1, 2, round(a["seasonality"]["raw"]["index"][str(m)] if str(m) in a["seasonality"]["raw"]["index"]
                                 else a["seasonality"]["raw"]["index"][m], 3), MONEY)
        _put(sz, m + 1, 3, round(a["seasonality"]["normalised"]["index"][str(m)] if str(m) in a["seasonality"]["normalised"]["index"]
                                 else a["seasonality"]["normalised"]["index"][m], 3), MONEY)
    _put(sz, 15, 1, "Structural seasonality")
    _put(sz, 15, 2, "Yes" if a["seasonality"]["normalised"]["structural"] else "No")

    pg = wb.create_sheet("Peg")
    _head(pg, ["Candidate", "Amount", "% of LTM revenue", "Note"], [46, 14, 18, 70])
    _put(pg, 2, 1, "Simple 12-month average")
    _put(pg, 2, 2, f"=AVERAGE(Monthly!I{n - 11}:I{n})", MONEY)
    _put(pg, 3, 1, "Simple 24-month average")
    _put(pg, 3, 2, f"=AVERAGE(Monthly!I{n - 23}:I{n})", MONEY)
    for i, key in ((4, "norm12"), (5, "completion")):
        c = next(c for c in a["peg"]["candidates"] if c["key"] == key)
        _put(pg, i, 1, c["label"])
        _put(pg, i, 2, round(c["value"], 3), MONEY)
    for i, c in enumerate(a["peg"]["candidates"], 2):
        _put(pg, i, 3, f"=B{i}/SUM(Monthly!B{n - 11}:B{n})", "0.0%")
        _put(pg, i, 4, c["note"])
    _put(pg, 7, 1, "Proposed peg", bold=True)
    rec = next(i for i, c in enumerate(a["peg"]["candidates"], 2) if c["key"] == a["peg"]["recommended"])
    _put(pg, 7, 2, f"=B{rec}", MONEY, bold=True)
    _put(pg, 8, 1, "Range low")
    _put(pg, 8, 2, "=MIN(B2:B5)", MONEY)
    _put(pg, 9, 1, "Range high")
    _put(pg, 9, 2, "=MAX(B2:B5)", MONEY)
    _put(pg, 10, 1, "Latest month NWC")
    _put(pg, 10, 2, f"=Monthly!I{n}", MONEY)
    _put(pg, 11, 1, "Latest NWC above / (below) peg")
    _put(pg, 11, 2, "=B10-B7", MONEY)
    _put(pg, 13, 1, "Amounts in GBP '000. Normalised rows are values from the analysis (flagged months interpolated); the rest are formulas.")

    out = io.BytesIO()
    wb.save(out)
    out.seek(0)
    return out
