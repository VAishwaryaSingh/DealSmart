"""Generates mock General Ledger files for testing DealScout FDD.

Produces three files in mock_data/:
- sample_gl_clean.csv: standard headers, single Amount column, ~24 months, 15 customers,
  one customer skewed to ~35% of revenue, and seeded QoE-taxonomy anomalies.
- sample_gl_messy_headers.xlsx: same underlying data, renamed/nonstandard headers.
- sample_gl_debit_credit.csv: same data, split Debit/Credit columns, no Customer column.
"""
import numpy as np
import pandas as pd
from pathlib import Path
from datetime import date

rng = np.random.default_rng(42)

OUT_DIR = Path(__file__).resolve().parent.parent / "mock_data"
OUT_DIR.mkdir(exist_ok=True)

MONTHS = pd.period_range("2023-07", periods=24, freq="M")

CUSTOMERS = [
    "Meridian Industrial Group", "Northfield Logistics", "Cascade Retail Partners",
    "Beacon Health Systems", "Union Manufacturing Co", "Silverline Distribution",
    "Harbor Point Enterprises", "Redwood Consulting", "Pinnacle Foodservice",
    "Atlas Freight Solutions", "Coastal Materials Inc", "Vantage Business Services",
    "Granite Ridge Holdings", "Summit Retail Group", "Ferrous Metal Works",
]
DOMINANT_CUSTOMER = "Meridian Industrial Group"
NEW_LATE_CUSTOMERS = {"Granite Ridge Holdings": 15, "Ferrous Metal Works": 18}  # first-seen month index
CHURNED_CUSTOMERS = {"Summit Retail Group": 10, "Coastal Materials Inc": 14}  # last-seen month index

OPEX_ACCOUNTS = [
    "Salaries and Wages", "Rent Expense", "Utilities Expense", "Marketing and Advertising",
    "Office Supplies", "Professional Fees", "Insurance Expense", "Software Subscriptions",
    "Travel Expense", "Repairs and Maintenance", "General and Administrative Expense",
]
COGS_ACCOUNTS = ["Cost of Goods Sold", "Direct Labor - COGS", "Subcontractor Costs - COGS"]
REVENUE_ACCOUNTS = ["Service Revenue", "Product Sales Revenue", "Consulting Fees Revenue"]


def gen_revenue_rows():
    rows = []
    for m_idx, period in enumerate(MONTHS):
        active_customers = list(CUSTOMERS)
        for cust, first_month in NEW_LATE_CUSTOMERS.items():
            if m_idx < first_month:
                active_customers.remove(cust)
        for cust, last_month in CHURNED_CUSTOMERS.items():
            if m_idx > last_month and cust in active_customers:
                active_customers.remove(cust)

        for cust in active_customers:
            base = 42000 if cust == DOMINANT_CUSTOMER else rng.uniform(6000, 18000)
            growth = 1 + 0.012 * m_idx if cust == DOMINANT_CUSTOMER else 1 + rng.uniform(-0.01, 0.02) * m_idx
            n_txns = rng.integers(2, 5)
            for _ in range(n_txns):
                amt = round(base * growth / n_txns * rng.uniform(0.85, 1.15), 2)
                day = int(rng.integers(1, 28))
                account = rng.choice(REVENUE_ACCOUNTS, p=[0.5, 0.3, 0.2])
                rows.append({
                    "Date": date(period.year, period.month, day),
                    "Account": account,
                    "Description": f"Invoice - {cust}",
                    "Amount": amt,
                    "Customer": cust,
                })
    return rows


def gen_recurring_expense_rows():
    rows = []
    for period in MONTHS:
        for account in OPEX_ACCOUNTS:
            base = {
                "Salaries and Wages": 38000, "Rent Expense": 9500, "Utilities Expense": 2100,
                "Marketing and Advertising": 4200, "Office Supplies": 900, "Professional Fees": 3100,
                "Insurance Expense": 1800, "Software Subscriptions": 2600, "Travel Expense": 1400,
                "Repairs and Maintenance": 1100, "General and Administrative Expense": 2300,
            }[account]
            amt = round(base * rng.uniform(0.92, 1.08), 2)
            day = int(rng.integers(1, 28))
            rows.append({
                "Date": date(period.year, period.month, day), "Account": account,
                "Description": f"{account} - {period}", "Amount": amt, "Customer": None,
            })
        for account in COGS_ACCOUNTS:
            base = {"Cost of Goods Sold": 21000, "Direct Labor - COGS": 14000, "Subcontractor Costs - COGS": 6000}[account]
            amt = round(base * rng.uniform(0.9, 1.1), 2)
            day = int(rng.integers(1, 28))
            rows.append({
                "Date": date(period.year, period.month, day), "Account": account,
                "Description": f"{account} - {period}", "Amount": amt, "Customer": None,
            })
        for account, amt in [("Depreciation Expense", 3200), ("Amortization Expense", 900),
                              ("Interest Expense", 1500), ("Income Tax Expense", 4800)]:
            rows.append({
                "Date": date(period.year, period.month, 28), "Account": account,
                "Description": f"{account} - {period}", "Amount": round(amt * rng.uniform(0.95, 1.05), 2),
                "Customer": None,
            })
    return rows


SEEDED_ANOMALIES = [
    {"Date": date(2024, 3, 14), "Account": "Professional Fees",
     "Description": "Legal fees - one-off restructuring settlement", "Amount": 85000, "Customer": None},
    {"Date": date(2024, 6, 5), "Account": "General and Administrative Expense",
     "Description": "Insurance payout - business interruption claim", "Amount": -120000, "Customer": None},
    {"Date": date(2023, 11, 20), "Account": "Rent Expense",
     "Description": "Rent paid to Owner Holdings LLC - related party, above market rate", "Amount": 6000, "Customer": None},
    {"Date": date(2024, 1, 10), "Account": "Salaries and Wages",
     "Description": "Owner discretionary bonus - non-market compensation", "Amount": 45000, "Customer": None},
    {"Date": date(2023, 9, 30), "Account": "General and Administrative Expense",
     "Description": "COVID-19 furlough (CJRS) grant income", "Amount": -38000, "Customer": None},
    {"Date": date(2024, 4, 22), "Account": "General and Administrative Expense",
     "Description": "FX gain on EUR contract settlement", "Amount": -19500, "Customer": None},
    {"Date": date(2023, 8, 31), "Account": "Consulting Fees Revenue",
     "Description": "Prior year revenue true-up adjustment, backdated entry", "Amount": 27000, "Customer": DOMINANT_CUSTOMER},
    {"Date": date(2024, 2, 15), "Account": "Software Subscriptions",
     "Description": "Capitalized software development costs expensed in error", "Amount": 31000, "Customer": None},
    {"Date": date(2024, 5, 8), "Account": "General and Administrative Expense",
     "Description": "Loss on sale of delivery van", "Amount": 8200, "Customer": None},
    {"Date": date(2024, 7, 1), "Account": "Salaries and Wages",
     "Description": "Employee severance - department closure, one-time restructuring", "Amount": 52000, "Customer": None},
]


def build_dataframe():
    rows = gen_revenue_rows() + gen_recurring_expense_rows() + SEEDED_ANOMALIES
    df = pd.DataFrame(rows)
    df = df.sample(frac=1, random_state=42).reset_index(drop=True)
    return df


def write_clean(df):
    df.to_csv(OUT_DIR / "sample_gl_clean.csv", index=False)


def write_messy_headers(df):
    messy = df.rename(columns={
        "Date": "Txn Date", "Account": "Account Name", "Description": "Line Description",
        "Amount": "Net Amount", "Customer": "Client",
    })
    messy.to_excel(OUT_DIR / "sample_gl_messy_headers.xlsx", index=False, engine="openpyxl")


def write_debit_credit(df):
    """Splits the natural-sign Amount into standard accounting Debit/Credit columns,
    respecting each account's normal balance (revenue is credit-normal, everything
    else here is debit-normal) — this must round-trip correctly through gl_parser's
    debit-credit resolution and pipeline's revenue sign correction."""
    dc = df.copy()
    is_revenue = dc["Account"].isin(REVENUE_ACCOUNTS)
    amt = dc["Amount"]

    debit = np.where(is_revenue, np.where(amt < 0, -amt, 0), np.where(amt > 0, amt, 0))
    credit = np.where(is_revenue, np.where(amt > 0, amt, 0), np.where(amt < 0, -amt, 0))

    dc["Debit"] = debit
    dc["Credit"] = credit
    dc = dc.drop(columns=["Amount", "Customer"])
    dc.to_csv(OUT_DIR / "sample_gl_debit_credit.csv", index=False)


if __name__ == "__main__":
    df = build_dataframe()
    write_clean(df)
    write_messy_headers(df)
    write_debit_credit(df)
    print(f"Generated {len(df)} rows across {len(MONTHS)} months.")
    print(f"Files written to {OUT_DIR}")
