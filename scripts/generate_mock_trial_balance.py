"""Writes mock_data/sample_trial_balance_hidden.csv: a synthetic trial balance (GBP) for a fictional
manufacturer, with obscure debt-like items next to ordinary working capital balances.
Debits are positive, credits negative. Retained earnings is the balancing figure."""
import csv
import pathlib

# code, account, description, type, closing 2025, closing 2024
ROWS = [
    ("1000", "Cash at bank - operating", "", "", 1420000, 980000),
    ("1010", "Client Money Account", "Cash held on behalf of customers, ring-fenced under the terms of business", "", 180000, 150000),
    ("1020", "Cash - Brazil Subsidiary", "Subject to exchange controls; repatriation needs central bank approval", "", 310000, 270000),
    ("1030", "Escrow Account - Landlord Deposit", "Held by solicitors until lease break option lapses", "", 250000, 0),
    ("1100", "Trade debtors", "", "", 2350000, 2100000),
    ("1200", "Stock", "", "", 900000, 850000),
    ("1300", "Prepayments", "", "", 140000, 120000),
    ("1500", "Plant and machinery - cost", "", "", 3800000, 3700000),
    ("1510", "Accumulated depreciation", "", "", -1900000, -1650000),
    ("2000", "Trade creditors", "Purchase ledger control", "", -1650000, -1500000),
    ("2010", "PAYE and NI payable", "Month end liability, paid on the 22nd", "", -210000, -190000),
    ("2020", "VAT control account", "Current quarter", "", -180000, -170000),
    ("2030", "Payroll and holiday pay accrual", "", "", -260000, -240000),
    ("2040", "Utilities and rent accruals", "", "", -95000, -90000),
    ("2100", "Bank loan - term loan A", "", "", -2000000, -2400000),
    ("2110", "Revolving credit facility", "", "", -500000, -500000),
    ("2120", "Finance lease liabilities", "", "", -320000, -410000),
    ("2200", "Corporation tax payable", "", "", -380000, -340000),
    ("2250", "Deferred income", "Annual maintenance contracts billed in advance", "", -720000, -650000),
    ("2300", "Other creditors (sundry)", "Mixed balances; ledger detail not provided", "", -415000, -120000),
    ("2310", "Accrued Professional Fees - Legal Dispute", "Counsel and expert fees on the Meridian Logistics contract claim; trial listed for next year", "", -325000, -60000),
    ("2320", "Provision for Claims", "Held against the Meridian Logistics claim; unchanged since set up", "", -750000, -750000),
    ("2330", "Customer Deposits - Project Orion", "Advance payments for installations starting next year; refundable if delivery date is missed", "", -640000, -120000),
    ("2340", "Deferred Maintenance Accrual - Line 2", "Overhaul put back a year to defer cash spend; engineer report calls it safety critical", "", -280000, -180000),
    ("2350", "Pension Scheme Contributions Due", "Deficit repair contributions agreed with trustees, three instalments outstanding", "", -540000, -300000),
    ("2360", "Director Current Account", "Drawings by the majority shareholder, not interest bearing", "", -210000, -90000),
    ("2370", "VAT - Time to Pay Arrangement", "Instalment plan agreed with HMRC for two quarters of arrears", "", -230000, 0),
    ("2380", "Retention Bonus Accrual - Sale Process", "Payable to senior team if the sale completes", "", -180000, 0),
    ("2390", "Trade Creditors - Early Payment Programme", "Invoices assigned to the bank under a supplier finance arrangement; bank pays on the due date", "", -420000, -150000),
    ("2400", "Deferred tax liability", "", "", -190000, -170000),
    ("3000", "Share capital", "", "", -100000, -100000),
    ("4000", "Sales - product revenue", "", "Revenue", -14200000, -13100000),
    ("5000", "Cost of sales - materials and production", "", "Cost of sales", 8900000, 8300000),
    ("6000", "Salaries and wages", "", "Expense", 2600000, 2450000),
    ("6100", "Rent, rates and utilities", "", "Expense", 700000, 680000),
    ("6200", "Professional fees", "", "Expense", 250000, 190000),
    ("6300", "Depreciation charge", "", "Expense", 260000, 250000),
    ("7000", "Bank interest payable", "", "Expense", 180000, 210000),
    ("7100", "Corporation tax charge", "", "Expense", 380000, 340000),
]


def main():
    plug = [-sum(r[4] for r in ROWS), -sum(r[5] for r in ROWS)]
    rows = ROWS + [("3100", "Retained earnings brought forward", "", "", plug[0], plug[1])]
    out = pathlib.Path(__file__).resolve().parent.parent / "mock_data" / "sample_trial_balance_hidden.csv"
    with open(out, "w", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["Account Code", "Account", "Description", "Type", "Closing 2025", "Closing 2024"])
        writer.writerows(rows)
    print(out, "rows:", len(rows), "retained earnings:", plug)


if __name__ == "__main__":
    main()
