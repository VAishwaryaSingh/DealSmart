"""One synthetic company for the whole demo: Project Birch, a UK manufacturer. Writes, in GBP:

- mock_data/birch_gl.csv: monthly general ledger Jan 2024 to Dec 2025. Annual revenue, cost of sales and
  the three operating cost accounts add up exactly to the P&L lines of sample_trial_balance_hidden.csv.
- mock_data/sample_nwc_36m.csv: 36 months of balance sheet data in GBP '000. Revenue and COGS are the ledger's
  monthly totals; December 2024 and December 2025 receivables, inventory, payables, prepayments and the
  accruals/PAYE/VAT lines equal the trial balance, so NWC ties at both year ends.

Built in: a seasonal peak in Q4, stock built before the peak, a December collection push with stretched
payables every year (window dressing), a large customer paying late in May 2025, and seeded QoE items.
"""
import csv
from datetime import date
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
rng = np.random.default_rng(11)

SEASON = {1: -.12, 2: -.10, 3: -.02, 4: 0.0, 5: .02, 6: .03, 7: -.03, 8: -.06, 9: .04, 10: .11, 11: .15, 12: .08}
REVENUE = {2023: 12_200_000, 2024: 13_100_000, 2025: 14_200_000}
COGS = {2023: 8_000_000, 2024: 8_300_000, 2025: 8_900_000}
COGS_SPLIT = {"Cost of Goods Sold": {2024: 5_800_000, 2025: 6_200_000}, "Direct Labor - COGS": {2024: 2_500_000, 2025: 2_700_000}}
OPEX = {"Salaries and Wages": {2024: 2_450_000, 2025: 2_600_000}, "Rent Expense": {2024: 470_000, 2025: 480_000},
        "Utilities Expense": {2024: 210_000, 2025: 220_000}, "Professional Fees": {2024: 190_000, 2025: 250_000}}
BELOW = {"Depreciation Expense": {2024: 250_000, 2025: 260_000}, "Interest Expense": {2024: 210_000, 2025: 180_000},
         "Income Tax Expense": {2024: 340_000, 2025: 380_000}}
DOMINANT = "Meridian Logistics"
CUSTOMERS = [DOMINANT, "Northfield Packaging", "Cascade Retail Partners", "Beacon Health Systems", "Union Fabrication",
             "Silverline Distribution", "Harbor Point Engineering", "Redwood Building Supplies", "Pinnacle Foodservice",
             "Atlas Freight Solutions", "Coastal Materials", "Vantage Facilities", "Granite Ridge Holdings",
             "Summit Retail Group", "Ferrous Metal Works"]
LATE = {"Granite Ridge Holdings": 15, "Ferrous Metal Works": 18}      # first month index (0 = Jan 2024)
CHURNED = {"Summit Retail Group": 10, "Coastal Materials": 14}        # last month index

# amounts in GBP, signed as the ledger shows them (revenue positive); they sit inside the account totals
ANOMALIES = [
    (date(2025, 3, 14), "Professional Fees", "Legal fees - Meridian Logistics contract claim, one-off", 120_000, None),
    (date(2025, 1, 31), "Salaries and Wages", "Owner discretionary bonus - non-market compensation", 60_000, None),
    (date(2024, 7, 1), "Salaries and Wages", "Employee severance - Line 3 closure, one-time restructuring", 75_000, None),
    (date(2025, 2, 28), "Rent Expense", "Rent paid to Owner Holdings Ltd - related party, above market rate", 40_000, None),
    (date(2025, 1, 31), "Product Sales Revenue", "Prior year revenue true-up adjustment, backdated entry", 45_000, DOMINANT),
    (date(2024, 6, 5), "Professional Fees", "Insurance payout - business interruption claim", -30_000, None),
]


def split(total, weights):
    """Whole pence in proportion to weights, adding up exactly to total."""
    w = np.array(weights, float)
    parts = np.floor(total * w / w.sum()).astype(np.int64)
    parts[int(np.argmax(w))] += total - parts.sum()
    return parts.tolist()


def month_weights(year):
    return [(1 + SEASON[m]) * (1 + 0.004 * (m - 6.5)) * (1 + rng.normal(0, .015)) for m in range(1, 13)]


def anomaly_sum(year, account=None, revenue=False):
    return sum(round(a[3] * 100) for a in ANOMALIES if a[0].year == year and (a[1] == account if account else
               (a[1] in ("Product Sales Revenue",) if revenue else True)))


def build_ledger():
    pence = 100
    rows, monthly_rev, monthly_cogs = [], {}, {}
    rev_weights = {y: month_weights(y) for y in REVENUE}
    for year in (2024, 2025):
        regular = REVENUE[year] * pence - anomaly_sum(year, revenue=True)
        months = split(regular, rev_weights[year])
        for m, amount in enumerate(months, 1):
            idx = (year - 2024) * 12 + m - 1
            active = [c for c in CUSTOMERS if not (c in LATE and idx < LATE[c]) and not (c in CHURNED and idx > CHURNED[c])]
            w = np.array([0.30 if c == DOMINANT else 0 for c in active], float)
            others = rng.uniform(.03, .09, len(active))
            others[active.index(DOMINANT)] = 0
            w = w + others / others.sum() * 0.70
            for cust, cust_amount in zip(active, split(amount, w)):
                n = int(rng.integers(2, 5))
                for part in split(cust_amount, rng.uniform(.85, 1.15, n)):
                    account = "Product Sales Revenue" if rng.random() < .85 else "Service Revenue"
                    rows.append((date(year, m, int(rng.integers(1, 28))), account, f"Invoice - {cust}", part / pence, cust))
        for account, by_year in COGS_SPLIT.items():
            for m, amount in enumerate(split(by_year[year] * pence, [a * (1 + rng.normal(0, .02)) for a in months]), 1):
                rows.append((date(year, m, int(rng.integers(1, 28))), account, f"{account} - {year}-{m:02d}", amount / pence, None))
        for account, by_year in OPEX.items():
            total = by_year[year] * pence - anomaly_sum(year, account)
            for m, amount in enumerate(split(total, [1 + rng.normal(0, .04) for _ in range(12)]), 1):
                rows.append((date(year, m, int(rng.integers(1, 28))), account, f"{account} - {year}-{m:02d}", amount / pence, None))
        for account, by_year in BELOW.items():
            for m, amount in enumerate(split(by_year[year] * pence, [1] * 12), 1):
                rows.append((date(year, m, 28), account, f"{account} - {year}-{m:02d}", amount / pence, None))
    for d, account, text, amount, cust in ANOMALIES:
        rows.append((d, account, text, amount, cust))
    rng.shuffle(rows)
    return rows, rev_weights


def monthly_series(rows, rev_weights):
    """Revenue and COGS per month in GBP '000 for 36 months; the last 24 come from the ledger itself."""
    rev, cogs = [], []
    y23 = np.array(split(REVENUE[2023] * 100, rev_weights[2023])) / 100 / 1000
    rev += list(y23)
    cogs += list(y23 * COGS[2023] / REVENUE[2023] * (1 + rng.normal(0, .006, 12)))
    for year in (2024, 2025):
        for m in range(1, 13):
            r = sum(a for d, acc, _, a, _ in rows if d.year == year and d.month == m and acc in ("Product Sales Revenue", "Service Revenue"))
            c = sum(a for d, acc, _, a, _ in rows if d.year == year and d.month == m and acc in COGS_SPLIT)
            rev.append(r / 1000)
            cogs.append(c / 1000)
    return rev, cogs


def balances(rev, cogs):
    """Balance sheet series in GBP '000 that equal the trial balance at December 2024 and December 2025."""
    n = 36
    months = [(2023 + i // 12, i % 12 + 1) for i in range(n)]
    dec = {23: (2024, 12), 35: (2025, 12)}
    tb = {23: dict(ar=2100, inv=850, ap=1500, oca=120, ocl=690), 35: dict(ar=2350, inv=900, ap=1650, oca=140, ocl=745)}
    build = {7: .04, 8: .09, 9: .15, 10: .17, 11: .08, 12: -.06, 1: -.08, 2: -.05}
    prev = [rev[0]] + rev[:-1]
    base_ar = [.55 * rev[i] + .45 * prev[i] for i in range(n)]

    def interp(key, raw_at):
        a, b = raw_at(23), raw_at(35)
        return np.interp(range(n), [11, 23, 35], [a * .93, a, b])

    f_ar = interp("ar", lambda i: tb[i]["ar"] / (base_ar[i] * .82))
    L_inv = interp("inv", lambda i: tb[i]["inv"] / ((1 + build[12]) * .97))
    k_ap = interp("ap", lambda i: tb[i]["ap"] / (cogs[i] * 1.12))
    oca = np.interp(range(n), [11, 23, 35], [110, 120, 140])
    ocl = np.interp(range(n), [11, 23, 35], [640, 690, 745])
    out = []
    for i, (y, m) in enumerate(months):
        ar = base_ar[i] * f_ar[i] * (1 + rng.normal(0, .012))
        inv = L_inv[i] * (1 + build.get(m, 0)) * (1 + rng.normal(0, .01))
        ap = cogs[i] * k_ap[i] * (1 + rng.normal(0, .015))
        if m == 12:
            ar *= .82; ap *= 1.12; inv *= .97
        if (y, m) == (2025, 5):
            ar += 500                                    # a large customer pays a month late
        row = dict(ar=ar, inv=inv, ap=ap, oca=oca[i] + rng.normal(0, 3), ocl=ocl[i] * (1 + rng.normal(0, .01)))
        if i in tb:
            row = dict(tb[i])
        out.append(row)
    return months, out


def main():
    rows, rev_weights = build_ledger()
    gl = ROOT / "mock_data" / "birch_gl.csv"
    with open(gl, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["Date", "Account", "Description", "Amount", "Customer"])
        for d, account, text, amount, cust in sorted(rows, key=lambda r: r[0]):
            w.writerow([d.isoformat(), account, text, f"{amount:.2f}", cust or ""])
    rev, cogs = monthly_series(rows, rev_weights)
    months, bal = balances(rev, cogs)
    nwc = ROOT / "mock_data" / "sample_nwc_36m.csv"
    with open(nwc, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["Month", "Revenue", "COGS", "Trade receivables", "Inventory", "Trade payables",
                    "Other current assets", "Other current liabilities"])
        for (y, m), r, c, b in zip(months, rev, cogs, bal):
            w.writerow([f"{y}-{m:02d}", round(r, 1), round(c, 1), round(b["ar"], 1), round(b["inv"], 1), round(b["ap"], 1),
                        round(b["oca"], 1), round(b["ocl"], 1)])
    print("wrote", gl.name, len(rows), "rows;", nwc.name)


if __name__ == "__main__":
    main()
