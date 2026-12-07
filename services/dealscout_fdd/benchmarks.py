"""Industry benchmark ranges by revenue size band, and the client comparison.

Only rows marked "saas_cfo" come from published, size-banded data. Every
"illustrative" range is a placeholder set for demonstration, NOT research:
replace it with a licensed benchmark source before relying on any verdict."""
from services.dealscout_fdd import statement as stmt
from flask import current_app

from services.dealscout_fdd import analytics
from services.dealscout_fdd import us_ratios

SIZE_BANDS = {"s": "Under £5M", "m": "£5M – £20M", "l": "£20M – £50M", "xl": "Over £50M"}

SOURCES = {
    "illustrative": {"label": "Illustrative", "url": None},
    "saas_cfo": {"label": "The SaaS CFO 2026",
                 "url": "https://www.thesaascfo.com/saas-metrics-benchmarks/"},
    "rule": {"label": "Rule of thumb", "url": None},
}

DAMODARAN_URL = "https://pages.stern.nyu.edu/~adamodar/New_Home_Page/datacurrent.html"

REGIONS = {
    "global": "Global",
    "europe": "Europe",
    "uk": "Europe – United Kingdom",
    "north_america": "North America",
    "us": "North America – United States",
    "south_america": "South America",
    "asia": "Asia",
    "africa": "Africa",
    "oceania": "Oceania",
}

SECTORS = {
    "services": "Computer Services",
    "saas": "Software (System & Application)",
    "manufacturing": "Machinery",
    "retail": "Retail (General)",
    "healthcare": "Hospitals/Healthcare Facilities",
}

# NYU Stern (Damodaran) listed-company averages, January 2026:
# (number of firms, gross margin %, EBITDA/sales %)
_DATA = {
    "global": {"services": (1225, 20.84, 8.71), "saas": (1532, 67.84, 29.84), "manufacturing": (1553, 33.01, 13.24),
               "retail": (252, 32.62, 9.48), "healthcare": (249, 34.50, 15.09)},
    "europe": {"services": (210, 22.97, 9.61), "saas": (290, 65.21, 17.23), "manufacturing": (210, 44.68, 12.97),
               "retail": (31, 24.87, 5.52), "healthcare": (29, 26.04, 10.78)},
    "us": {"services": (64, 24.26, 8.98), "saas": (309, 71.72, 35.93), "manufacturing": (105, 37.47, 19.62),
           "retail": (23, 33.18, 10.11), "healthcare": (31, 39.10, 15.80)},
    "japan": {"services": (240, 24.67, 9.48), "saas": (185, 50.59, 18.02), "manufacturing": (221, 27.02, 12.23),
              "retail": (42, 35.38, 7.94), "healthcare": (11, 19.07, 10.85)},
    "china": {"services": (116, 12.13, 2.18), "saas": (181, 43.00, -2.64), "manufacturing": (422, 21.10, 8.70),
              "retail": (48, 31.40, 8.21), "healthcare": (21, 32.44, 16.03)},
    "india": {"services": (196, 30.18, 18.38), "saas": (82, 37.33, 17.73), "manufacturing": (187, 44.51, 14.45),
              "retail": (11, 40.73, 3.16), "healthcare": (42, 48.10, 17.97)},
    "aus_nz_canada": {"services": (18, 20.11, 14.91), "saas": (200, 59.25, 14.88), "manufacturing": (30, 31.95, 8.70),
                      "retail": (9, 35.40, 10.94), "healthcare": (14, 15.01, 9.93)},
}

# which source datasets stand in for each continent, and what that really covers
_REGION_SOURCES = {
    "global": (("global",), "Listed companies worldwide."),
    "europe": (("europe",), "Listed European companies, including the UK."),
    "north_america": (("us",), "US listed companies only. Canada and Mexico are not included."),
    "us": (("us",), "US listed companies."),
    "asia": (("japan", "china", "india"),
             "Our firm-count-weighted average of the Japan, China and India datasets, not a published Asia figure."),
    "oceania": (("aus_nz_canada",),
                "The source groups Australia and New Zealand with Canada, so Canada is included."),
}


def public_reference(industry, region):
    """None where the source has no figures for that continent."""
    if region not in _REGION_SOURCES:
        return None
    keys, note = _REGION_SOURCES[region]
    rows = [_DATA[k][industry] for k in keys]
    firms = sum(r[0] for r in rows)
    return {"sector": SECTORS[industry], "note": note, "firms": firms,
            "gross": round(sum(r[0] * r[1] for r in rows) / firms, 1),
            "ebitda": round(sum(r[0] * r[2] for r in rows) / firms, 1)}


def _m(key, name, better, ranges, unit="%", source="illustrative", needs=None):
    """better: 'high', 'low' or 'range'. ranges: one (low, high) per size band."""
    return dict(key=key, name=name, better=better, ranges=dict(zip(SIZE_BANDS, ranges)),
                unit=unit, source=source, needs=needs)


METRICS = {
    "services": [
        _m("gross", "Gross margin", "high", [(30, 45), (30, 42), (28, 40), (25, 38)]),
        _m("ebitda", "Adjusted EBITDA margin", "high", [(10, 20), (11, 18), (12, 18), (10, 16)]),
        _m("growth", "Revenue growth", "high", [(8, 20), (8, 18), (6, 15), (5, 12)]),
        _m("people", "People cost % of revenue", "low", [(45, 60), (48, 62), (50, 65), (52, 68)]),
        _m("subcontract", "Subcontractor % of revenue", "low", [(5, 15), (8, 18), (10, 20), (10, 22)]),
        _m("top1", "Largest customer % of revenue", "low", [(10, 20), (8, 15), (5, 12), (3, 10)]),
        _m("repeat", "Repeat-customer revenue", "high", [(60, 80), (65, 85), (70, 85), (70, 90)]),
        _m("utilisation", "Billable utilisation", "high", [(65, 75), (68, 78), (70, 80), (70, 80)],
           needs="billable and available hours"),
        _m("rev_head", "Revenue per employee", "high", [(120, 180), (140, 200), (160, 220), (170, 240)],
           unit="£K", needs="headcount"),
    ],
    "saas": [
        _m("gross", "Gross margin", "high", [(55, 83), (71, 86), (71, 84), (77, 87)], source="saas_cfo"),
        _m("ebitda", "Adjusted EBITDA margin", "high", [(-20, 10), (-10, 15), (0, 20), (10, 30)]),
        _m("growth", "Revenue growth", "high", [(13, 50), (11, 50), (10, 31), (10, 30)], source="saas_cfo"),
        _m("nrr", "Net revenue retention", "high", [(83, 110), (94, 112), (95, 111), (99, 108)], source="saas_cfo"),
        _m("grr", "Gross revenue retention", "high", [(77, 93), (81, 94), (80, 93), (85, 91)], source="saas_cfo"),
        _m("churn", "Customer (logo) churn", "low", [(8, 20), (7, 15), (5, 12), (4, 10)]),
        _m("sales_mkt", "Sales & marketing % of revenue", "low", [(25, 40), (28, 48), (21, 50), (27, 53)], source="saas_cfo"),
        _m("forty", "Rule of 40 score", "high", [(40, 40)] * 4, unit="", source="rule"),
        _m("cac", "CAC payback", "low", [(8, 19), (10, 23), (10, 22), (19, 28)], unit=" months", source="saas_cfo",
           needs="new-customer counts and acquisition cost"),
    ],
    "manufacturing": [
        _m("gross", "Gross margin", "high", [(25, 35), (25, 35), (26, 36), (28, 38)]),
        _m("ebitda", "Adjusted EBITDA margin", "high", [(8, 15), (10, 16), (11, 18), (13, 20)]),
        _m("growth", "Revenue growth", "high", [(4, 12), (4, 10), (3, 9), (3, 8)]),
        _m("materials", "Materials / cost of goods % of revenue", "low", [(30, 45), (30, 45), (32, 45), (32, 45)]),
        _m("labour", "Direct labour % of revenue", "low", [(15, 25), (14, 22), (12, 20), (10, 18)]),
        _m("maintenance", "Repairs & maintenance % of revenue", "range", [(2, 5), (2, 5), (2, 4), (2, 4)]),
        _m("top1", "Largest customer % of revenue", "low", [(10, 25), (10, 20), (8, 15), (5, 12)]),
        _m("inv_days", "Inventory days", "low", [(60, 100), (55, 90), (50, 85), (45, 80)], unit=" days",
           needs="monthly balance sheets"),
        _m("capacity", "Capacity utilisation", "high", [(65, 80), (70, 82), (72, 85), (75, 85)],
           needs="production volumes and capacity"),
    ],
    "retail": [
        _m("gross", "Gross margin", "high", [(30, 45), (30, 42), (28, 40), (28, 38)]),
        _m("ebitda", "Adjusted EBITDA margin", "high", [(4, 10), (5, 10), (6, 11), (7, 12)]),
        _m("growth", "Revenue growth", "high", [(3, 12), (3, 10), (2, 8), (2, 6)]),
        _m("rent", "Rent % of revenue", "low", [(6, 10), (5, 9), (5, 8), (4, 8)]),
        _m("marketing", "Marketing % of revenue", "range", [(3, 8), (2, 6), (2, 5), (2, 4)]),
        _m("same_store", "Same-store sales growth", "high", [(1, 5), (1, 5), (1, 4), (1, 4)],
           needs="revenue tagged by store"),
        _m("turns", "Inventory turns", "high", [(3, 6), (4, 7), (4, 8), (5, 9)], unit="x",
           needs="monthly balance sheets"),
        _m("shrink", "Shrinkage % of sales", "low", [(1, 2), (1, 2), (1, 1.8), (1, 1.6)], needs="stock count results"),
    ],
    "healthcare": [
        _m("gross", "Gross margin", "high", [(35, 55), (35, 52), (33, 48), (32, 45)]),
        _m("ebitda", "Adjusted EBITDA margin", "high", [(10, 20), (12, 20), (12, 18), (12, 18)]),
        _m("growth", "Revenue growth", "high", [(5, 15), (5, 13), (4, 11), (4, 9)]),
        _m("staff", "Staff cost % of revenue", "low", [(40, 55), (42, 55), (45, 58), (45, 60)]),
        _m("rent", "Rent % of revenue", "low", [(5, 9), (5, 8), (4, 7), (3, 6)]),
        _m("top1", "Largest payer / customer % of revenue", "low", [(20, 35), (20, 30), (15, 30), (15, 25)]),
        _m("collections", "Net collection rate", "high", [(92, 97), (93, 98), (94, 98), (95, 99)],
           needs="receivables ageing and cash receipts"),
        _m("ar_days", "Days in receivables", "low", [(30, 50), (30, 48), (30, 45), (30, 45)], unit=" days",
           needs="receivables ageing"),
        _m("rev_provider", "Revenue per provider", "high", [(400, 700), (450, 750), (500, 800), (500, 850)],
           unit="£K", needs="provider headcount"),
    ],
}

ACCOUNT_WORDS = {
    "people": ("salaries", "wages", "direct labor", "direct labour"),
    "staff": ("salaries", "wages", "direct labor", "direct labour"),
    "subcontract": ("subcontract",),
    "sales_mkt": ("marketing", "advertising", "selling"),
    "marketing": ("marketing", "advertising"),
    "materials": ("cost of goods", "material"),
    "labour": ("direct labor", "direct labour"),
    "maintenance": ("repair", "maintenance"),
    "rent": ("rent",),
}


def size_for(revenue):
    return "s" if revenue < 5e6 else "m" if revenue < 20e6 else "l" if revenue < 50e6 else "xl"


def _client_values(period, previous, transactions, adjustments, quality):
    """Returns ({metric: value}, {metric: basis note})."""
    txns, adj, _ = analytics.in_period(period, transactions, adjustments, [])
    rows = stmt.build_statement(txns, adj, [])
    accounts = {r["key"]: r["adjusted"] for r in rows if r["kind"] == "account"}
    totals = {r["key"]: r["adjusted"] for r in rows if r["kind"] == "total"}
    revenue = totals["revenue"]
    values, basis = {}, {}
    if not revenue:
        return values, basis

    values["gross"] = totals["gross_profit"] / revenue * 100
    values["ebitda"] = totals["ebitda"] / revenue * 100
    for key, words in ACCOUNT_WORDS.items():
        hits = [a for a in accounts if any(w in a.lower() for w in words)]
        if hits:
            values[key] = abs(sum(accounts[a] for a in hits)) / revenue * 100
            basis[key] = "From: " + ", ".join(hits)

    if previous:
        p_txns, p_adj, _ = analytics.in_period(previous, transactions, adjustments, [])
        before = next(r["adjusted"] for r in stmt.build_statement(p_txns, p_adj, [])
                      if r.get("key") == "revenue" and r["kind"] == "total")
        if before:
            values["growth"] = (revenue - before) / before * 100
            values["forty"] = values["growth"] + values["ebitda"]

    if quality:
        values["top1"] = quality["top"][0][1]
        values["repeat"] = quality["recurring_pct"]
        basis["repeat"] = "Proxy: billed in at least half the months"
        for key in ("nrr", "grr", "churn"):
            if quality[key] is not None:
                values[key] = quality[key]
                basis[key] = "From billed revenue, not contracts"
    return values, basis


def _format(v, unit):
    if unit == "£K":
        return f"£{v:,.0f}K"
    return f"{v:g}{unit}"


def compare(industry, size, region, period, previous, transactions, adjustments, quality):
    values, basis = _client_values(period, previous, transactions, adjustments, quality)
    reference = public_reference(industry, region)
    result = []
    for m in METRICS[industry]:
        low, high = m["ranges"][size]
        better = m["better"]
        if m["source"] == "rule":
            benchmark = f"{low:g} or higher"
        else:
            benchmark = f"{_format(low, m['unit'])} to {_format(high, m['unit'])}"
        row = {"name": m["name"], "benchmark": benchmark, "source": SOURCES[m["source"]],
               "illustrative": m["source"] == "illustrative", "client": None, "public": None,
               "position": "Not compared", "tone": "none", "basis": basis.get(m["key"], "")}
        if region == "us" and m["key"] == "gross" and us_ratios.AVAILABLE and not current_app.config["DEMO"]:
            median = us_ratios.BY_INDUSTRY[industry]["values"]["gross_margin"]
            row["public"] = f"US listed median: {median}% (ReadyRatios {us_ratios.YEAR})"
        elif reference and m["key"] in ("gross", "ebitda"):
            row["public"] = f"{REGIONS[region].split(' – ')[-1]} public-company average: {reference[m['key']]}%"

        value = values.get(m["key"])
        if value is None:
            if m["needs"]:
                row["comment"] = "Needs " + m["needs"]
            elif m["key"] in ("growth", "forty", "nrr", "grr", "churn"):
                row["comment"] = "Needs a full 12 months before this period"
            else:
                row["comment"] = "No matching data in this ledger"
            result.append(row)
            continue

        # compare what is displayed, so a figure shown as 20.0% is never "above 20%"
        value = round(value, 1)
        row["client"] = f"{value:.1f}{m['unit']}"
        position = "Below" if value < low else "Above" if value > high else "Within"
        if m["source"] == "rule" and value >= low:
            position = "Above" if value > low else "Within"
        lacking = (better == "high" and position == "Below") or (better == "low" and position == "Above") \
            or (better == "range" and position != "Within")
        row["position"] = f"{position} threshold" if m["source"] == "rule" else f"{position} range"
        row["tone"] = "bad" if lacking else "good"

        if position == "Within":
            comment = "In line with the benchmark."
        elif better == "range":
            comment = "Outside the normal band: check for under- or over-spend."
        elif lacking:
            comment = "Lacking: " + ("lower" if position == "Below" else "higher") + " than the benchmark."
        else:
            comment = "Better than the benchmark."
            if (better == "high" and high > 0 and value > high * 1.5) or (better == "low" and value < low * 0.5):
                comment += " Unusually far outside it: check cost classification and data completeness before relying on it."
        row["comment"] = comment
        result.append(row)
    return result
