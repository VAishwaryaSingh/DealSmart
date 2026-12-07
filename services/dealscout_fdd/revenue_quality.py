import numpy as np
import pandas as pd


def _revenue_txns(df):
    rev = df[(df["account_type"] == "revenue") & df["customer"].notna() & (df["customer"] != "")]
    return rev.copy()


def compute_concentration(df, top_n=10):
    """Top-N customer revenue concentration + HHI. Returns (rows, hhi) or ([], None) if no customer data."""
    rev = _revenue_txns(df)
    if rev.empty:
        return [], None

    by_cust = rev.groupby("customer")["amount"].sum().sort_values(ascending=False)
    total = by_cust.sum()
    if total <= 0:
        return [], None

    pct = (by_cust / total * 100)
    hhi = round((pct ** 2).sum(), 1)

    rows = []
    for rank, (cust, amt) in enumerate(by_cust.head(top_n).items(), start=1):
        rows.append({
            "customer": cust,
            "revenue": round(float(amt), 2),
            "pct_of_total": round(float(pct[cust]), 2),
            "rank": rank,
        })
    return rows, hhi


def _bridge_category(prior, current):
    if prior <= 0 and current > 0:
        return "new"
    if current <= 0 and prior > 0:
        return "churned"
    if current > prior:
        return "growth"
    if current < prior:
        return "contraction"
    return "flat"


def compute_customer_bridge(df, top_n=10, split=None):
    """Period-over-period revenue bridge for the top-N customers plus an 'All Other
    Customers' bucket. Compares before and from `split`; by default the two halves of
    the date range."""
    rev = _revenue_txns(df)
    if rev.empty or rev["customer"].nunique() == 0:
        return []

    min_date, max_date = rev["txn_date"].min(), rev["txn_date"].max()
    midpoint = pd.Timestamp(split) if split else min_date + (max_date - min_date) / 2

    prior = rev[rev["txn_date"] < midpoint].groupby("customer")["amount"].sum()
    current = rev[rev["txn_date"] >= midpoint].groupby("customer")["amount"].sum()

    combined = pd.DataFrame({"prior": prior, "current": current}).fillna(0.0)
    combined["delta"] = combined["current"] - combined["prior"]

    top = combined.sort_values("current", ascending=False).head(top_n)
    other = combined.drop(top.index)

    rows = []
    rank = 1
    for cust, row in top.iterrows():
        rows.append({
            "customer": cust,
            "category": _bridge_category(row["prior"], row["current"]),
            "amount": round(float(row["delta"]), 2),
            "rank": rank,
        })
        rank += 1

    if not other.empty:
        other_prior = float(other["prior"].sum())
        other_current = float(other["current"].sum())
        rows.append({
            "customer": "All Other Customers",
            "category": _bridge_category(other_prior, other_current),
            "amount": round(other_current - other_prior, 2),
            "rank": rank,
        })

    return rows


def compute_cohort_retention(df, max_offset=11):
    """Monthly cohort revenue retention: for each cohort (customer's first-seen month),
    tracks revenue retained relative to the cohort's first-month revenue."""
    rev = _revenue_txns(df)
    if rev.empty:
        return []

    rev = rev.copy()
    rev["period"] = rev["txn_date"].dt.to_period("M")
    monthly = rev.groupby(["customer", "period"])["amount"].sum().reset_index()

    first_period = monthly.groupby("customer")["period"].min().rename("cohort_period")
    monthly = monthly.merge(first_period, on="customer")
    monthly["period_offset"] = monthly["period"].apply(lambda p: p.ordinal) - \
        monthly["cohort_period"].apply(lambda p: p.ordinal)

    grouped = monthly.groupby(["cohort_period", "period_offset"])["amount"].sum().reset_index()
    base = grouped[grouped["period_offset"] == 0].set_index("cohort_period")["amount"]

    rows = []
    for _, row in grouped.iterrows():
        if row["period_offset"] > max_offset:
            continue
        base_amt = base.get(row["cohort_period"])
        retention = round(float(row["amount"]) / float(base_amt) * 100, 1) if base_amt else None
        rows.append({
            "cohort_period": str(row["cohort_period"]),
            "period_offset": int(row["period_offset"]),
            "revenue_amount": round(float(row["amount"]), 2),
            "retention_pct": retention,
        })
    return rows


def compute_price_volume(df):
    """Month-over-month revenue growth decomposed into price effect and volume effect.
    Volume is proxied by transaction count (no unit/quantity column in a typical GL export) —
    this proxy is surfaced to the user in the methodology page, not hidden."""
    rev = df[df["account_type"] == "revenue"]
    if rev.empty:
        return []

    rev = rev.copy()
    rev["period"] = rev["txn_date"].dt.to_period("M")
    monthly = rev.groupby("period").agg(revenue=("amount", "sum"), txn_count=("amount", "count")).reset_index()
    monthly = monthly.sort_values("period").reset_index(drop=True)
    monthly["avg_price"] = monthly["revenue"] / monthly["txn_count"].replace(0, np.nan)

    rows = []
    prev = None
    for _, row in monthly.iterrows():
        if prev is not None:
            p0, q0 = prev["avg_price"], prev["txn_count"]
            p1, q1 = row["avg_price"], row["txn_count"]
            if pd.isna(p0) or pd.isna(p1):
                prev = row
                continue
            price_effect = (p1 - p0) * q0
            volume_effect = (q1 - q0) * p1
            total_growth = float(row["revenue"] - prev["revenue"])
            rows.append({
                "period": str(row["period"]),
                "price_effect": round(float(price_effect), 2),
                "volume_effect": round(float(volume_effect), 2),
                "total_growth": round(total_growth, 2),
            })
        prev = row
    return rows


def analyze_revenue_quality(df):
    concentration_rows, hhi = compute_concentration(df)
    return {
        "concentration": concentration_rows,
        "hhi": hhi,
        "bridge": compute_customer_bridge(df),
        "cohort_retention": compute_cohort_retention(df),
        "price_volume": compute_price_volume(df),
        "has_customer_data": len(concentration_rows) > 0,
    }
