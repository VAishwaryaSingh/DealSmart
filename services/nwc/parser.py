"""Reads a monthly balance sheet file (CSV or Excel) into clean rows. Amounts in GBP '000.

Columns are matched by alias, so "Trade debtors", "AR" or "Receivables" all work. Payables and other
current liabilities are taken as positive amounts whatever sign the file uses.
"""
import io
import re
from datetime import datetime

import pandas as pd

from services.net_debt.schedule import number

MIN_MONTHS, KEEP_MONTHS = 24, 36

ALIASES = dict(
    month=("month", "period", "date", "month end", "month ending", "period end"),
    revenue=("revenue", "sales", "turnover", "net sales", "net revenue"),
    cogs=("cogs", "cost of sales", "cost of goods sold", "cost of revenue", "direct costs"),
    receivables=("trade receivables", "receivables", "accounts receivable", "ar", "trade debtors", "debtors"),
    inventory=("inventory", "inventories", "stock", "stocks"),
    payables=("trade payables", "payables", "accounts payable", "ap", "trade creditors", "creditors"),
    other_ca=("other current assets", "other assets", "prepayments", "prepayments and other"),
    other_cl=("other current liabilities", "other liabilities", "accruals", "accruals and other"),
)
REQUIRED = ("month", "revenue", "cogs", "receivables", "inventory", "payables")
LABELS = dict(month="Month", revenue="Revenue", cogs="COGS", receivables="Trade receivables", inventory="Inventory",
              payables="Trade payables", other_ca="Other current assets", other_cl="Other current liabilities")


def _norm(text):
    return re.sub(r"[^a-z0-9 ]", "", str(text).lower().replace("_", " ").replace("&", "and")).strip()


def _match(header):
    cleaned = [_norm(h) for h in header]
    found = {}
    for key, names in ALIASES.items():
        for name in names:
            if name in cleaned:
                found[key] = cleaned.index(name)
                break
    return found


def _read_table(raw, ext):
    if ext == "csv":
        text = raw.decode("utf-8-sig", errors="replace")
        frame = pd.read_csv(io.StringIO(text), header=None, dtype=str, keep_default_na=False)
    else:
        frame = pd.read_excel(io.BytesIO(raw), header=None, dtype=str, engine="openpyxl").fillna("")
    for i in range(min(10, len(frame))):
        found = _match(list(frame.iloc[i]))
        if all(k in found for k in REQUIRED):
            return found, frame.iloc[i + 1:].reset_index(drop=True)
    missing = [LABELS[k] for k in REQUIRED if k not in _match(list(frame.iloc[0]) if len(frame) else [])]
    raise ValueError("Could not find these columns: " + ", ".join(missing) + ". Download the template for the layout.")


def _month(value):
    text = str(value).strip()
    if not text:
        return None
    if re.fullmatch(r"\d{4}-\d{1,2}", text):
        text += "-01"
    # "Oct-23" and "Oct 2023" are months; pandas would read the first as 23 October of this year
    for fmt in ("%b-%y", "%b %y", "%b-%Y", "%b %Y", "%B-%y", "%B %y", "%B-%Y", "%B %Y"):
        try:
            return datetime.strptime(text, fmt).strftime("%Y-%m")
        except ValueError:
            pass
    stamp = pd.to_datetime(text, errors="coerce", dayfirst=not re.match(r"\d{4}-", text))
    return None if pd.isna(stamp) else stamp.strftime("%Y-%m")


def parse(raw, ext):
    """Returns (rows, notes). rows: list of dicts with month plus the numeric fields. Raises ValueError."""
    try:
        cols, body = _read_table(raw, ext)
    except ValueError:
        raise
    except Exception as exc:
        raise ValueError("Could not read the file. Use the CSV template.") from exc
    rows = {}
    for n, line in body.iterrows():
        month = _month(line.iloc[cols["month"]])
        if month is None:
            if any(str(v).strip() for v in line):
                raise ValueError(f"Row {n + 2}: the month is missing or not a date.")
            continue
        if month in rows:
            raise ValueError(f"The month {month} appears twice.")
        row = dict(month=month)
        for key in LABELS:
            if key == "month":
                continue
            try:
                value = number(line.iloc[cols[key]]) if key in cols else 0.0
            except ValueError:
                raise ValueError(f"Row {n + 2}: {LABELS[key]} must be a number.") from None
            row[key] = abs(value) if key in ("payables", "other_cl") else value
        rows[month] = row
    ordered = [rows[m] for m in sorted(rows)]
    if len(ordered) < MIN_MONTHS:
        raise ValueError(f"Found {len(ordered)} months. At least {MIN_MONTHS} are needed to separate seasonality from trend.")
    periods = pd.PeriodIndex([r["month"] for r in ordered], freq="M")
    gaps = [str(p) for p in pd.period_range(periods[0], periods[-1], freq="M").difference(periods)]
    if gaps:
        raise ValueError("Months are missing: " + ", ".join(gaps[:6]) + (" ..." if len(gaps) > 6 else "") + ".")
    notes = []
    if len(ordered) > KEEP_MONTHS:
        notes.append(f"The file has {len(ordered)} months. The latest {KEEP_MONTHS} were analysed.")
        ordered = ordered[-KEEP_MONTHS:]
    if any(r["revenue"] <= 0 or r["cogs"] <= 0 for r in ordered):
        raise ValueError("Revenue and COGS must be positive in every month; the day counts divide by them.")
    if "other_ca" not in cols and "other_cl" not in cols:
        notes.append("No other current assets or liabilities columns. NWC is trade receivables plus inventory less trade payables.")
    return ordered, notes
