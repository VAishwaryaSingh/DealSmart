"""Period views, margins, revenue quality, red flags and industry measures.
Everything here is computed from the ledger; measures that need other data are
returned with value None and say what is needed."""
import calendar
from datetime import date
from statistics import median

from services.dealscout_fdd import statement as stmt


def _month(t):
    return (t["txn_date"] or "")[:7]


def _label(month):
    return f"{calendar.month_abbr[int(month[5:7])]} {month[:4]}"


def _pct(a, b):
    return a / b * 100 if b else None


# ── PERIODS ───────────────────────────────────────────────────────

def periods(transactions):
    """Rolling 12-month windows counted back from the latest ledger month."""
    months = sorted({_month(t) for t in transactions if _month(t)})
    if not months:
        return [{"key": "all", "label": "All periods", "months": [], "full": False}]
    # a trial balance upload holds one entry per account per year
    annual = all((t.get("description") or "").startswith("Trial balance:") for t in transactions)
    index = lambda m: int(m[:4]) * 12 + int(m[5:7]) - 1
    last = index(months[-1])
    windows = {}
    for m in months:
        windows.setdefault((last - index(m)) // 12, []).append(m)
    result = []
    for n in sorted(windows):
        ms = windows[n]
        full = len(ms) == 12 or annual
        name = "Year to" if annual else "LTM to" if n == 0 else "12 months to"
        label = f"{name} {_label(ms[-1])}" if full else f"{_label(ms[0])} – {_label(ms[-1])} ({len(ms)}m)"
        result.append({"key": f"p{n}", "label": label, "months": ms, "full": full})
    result.append({"key": "all", "label": "All uploaded years" if annual else f"All {len(months)} months", "months": months, "full": False})
    return result


def previous_period(all_periods, period):
    if period["key"] == "all":
        return None
    key = f"p{int(period['key'][1:]) + 1}"
    prev = next((p for p in all_periods if p["key"] == key), None)
    return prev if prev and prev["full"] and period["full"] else None


def in_period(period, transactions, adjustments, risks):
    """Adjustments follow their ledger entry's date. Manual ones have no date,
    so they sit in the latest period and in the all-months view."""
    months = set(period["months"])
    txns = [t for t in transactions if _month(t) in months]
    ids = {t["id"] for t in txns}
    undated_here = period["key"] in ("p0", "all")
    adj = [a for a in adjustments
           if a["transaction_id"] in ids or (a["transaction_id"] is None and undated_here)]
    return txns, adj, [r for r in risks if _month(r) in months]


# ── MARGINS & GROWTH ──────────────────────────────────────────────

def _totals(transactions, adjustments):
    rows = stmt.build_statement(transactions, adjustments, [])
    t = {r["key"]: r for r in rows if r["kind"] == "total"}
    revenue, gross, ebitda = t["revenue"], t["gross_profit"], t["ebitda"]
    return {
        "revenue": revenue["adjusted"], "gross": gross["adjusted"],
        "opex": -t["opex"]["adjusted"],
        "reported_ebitda": ebitda["reported"], "ebitda": ebitda["adjusted"],
        "gross_margin": _pct(gross["adjusted"], revenue["adjusted"]),
        "ebitda_margin": _pct(ebitda["adjusted"], revenue["adjusted"]),
        "opex_pct": _pct(-t["opex"]["adjusted"], revenue["adjusted"]),
    }


def period_summary(all_periods, transactions, adjustments):
    result = []
    for p in reversed([p for p in all_periods if p["key"] != "all"]):
        txns, adj, _ = in_period(p, transactions, adjustments, [])
        row = {**p, **_totals(txns, adj), "revenue_growth": None, "ebitda_growth": None}
        if result and result[-1]["full"] and p["full"]:
            before = result[-1]
            row["revenue_growth"] = _pct(row["revenue"] - before["revenue"], before["revenue"])
            if before["ebitda"] > 0:
                row["ebitda_growth"] = _pct(row["ebitda"] - before["ebitda"], before["ebitda"])
        result.append(row)
    return result


def monthly_series(transactions, adjustments):
    series = []
    months = sorted({_month(t) for t in transactions if _month(t)})
    for m in months:
        txns, adj, _ = in_period({"key": "m", "months": [m]}, transactions, adjustments, [])
        t = _totals(txns, adj)
        series.append({"month": m, "revenue": round(t["revenue"], 2), "ebitda": round(t["ebitda"], 2),
                       "gross_margin": None if t["gross_margin"] is None else round(t["gross_margin"], 1)})
    return series


def bridge_steps(transactions, adjustments):
    t = _totals(transactions, adjustments)
    steps = [{"label": "Reported EBITDA", "from": 0, "to": t["reported_ebitda"], "color": "#24262B"}]
    running = t["reported_ebitda"]
    for key, g in stmt.GROUPS.items():
        amount = sum(a["impact_amount"] for a in adjustments if a["group"] == key and a["included"])
        if abs(amount) >= 0.005:
            steps.append({"label": g["label"], "from": running, "to": running + amount, "color": g["color"]})
            running += amount
    steps.append({"label": "Adjusted EBITDA", "from": 0, "to": t["ebitda"], "color": "#B8863B"})
    return steps


# ── REVENUE QUALITY ───────────────────────────────────────────────

def _by_customer(transactions, adjustments):
    removed = {a["transaction_id"] for a in adjustments if a["included"] and a["impact_amount"]}
    revenue, months = {}, {}
    for t in transactions:
        if t["account_type"] != "revenue" or not t["customer"] or t["id"] in removed:
            continue
        revenue[t["customer"]] = revenue.get(t["customer"], 0) + t["amount"]
        months.setdefault(t["customer"], set()).add(_month(t))
    return revenue, months


def revenue_quality(period, previous, transactions, adjustments):
    txns, adj, _ = in_period(period, transactions, adjustments, [])
    revenue, months = _by_customer(txns, adj)
    total = sum(revenue.values())
    if not total:
        return None
    all_revenue = _totals(txns, adj)["revenue"]
    threshold = max(2, -(-len(period["months"]) // 2))
    recurring = sum(v for c, v in revenue.items() if len(months[c]) >= threshold)
    ranked = sorted(revenue.items(), key=lambda kv: -kv[1])
    result = {
        "customers": len(revenue),
        "top": [(n, _pct(sum(v for _, v in ranked[:n]), all_revenue)) for n in (1, 5, 10)],
        "top_name": ranked[0][0],
        "recurring": recurring, "other": all_revenue - recurring,
        "recurring_pct": _pct(recurring, all_revenue), "threshold": threshold,
        "new": None, "lost": None, "nrr": None, "grr": None, "churn": None,
    }
    if previous:
        p_txns, p_adj, _ = in_period(previous, transactions, adjustments, [])
        before, _m = _by_customer(p_txns, p_adj)
        result["new"] = sorted(((c, v) for c, v in revenue.items() if c not in before), key=lambda kv: -kv[1])
        result["lost"] = sorted(((c, v) for c, v in before.items() if c not in revenue), key=lambda kv: -kv[1])
        base = sum(before.values())
        result["nrr"] = _pct(sum(revenue.get(c, 0) for c in before), base)
        result["grr"] = _pct(sum(min(revenue.get(c, 0), v) for c, v in before.items()), base)
        result["churn"] = _pct(len(result["lost"]), len(before))
    return result


# ── RED FLAGS ─────────────────────────────────────────────────────

def red_flags(period, all_periods, transactions, adjustments, quality):
    months = set(period["months"])
    operating = [t for t in transactions if t["account_type"] in stmt.OPERATING and _month(t)]
    current = [t for t in operating if _month(t) in months]
    sizes = sorted(abs(t["amount"]) for t in operating)
    large = sizes[int(len(sizes) * 0.9)] if sizes else 0

    def entry(t, note=""):
        return [t["txn_date"][:10], t["account_name"], t["description"], f"{t['amount']:,.2f}", note]

    spikes = []
    for m in sorted(months):
        rev = [t for t in current if t["account_type"] == "revenue" and _month(t) == m]
        total = sum(t["amount"] for t in rev)
        cutoff = calendar.monthrange(int(m[:4]), int(m[5:7]))[1] - 2
        late = sum(t["amount"] for t in rev if int(t["txn_date"][8:10]) >= cutoff)
        if total > 0 and late / total > 0.25:
            spikes.append([_label(m), f"{late:,.2f}", f"{total:,.2f}", f"{late / total:.0%} in the last 3 days"])

    def pattern(t):
        return t["account_name"], "".join(c for c in (t["description"] or "").lower() if not c.isdigit())

    pattern_months = {}
    for t in operating:
        pattern_months.setdefault(pattern(t), set()).add(_month(t))

    odd = []
    for t in current:
        reasons = []
        if abs(t["amount"]) >= large:
            if abs(t["amount"]) % 1000 == 0:
                reasons.append("round number")
            routine = t["customer"] or len(pattern_months[pattern(t)]) >= 6
            if not routine and date.fromisoformat(t["txn_date"][:10]).weekday() >= 5:
                reasons.append("posted on a weekend")
        if reasons:
            odd.append(entry(t, ", ".join(reasons)))

    seen, duplicates = {}, []
    for t in sorted(operating, key=lambda t: t["txn_date"]):
        key = (t["account_name"], round(t["amount"], 2), t["customer"])
        prior = seen.get(key)
        if prior and _month(t) in months:
            gap = (date.fromisoformat(t["txn_date"][:10]) - date.fromisoformat(prior["txn_date"][:10])).days
            if gap <= 7:
                duplicates.append(entry(t, f"same amount as {prior['txn_date'][:10]}"))
        seen[key] = t

    all_months = {_month(t) for t in operating}
    present = {}
    for t in operating:
        if t["account_type"] != "revenue":
            present.setdefault(t["account_name"], []).append(t)
    missing = []
    for name, txns in sorted(present.items()):
        have = {_month(t) for t in txns}
        if len(have) >= 0.8 * len(all_months):
            typical = median(abs(t["amount"]) for t in txns)
            missing += [[name, _label(m), f"typical entry {typical:,.2f}"] for m in sorted(months - have)]

    # looks across every period, whichever one is selected
    seen_in = {}
    window = {m: p["label"] for p in all_periods if p["key"] != "all" for m in p["months"]}
    dated = {t["id"]: _month(t) for t in operating}
    for a in adjustments:
        if a["group"] in ("non_recurring", "non_operating") and a["transaction_id"] in dated:
            seen_in.setdefault(a["adjustment_type"], set()).add(window.get(dated[a["transaction_id"]]))
    repeats = [[kind, ", ".join(sorted(labels))] for kind, labels in seen_in.items() if len(labels) > 1]

    concentration = []
    if quality:
        top1, top5 = quality["top"][0][1], quality["top"][1][1]
        if top1 > 15:
            concentration.append([quality["top_name"], f"{top1:.1f}% of revenue (threshold 15%)"])
        if top5 > 50:
            concentration.append(["Top 5 customers", f"{top5:.1f}% of revenue (threshold 50%)"])

    entry_cols = ["Date", "Account", "Description", "Amount", "Why"]
    return [
        {"title": "Month-end revenue spikes", "test": "More than 25% of a month's revenue booked in its last 3 days.",
         "columns": ["Month", "Last 3 days", "Month total", "Share"], "rows": spikes},
        {"title": "Large round-number or weekend entries", "test": f"Entries in the largest 10% (from {large:,.2f}) that are round numbers, or weekend postings "
                 "other than customer invoices and routine monthly entries.",
         "columns": entry_cols, "rows": odd},
        {"title": "Possible duplicates", "test": "Same account, customer and amount within 7 days.",
         "columns": entry_cols, "rows": duplicates},
        {"title": "Missing usual costs", "test": "A cost seen in at least 80% of months but absent from one.",
         "columns": ["Account", "Month missing", "Note"], "rows": missing},
        {"title": "“One-off” items that recur", "test": "The same one-off category in more than one 12-month period.",
         "columns": ["Category", "Seen in"], "rows": repeats, "labels": True},
        {"title": "Customer concentration", "test": "One customer above 15%, or the top five above 50%.",
         "columns": ["Customer", "Share"], "rows": concentration},
    ]


# ── INDUSTRY MEASURES ─────────────────────────────────────────────

INDUSTRIES = {
    "services": "Professional / IT services",
    "saas": "Software (SaaS)",
    "manufacturing": "Manufacturing",
    "retail": "Retail / consumer",
    "healthcare": "Healthcare",
}
_GUESS = {"saas": ("saas", "software"), "manufacturing": ("manufactur", "industrial"),
          "retail": ("retail", "consumer"), "healthcare": ("health", "medical", "dental"),
          "services": ("service", "consult")}


def guess_industry(text):
    text = (text or "").lower()
    return next((key for key, words in _GUESS.items() if any(w in text for w in words)), None)
