"""Worked example: a made-up UK mid-market company. FY24 and FY25 EBITDA, rent and
interest are backed out from the example's published ratios and rounded."""

DATES = ["FY24 audited", "FY25 audited", "LTM Sep-26 locked box"]

SETTINGS = dict(
    dates=DATES, basis="pre", mechanism="locked_box",
    ebitda_post=[10200, 10800, 11600], rent=[700, 900, 1100], interest=[1760, 1665, 1650],
    multiple=10.0, nwc_actual=3200, nwc_peg=3500, daily_accrual=0, days=0, leakage=0, illustrative=True,
)

# section, name, ref, tag, values, buyer, seller, rationale
ITEMS = [
    ("debt", "Senior Term Loan A (principal)", "BS-210", "", (22000, 20000, 18500), None, None, "Principal repayable at completion"),
    ("debt", "IFRS 16 lease liabilities", "BS-215", "lease", (4600, 4400, 4200), None, None, "Capitalised property and fleet leases"),
    ("cash", "Cash and cash equivalents", "BS-100", "", (-5200, -5800, -6100), None, None, "Gross cash per bank reconciliations"),
    ("debt_like", "Unamortised debt issue costs", "BS-211", "", (450, 400, 350), None, None, "Gross-up loan to full face value"),
    ("debt_like", "Accrued loan interest", "BS-230", "", (260, 240, 220), None, None, "Financing cost unpaid at cut-off"),
    ("debt_like", "Corporation tax (CT) payable", "BS-245", "", (980, 1050, 1150), None, None, "Excluded from NWC; debt-like"),
    ("debt_like", "Stretched capex creditors (over 60 days)", "BS-220", "", (300, 410, 450), None, None, "Overdue capital asset payables"),
    ("debt_like", "Unfunded deferred income", "BS-250", "", (720, 760, 800), None, 0, "Cash collected up front; cost still to come. Seller argues it is working capital"),
    ("debt_like", "Property dilapidations provision", "BS-260", "", (250, 280, 300), None, None, "End-of-lease make-good liability"),
    ("debt_like", "Accrued exit / deal bonuses", "BS-235", "", (0, 0, 600), None, None, "Seller-triggered staff bonuses and NICs"),
    ("debt_like", "Unpaid seller transaction costs", "BS-225", "", (0, 0, 950), None, None, "Legal and corporate finance fees on target balance sheet"),
    ("cash_adj", "Trapped cash (foreign subsidiaries)", "BS-102", "", (750, 800, 850), None, None, "Withholding tax / FX repatriation block"),
    ("cash_adj", "Rent deposits and escrow accounts", "BS-105", "", (400, 400, 400), None, None, "Collateralised; unavailable to buyer"),
    ("cash_adj", "Minimum operating cash (till / float)", "Memo", "", (1400, 1450, 1500), None, 0, "Cash needed to run daily operations. Seller argues nil"),
]

NWC_LINES = [("BS-120", "Stock"), ("BS-130", "Trade debtors"), ("BS-135", "Prepayments"),
             ("BS-200", "Trade creditors"), ("BS-205", "Accruals"), ("BS-240", "VAT creditor")]
EXCLUDED_LINES = [("BS-150", "Fixed assets"), ("BS-270", "Deferred tax")]


def items():
    return [dict(section=s, name=n, ref=r, tag=t, values=list(v), buyer=b, seller=sl, rationale=why)
            for s, n, r, t, v, b, sl, why in ITEMS]


def mapping():
    rows = {r: dict(ref=r, name=n, net_debt=1, nwc=0, excluded=0)
            for _, n, r, *_ in ITEMS if r != "Memo"}
    for ref, name in NWC_LINES:
        rows[ref] = dict(ref=ref, name=name, net_debt=0, nwc=1, excluded=0)
    for ref, name in EXCLUDED_LINES:
        rows[ref] = dict(ref=ref, name=name, net_debt=0, nwc=0, excluded=1)
    return [rows[k] for k in sorted(rows)]
