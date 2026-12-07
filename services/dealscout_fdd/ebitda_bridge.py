def compute_reported_ebitda(accounts, transactions, override_amount=None):
    """Reported EBITDA basis. If the user supplied a figure directly (usually more
    reliable than a GL-derived estimate), use it; otherwise derive from classified accounts."""
    revenue_total = sum(t.get("amount") or 0 for t in transactions if t.get("account_type") == "revenue")

    if override_amount is not None:
        return round(override_amount, 2), "user_supplied", round(revenue_total, 2)

    cogs_total = sum(t.get("amount") or 0 for t in transactions if t.get("account_type") == "cogs")
    opex_total = sum(t.get("amount") or 0 for t in transactions if t.get("account_type") == "opex")
    reported = revenue_total - cogs_total - opex_total
    return round(reported, 2), "gl_derived", round(revenue_total, 2)


def compute_bridge(reported_ebitda, adjustments):
    """adjustments: list of dicts with tier ('management'/'diligence'), impact_amount, included.
    Returns the 3-tier bridge: Reported -> Management-Adjusted -> Normalized."""
    management = [a for a in adjustments if a.get("tier") == "management" and a.get("included")]
    diligence = [a for a in adjustments if a.get("tier") == "diligence" and a.get("included")]

    management_adjusted = reported_ebitda + sum(a["impact_amount"] for a in management)
    normalized = management_adjusted + sum(a["impact_amount"] for a in diligence)

    return {
        "reported_ebitda": round(reported_ebitda, 2),
        "management_adjusted_ebitda": round(management_adjusted, 2),
        "normalized_ebitda": round(normalized, 2),
    }
