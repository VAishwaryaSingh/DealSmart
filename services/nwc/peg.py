"""Target peg candidates. Amounts in GBP '000. Every figure here is computed; the model never supplies one."""
import numpy as np


def normalised_series(df, flags):
    """NWC with flagged months replaced by a straight line between the nearest unflagged months."""
    x = df.nwc.to_numpy(float).copy()
    bad = {f["i"] for f in flags}
    good = [i for i in range(len(x)) if i not in bad]
    for i in bad:
        x[i] = float(np.interp(i, good, x[good]))
    return x


def propose(df, dec, flags, completion_month):
    """completion_month: 1-12, the calendar month the deal is expected to complete in."""
    x = df.nwc.to_numpy(float)
    norm = normalised_series(df, flags)
    last12, last24 = x[-12:], x[-24:]
    norm12 = float(norm[-12:].mean())
    seasonal_adj = float(dec["index"].get(completion_month, 0.0))
    at_completion = norm12 + seasonal_adj
    ltm_rev = float(df.revenue.iloc[-12:].sum())
    candidates = [
        dict(key="avg12", label="Simple 12-month average", value=float(last12.mean()),
             note="As reported, including any distorted months"),
        dict(key="avg24", label="Simple 24-month average", value=float(last24.mean()),
             note="Smooths one year of noise but includes growth lag"),
        dict(key="norm12", label="Normalised 12-month average", value=norm12,
             note="Flagged months replaced by interpolation: the annual normal level"),
        dict(key="completion", label="Seasonally adjusted for completion month", value=at_completion,
             note="Normalised level plus the seasonal index for the completion month"),
    ]
    if dec["structural"]:
        rec = "completion"
        why = "NWC is structurally seasonal, so the peg should reflect the expected level in the completion month."
    else:
        rec = "norm12"
        why = "Seasonality is not material, so the normalised annual average is the fairest baseline."
    values = [c["value"] for c in candidates]
    for c in candidates:
        c["pct_revenue"] = c["value"] / ltm_rev * 100 if ltm_rev else None
    return dict(candidates=candidates, recommended=rec, why=why, low=float(min(values)), high=float(max(values)),
                completion_month=completion_month, seasonal_adj=seasonal_adj, norm12=norm12,
                latest=float(x[-1]), latest_month=df.month.iloc[-1], ltm_revenue=ltm_rev,
                value=next(c["value"] for c in candidates if c["key"] == rec),
                normalised=norm.tolist())
