"""Net debt schedule, EV-to-equity bridge, ratios and checks. Amounts are GBP '000.

Sign convention: debt and debt-like items are positive (they reduce equity value);
cash and cash-like assets are negative; restricted-cash haircuts are positive."""
import math

SECTIONS = {
    "debt": "Reported debt",
    "cash": "Reported cash",
    "debt_like": "Debt-like adjustments",
    "cash_adj": "Trapped / restricted cash adjustments",
    "cash_like": "Cash-like items",
}
LEASE = "lease"

# Completeness checklist. Based on ICAEW Corporate Finance Faculty Best-Practice
# Guideline 64, Completion Mechanisms (Grant Thornton UK LLP). Bonds, merchant cash advances,
# customer deposits, warranty, restructuring, environmental and the cash-like list also draw on
# Auxo Capital Advisors and CFI guides. Each row: (item, status, words to look for)
CHECKLIST = [
    ("Bank loans and overdrafts", "Widely accepted as debt", ("loan", "overdraft", "facility", "rcf")),
    ("Bonds, notes and convertibles", "Widely accepted as debt", ("bond", "convertible", "notes payable", "loan note", "promissory")),
    ("Finance leases / hire purchase", "Usually debt-like", ("finance lease", "hire purchase", "lease liabilit")),
    ("Accrued interest", "Usually debt-like", ("interest",)),
    ("Capitalised loan costs (gross-up)", "Part of the debt adjustment", ("issue cost", "arrangement fee", "loan cost")),
    ("Redemption / break costs", "Usually debt-like", ("break cost", "redemption", "prepayment fee")),
    ("Corporation tax", "Almost always debt-like", ("corporation tax", "(ct)")),
    ("Overdue tax (VAT / PAYE arrears)", "Usually debt-like", ("overdue tax", "vat arrear", "paye arrear", "time to pay")),
    ("Bonuses and change-of-control costs", "Usually debt-like", ("bonus", "change of control", "commission")),
    ("Unpaid transaction costs", "Usually debt-like", ("transaction cost", "advisor fee", "adviser fee")),
    ("Deferred consideration", "Usually debt-like", ("deferred consideration", "earn-out", "earnout")),
    ("Unpaid dividends", "Usually debt-like", ("dividend",)),
    ("Related party loans", "Usually debt-like", ("related party", "shareholder loan", "director loan")),
    ("Invoice discounting / factoring", "Usually debt-like", ("factoring", "invoice discount")),
    ("Merchant cash advances / revenue-based finance", "Usually debt-like", ("merchant cash", "revenue-based", "revenue based")),
    ("Pension deficit", "Usually debt-like", ("pension",)),
    ("Dilapidations", "Usually debt-like", ("dilapidation",)),
    ("Lease incentives", "Usually debt-like", ("lease incentive", "rent-free")),
    ("Minority interests", "Usually debt-like", ("minority",)),
    ("Deferred income", "May be debt-like; the most debated item", ("deferred income", "deferred revenue")),
    ("Underspent / overdue capex", "May be debt-like", ("capex",)),
    ("Customer deposits and refunds", "May be debt-like", ("customer deposit", "deposits received", "refund")),
    ("Warranty provisions", "May be debt-like", ("warranty",)),
    ("Restructuring / redundancy", "May be debt-like", ("restructuring", "redundancy", "severance")),
    ("Environmental obligations", "May be debt-like", ("environmental", "remediation")),
    ("Derivatives", "May be debt-like", ("derivative", "swap", "forward contract")),
    ("Legal claims", "May be debt-like", ("legal claim", "litigation")),
]

# Cash-like side of the same check
CASH_CHECKLIST = [
    ("Cash at bank", "Cash if unrestricted", ("cash at bank", "cash and cash", "bank account")),
    ("Short-term deposits, treasury bills and marketable securities", "Usually cash-like",
     ("short-term deposit", "term deposit", "treasury", "marketable securit", "money market")),
    ("Tax repayments receivable", "Cash-like if agreed", ("tax repayment", "tax refund", "tax receivable")),
    ("Non-core investments and surplus assets for sale", "Cash-like if agreed",
     ("investment", "surplus asset", "held for sale")),
]

MECHANISMS = {"locked_box": "Locked box", "completion": "Completion accounts"}
# (point, completion accounts, locked box), from the same guideline
MECHANISM_COMPARISON = [
    ("Equity value known", "After completion", "At completion"),
    ("Balance sheet used", "Completion date", "Locked box date, before completion"),
    ("Buyer protection", "Completion accounts process", "Warranty and leakage provisions"),
    ("Risks and rewards pass", "At completion", "At the locked box date"),
    ("Value accrual", "Not required", "Needed; 'cash profits' is most common"),
    ("Trade and asset deals", "Can be used", "Cannot be used"),
]


def number(value, default=0.0):
    """Parse '1,150', '(300)', '£20' or blank. Raises ValueError on anything else."""
    text = str(value if value is not None else "").strip().replace(",", "").replace("£", "")
    if text in ("", "-", "—", "–"):
        return default
    if text.startswith("(") and text.endswith(")"):
        text = "-" + text[1:-1]
    result = float(text)
    if not math.isfinite(result):
        raise ValueError(value)
    return result


def signed(section, value):
    if value is None:
        return None
    if section in ("cash", "cash_like"):
        return -abs(value)
    if section == "cash_adj":
        return abs(value)
    return value


def _ratio(top, bottom):
    return top / bottom if bottom > 0 else None


def build(items, settings, view="base"):
    """view: 'base', 'buyer' or 'seller'. Negotiating positions apply to the reference
    date (third column) only."""
    def values(item):
        v = list(item["values"])
        if view != "base" and item.get(view) is not None:
            v[2] = item[view]
        return v

    def total(rows):
        return [sum(r["values"][i] for r in rows) for i in range(3)]

    def add(*series):
        return [sum(x) for x in zip(*series)]

    rows = {s: [dict(i, values=values(i)) for i in items if i["section"] == s] for s in SECTIONS}
    pre = settings["basis"] == "pre"
    if pre:
        leases = [r for r in rows["debt"] if r["tag"] == LEASE]
        if leases:
            rows["debt_like"].append({
                "id": None, "name": "Reversal of IFRS 16 leases", "ref": "", "tag": "",
                "values": [-v for v in total(leases)],
                "rationale": "Multiple is applied to pre-IFRS 16 EBITDA, so lease debt is removed"})

    totals = {s: total(rows[s]) for s in SECTIONS}
    reported = add(totals["debt"], totals["cash"])
    adjusted = add(reported, totals["debt_like"], totals["cash_adj"], totals["cash_like"])

    post_ebitda = settings["ebitda_post"]
    pre_ebitda = [a - b for a, b in zip(post_ebitda, settings["rent"])]
    basis_ebitda = pre_ebitda if pre else post_ebitda

    ev = basis_ebitda[2] * settings["multiple"]
    nwc = settings["nwc_actual"] - settings["nwc_peg"]
    equity = ev - adjusted[2] + nwc
    locked = settings["mechanism"] == "locked_box"
    accrual = settings["daily_accrual"] * settings["days"] if locked else 0
    leakage = settings["leakage"] if locked else 0

    gross_cash = [-v for v in totals["cash"]]
    ratios = [
        ("Reported leverage (post-IFRS 16)", "x", [_ratio(reported[i], post_ebitda[i]) for i in range(3)],
         "Reported net debt / post-IFRS 16 EBITDA"),
        (f"Adjusted leverage ({'pre' if pre else 'post'}-IFRS 16)", "x",
         [_ratio(adjusted[i], basis_ebitda[i]) for i in range(3)], "Adjusted net debt / EBITDA on the deal basis"),
        ("Net debt / enterprise value", "%", [None, None, _ratio(adjusted[2] * 100, ev)],
         "Adjusted net debt / headline EV"),
        ("EBITDA interest cover", "x", [_ratio(basis_ebitda[i], settings["interest"][i]) for i in range(3)],
         "EBITDA on the deal basis / cash interest"),
        ("Trapped / restricted cash", "%", [_ratio(totals["cash_adj"][i] * 100, gross_cash[i]) for i in range(3)],
         "Cash adjustments / gross cash"),
        ("Net debt adjustment delta", "k", [adjusted[i] - reported[i] for i in range(3)],
         "Adjusted less reported net debt"),
    ]
    return dict(
        rows=rows, totals=totals, reported=reported, adjusted=adjusted,
        total_debt_like=totals["debt_like"], pre_ebitda=pre_ebitda, post_ebitda=post_ebitda,
        ebitda=basis_ebitda[2], ev=ev, nwc=nwc, equity=equity, accrual=accrual, leakage=leakage,
        consideration=equity + accrual - leakage, ratios=ratios,
    )


def negotiation(items):
    """Items where buyer and seller differ, with the equity value at stake."""
    out = []
    for i in items:
        base = i["values"][2]
        buyer = base if i.get("buyer") is None else i["buyer"]
        seller = base if i.get("seller") is None else i["seller"]
        if abs(buyer - seller) > 1e-9:
            out.append(dict(i, base=base, buyer_value=buyer, seller_value=seller, at_stake=buyer - seller))
    return sorted(out, key=lambda r: -abs(r["at_stake"]))


def mapping_check(mapping, items):
    """Every balance sheet line must sit in exactly one of net debt, NWC or excluded."""
    used = {i["ref"] for i in items if i["ref"] and i["ref"].lower() != "memo"}
    known = {m["ref"] for m in mapping}
    rows = []
    for m in mapping:
        count = m["net_debt"] + m["nwc"] + m["excluded"]
        if count == 0:
            status = "Not classified"
        elif count > 1:
            status = "Double counted"
        elif m["ref"] in used and not m["net_debt"]:
            status = "In the net debt schedule but not mapped to net debt"
        else:
            status = "OK"
        rows.append(dict(m, status=status))
    for ref in sorted(used - known):
        rows.append(dict(ref=ref, name="(used in schedule)", net_debt=0, nwc=0, excluded=0, status="Not classified"))
    return rows


def completeness(items, checklist=CHECKLIST):
    names = [i["name"].lower() for i in items]
    return [(label, status, [i["name"] for i, n in zip(items, names) if any(w in n for w in words)])
            for label, status, words in checklist]


def warnings(items, mapping):
    out = []
    names = " | ".join(i["name"].lower() for i in items)
    principal = [i for i in items if i["section"] == "debt" and "principal" in i["name"].lower()]
    gross_up = [i for i in items if "issue cost" in i["name"].lower() and i["values"][2] > 0]
    if principal and gross_up:
        out.append(f"Possible double count of {gross_up[0]['values'][2]:,.0f}k: '{principal[0]['name']}' is "
                   f"labelled as principal, and '{gross_up[0]['name']}' is also added. The gross-up is only right "
                   "if the loan balance is shown net of issue costs. Check it to the loan agreement and TB.")
    if "deferred tax" in names:
        out.append("Deferred tax is in the schedule. It is frequently excluded because it is not real cash.")
    bad = [r for r in mapping_check(mapping, items) if r["status"] != "OK"]
    if bad:
        out.append(f"{len(bad)} balance sheet line(s) fail the no-double-counting check. See Checks.")
    return out
