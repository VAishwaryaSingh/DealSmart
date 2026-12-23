"""Additive decomposition of monthly NWC and anomaly tests, numpy/pandas only.

NWC = trend + seasonal + residual. Trend is a centred 2x12 moving average, extended to the ends with a
straight line fitted to it. The seasonal index of a calendar month is the median of (NWC - trend) for that
month over the years (three for a 36 month file), adjusted to sum to zero. The residual is what is left, so the three parts add back
to NWC exactly.
"""
import numpy as np
import pandas as pd

AMPLITUDE_LIMIT = 0.08     # seasonal range as a share of average NWC
CONSISTENCY_LIMIT = 0.75   # share of year-observations that agree in sign with the month's index
Z_LIMIT = 3.0
MATERIAL_LIMIT = 0.07      # an outlier must also be this share of average NWC, or it is noise
YEAR_END_LIMIT = 0.05      # year-end move against neighbouring months, as a share of average NWC


def _trend(x):
    n = len(x)
    ma = np.full(n, np.nan)
    for t in range(6, n - 6):
        ma[t] = (0.5 * x[t - 6] + x[t - 5: t + 6].sum() + 0.5 * x[t + 6]) / 12
    idx = np.arange(n)
    ok = ~np.isnan(ma)
    slope, intercept = np.polyfit(idx[ok], ma[ok], 1)
    trend = np.where(ok, ma, intercept + slope * idx)
    return trend, ma


def decompose(df):
    """df from metrics.build(). Returns a dict, with series as lists aligned to df rows."""
    x = df.nwc.to_numpy(float)
    months = [int(m[5:7]) for m in df.month]
    trend, ma = _trend(x)
    raw = x - trend
    by_month = {m: [raw[i] for i in range(len(x)) if months[i] == m] for m in range(1, 13)}
    index = {m: float(np.median(v)) if v else 0.0 for m, v in by_month.items()}   # median: one odd year cannot move it
    centre = float(np.mean(list(index.values())))
    index = {m: v - centre for m, v in index.items()}
    seasonal = np.array([index[m] for m in months])
    resid = x - trend - seasonal
    level = float(np.mean(np.abs(trend)))
    amplitude = max(index.values()) - min(index.values())
    agree = []
    for m, obs in by_month.items():
        agree += [np.sign(o - centre) == np.sign(index[m]) for o in obs if index[m] != 0]
    consistency = float(np.mean(agree)) if agree else 0.0
    structural = bool(level > 0 and amplitude / level >= AMPLITUDE_LIMIT and consistency >= CONSISTENCY_LIMIT)
    ordered = sorted(index, key=index.get)
    return dict(
        trend=trend.tolist(), seasonal=seasonal.tolist(), resid=resid.tolist(), index=index,
        level=level, amplitude=float(amplitude), amplitude_pct=float(amplitude / level * 100) if level else 0.0,
        consistency=consistency, structural=structural, peak_months=ordered[::-1][:2], trough_months=ordered[:2],
        years_observed=len(df) / 12,
    )


def anomalies(df, dec, year_end_month=12):
    """Flags months whose NWC is not representative. Returns a list of dicts sorted by month."""
    x = df.nwc.to_numpy(float)
    resid = np.array(dec["resid"])
    mad = float(np.median(np.abs(resid - np.median(resid)))) * 1.4826 or 1e-9
    z = (resid - np.median(resid)) / mad
    flags = {}
    level = dec["level"] or 1.0
    for i, zi in enumerate(z):
        if abs(zi) >= Z_LIMIT and abs(resid[i]) / level >= MATERIAL_LIMIT:
            flags[i] = dict(kind="outlier", z=float(zi), amount=float(resid[i]),
                            reason="NWC is far from its trend and seasonal pattern (one-off)")
    year_end = []
    for i in range(1, len(x) - 1):
        if int(df.month.iloc[i][5:7]) == year_end_month:
            move = x[i] - (x[i - 1] + x[i + 1]) / 2
            year_end.append((i, float(move)))
    big = [(i, m) for i, m in year_end if abs(m) / level >= YEAR_END_LIMIT]
    same_sign = len({np.sign(m) for _, m in big}) == 1
    if len(big) >= 2 and same_sign:
        for i, move in big:
            flags.setdefault(i, dict(kind="year_end", z=float(z[i]), amount=move, reason=""))
            flags[i].update(kind="year_end", amount=move, reason=(
                "Year-end NWC is %s the neighbouring months and reverses, a repeating window dressing pattern"
                % ("below" if move < 0 else "above")))
        # the last month has no following month to compare with, so it can only be caught as an outlier;
        # if it is a year-end month with the same sign as the repeating pattern, call it that
        sign = next(iter({np.sign(m) for _, m in big}))
        for i, f in flags.items():
            if f["kind"] == "outlier" and int(df.month.iloc[i][5:7]) == year_end_month and np.sign(f["amount"]) == sign:
                f.update(kind="year_end", reason="Year-end NWC is %s its normal level, the same repeating window dressing pattern"
                         % ("below" if sign < 0 else "above"))
    return [dict(i=i, month=df.month.iloc[i], nwc=float(x[i]), **flags[i]) for i in sorted(flags)]
