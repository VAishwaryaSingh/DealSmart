"""EBITDA statement view: rule-based QoE detection, colour grouping, and the
Reported / Change / Adjusted table.

Sign convention everywhere here is "effect on EBITDA": income positive, costs
negative, so Reported + Change = Adjusted on every line."""
from statistics import median

from services.dealscout_fdd import db as fdd_db

GROUPS = {
    "non_recurring": {"label": "Non-recurring items", "color": "#7B4FA0"},
    "owner_related": {"label": "Owner & related party", "color": "#1F6F8B"},
    "accounting": {"label": "Cut-off & accounting", "color": "#C77D12"},
    "non_operating": {"label": "Non-operating items", "color": "#3558B0"},
    "analyst": {"label": "Analyst / management", "color": "#8A6D3B"},
    "risk": {"label": "Risk to review (no change booked)", "color": "#B0306A"},
}

TYPE_GROUP = {
    "non_recurring_legal_settlement": "non_recurring",
    "restructuring_one_time": "non_recurring",
    "covid_era_grant": "non_recurring",
    "owner_compensation_normalization": "owner_related",
    "related_party_transaction": "owner_related",
    "discretionary_owner_expense": "owner_related",
    "revenue_cutoff_out_of_period": "accounting",
    "capitalized_cost_misclassification": "accounting",
    "fx_gain_loss": "non_operating",
    "insurance_proceeds": "non_operating",
    "asset_disposal_gain_loss": "non_operating",
    "other_addback": "analyst",
}

# First match wins, so specific phrases come before broad ones ("fx gain ...
# settlement" is FX, not a legal settlement).
RULES = [
    (("fx gain", "fx loss", "foreign exchange"), "fx_gain_loss",
     "Foreign-exchange movement is outside core trading, so it is removed.",
     "Is FX exposure recurring? Check hedging policy and prior-year FX results."),
    (("insurance payout", "insurance proceeds"), "insurance_proceeds",
     "Insurance recovery is not repeatable operating income.",
     "Obtain the claim file. Were the related lost margin or costs booked in the same period?"),
    (("covid", "furlough", "ppp loan", "grant income"), "covid_era_grant",
     "Government relief income will not recur.",
     "Agree to the grant claims and confirm no further relief sits in other accounts."),
    (("loss on sale", "gain on sale"), "asset_disposal_gain_loss",
     "Gain or loss on disposing of an asset is not part of operating earnings.",
     "Agree to the fixed asset register and sale agreement."),
    (("prior year", "true-up", "true up", "backdated"), "revenue_cutoff_out_of_period",
     "Entry relates to an earlier period and distorts the current run-rate.",
     "Which period was it earned or incurred in? Test other period-end journals."),
    (("related party", "related-party"), "related_party_transaction",
     "Related-party pricing may not be at market. Only the excess over a market rate should be "
     "adjusted, so no amount is booked until you enter it.",
     "Obtain the agreement and a market benchmark, then enter the excess amount."),
    (("restructuring settlement", "litigation", "legal settlement"), "non_recurring_legal_settlement",
     "One-off legal or settlement cost, added back.",
     "Confirm the matter is closed and review three years of legal fees for repeats."),
    (("severance", "restructuring", "relocation", "one-time", "one-off", "non-recurring"), "restructuring_one_time",
     "Described as one-time, so removed from run-rate earnings.",
     "Verify it is truly non-recurring and check for replacement hires or further phases."),
    (("owner discretionary", "owner bonus", "non-market compensation"), "owner_compensation_normalization",
     "Discretionary owner bonus, proposed as a full add-back. This assumes the owner's salary already "
     "covers the role at a market rate; if not, deduct the shortfall.",
     "Benchmark the owner's role and confirm what a replacement salary would cost."),
    (("settlement",), "non_recurring_legal_settlement",
     "Settlement item treated as one-off.",
     "Inspect the settlement agreement."),
]

OPERATING = ("revenue", "cogs", "opex")


def contribution(txn):
    """Effect of a ledger entry on EBITDA."""
    amount = txn.get("amount") or 0
    return amount if txn.get("account_type") == "revenue" else -amount


def rule_for(description):
    text = (description or "").lower()
    for keywords, adj_type, rationale, question in RULES:
        if any(k in text for k in keywords):
            return adj_type, rationale, question
    return None


def ensure_rule_adjustments(deal_id):
    """Propose adjustments from entry descriptions. Skipped when Claude has
    already classified the deal; never duplicates or resets existing rows."""
    adjustments = fdd_db.get_adjustments(deal_id)
    if any(a["source"] == "ai" for a in adjustments):
        return
    done = {a["transaction_id"] for a in adjustments}
    new = []
    for t in fdd_db.get_transactions(deal_id):
        if t["id"] in done or t["account_type"] not in OPERATING:
            continue
        match = rule_for(t["description"])
        if not match:
            continue
        adj_type, rationale, _ = match
        needs_amount = adj_type == "related_party_transaction"
        new.append({
            "transaction_id": t["id"], "tier": "diligence", "source": "rule",
            "adjustment_type": adj_type,
            "label": (t["description"] or t["account_name"])[:90],
            "impact_amount": 0 if needs_amount else round(-contribution(t), 2),
            "rationale": rationale, "included": True,
            "account_name": t["account_name"],
        })
    if new:
        fdd_db.save_adjustments(deal_id, new)


def find_risks(transactions, adjustments):
    """Entries worth questioning that carry no booked change: statistical
    outliers far above the account's typical size, and unquantified related-party items."""
    booked = {a["transaction_id"] for a in adjustments if a["impact_amount"]}
    sizes = {}
    for t in transactions:
        sizes.setdefault(t["account_name"], []).append(abs(t["amount"] or 0))
    typical = {name: median(v) for name, v in sizes.items()}

    risks = []
    for t in transactions:
        if t["account_type"] not in OPERATING or t["id"] in booked:
            continue
        usual = typical[t["account_name"]]
        match = rule_for(t["description"])
        if match and match[0] == "related_party_transaction":
            reason = "Related-party entry. Market-rate excess not yet quantified."
        elif t["is_anomaly"] and usual and abs(t["amount"] or 0) > 2.5 * usual:
            reason = f"{abs(t['amount']) / usual:.1f}x the typical entry in this account (£{usual:,.0f})."
        else:
            continue
        risks.append({**t, "reason": reason, "effect": contribution(t)})
    return sorted(risks, key=lambda r: -abs(r["effect"]))


def load(deal_id):
    transactions = fdd_db.get_transactions(deal_id)
    adjustments = fdd_db.get_adjustments(deal_id)
    by_id = {t["id"]: t for t in transactions}
    for a in adjustments:
        txn = by_id.get(a["transaction_id"])
        a["account_name"] = a.get("account_name") or (txn or {}).get("account_name")
        a["group"] = TYPE_GROUP.get(a["adjustment_type"], "analyst")
    return transactions, adjustments, find_risks(transactions, adjustments)


def build_statement(transactions, adjustments, risks):
    reported, section_of = {}, {}
    for t in transactions:
        name = t["account_name"]
        section_of[name] = t["account_type"]
        sign = 1 if t["account_type"] == "revenue" else -1
        reported[name] = reported.get(name, 0) + sign * (t["amount"] or 0)

    def row(kind, key, label, value, items, flagged):
        change = sum(a["impact_amount"] for a in items if a["included"])
        return {
            "kind": kind, "key": key, "label": label, "reported": value, "change": change,
            "adjusted": value + change,
            "items": items, "risks": flagged,
        }

    def account_rows(section):
        names = sorted((n for n, s in section_of.items() if s == section), key=lambda n: -abs(reported[n]))
        return [row("account", n, n, reported[n],
                    [a for a in adjustments if a["account_name"] == n],
                    [r for r in risks if r["account_name"] == n]) for n in names]

    def total(key, label, parts, extra_items=()):
        return row("total", key, label, sum(p["reported"] for p in parts),
                   [a for p in parts for a in p["items"]] + list(extra_items),
                   [r for p in parts for r in p["risks"]])

    sections = {s: account_rows(s) for s in OPERATING}
    placed = {a["id"] for rows in sections.values() for r in rows for a in r["items"]}
    unallocated = [a for a in adjustments if a["id"] not in placed]

    revenue = total("revenue", "Total revenue", sections["revenue"])
    cogs = total("cogs", "Total cost of sales", sections["cogs"])
    gross = total("gross_profit", "Gross profit", sections["revenue"] + sections["cogs"])
    opex = total("opex", "Total operating expenses", sections["opex"])
    ebitda = total("ebitda", "EBITDA", sections["revenue"] + sections["cogs"] + sections["opex"], unallocated)

    rows = [{"kind": "header", "label": "Revenue"}, *sections["revenue"], revenue,
            {"kind": "header", "label": "Cost of sales"}, *sections["cogs"], cogs, gross,
            {"kind": "header", "label": "Operating expenses"}, *sections["opex"], opex]
    if unallocated:
        rows.append(row("unallocated", "unallocated", "Adjustments not tied to an account", 0, unallocated, []))
    rows.append(ebitda)
    return rows


def group_totals(adjustments, risks):
    totals = []
    for key, g in GROUPS.items():
        if key == "risk":
            totals.append({"key": key, **g, "count": len(risks), "amount": None})
            continue
        items = [a for a in adjustments if a["group"] == key]
        totals.append({"key": key, **g, "count": len(items),
                       "amount": sum(a["impact_amount"] for a in items if a["included"])})
    return totals
