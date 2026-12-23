"""Runs the whole analysis for one monthly file and returns plain JSON-able data for storage and display."""
import numpy as np

from services.nwc import metrics, peg, seasonality


def run(rows, completion_month=None, year_end_month=12):
    df = metrics.build(rows)
    dec = seasonality.decompose(df)
    # Pass 1 finds the obvious distortions. The trend and seasonal pattern are then re-fitted on the series with
    # those months interpolated, and the raw series is tested against that clean fit (pass 2), so a one-off or a
    # December dip does not drag the trend and make its neighbours look odd.
    first = seasonality.anomalies(df, dec, year_end_month)
    clean = df.copy()
    clean["nwc"] = peg.normalised_series(df, first)
    dec1 = seasonality.decompose(clean)
    against_clean = dict(dec1, resid=(df.nwc.to_numpy(float) - np.array(dec1["trend"]) - np.array(dec1["seasonal"])).tolist())
    flags = seasonality.anomalies(df, against_clean, year_end_month)
    clean["nwc"] = peg.normalised_series(df, flags)
    dec_norm = seasonality.decompose(clean)
    completion = completion_month or int(df.month.iloc[-1][5:7])
    proposal = peg.propose(df, dec_norm, flags, completion)
    series = [dict(month=r.month, revenue=r.revenue, cogs=r.cogs, receivables=r.receivables, inventory=r.inventory,
                   payables=r.payables, other_ca=r.other_ca, other_cl=r.other_cl, nwc=r.nwc,
                   rolling12=None if np.isnan(r.rolling12) else r.rolling12,
                   pct_revenue=None if np.isnan(r.pct_revenue) else r.pct_revenue,
                   dso=r.dso, dio=r.dio, dpo=r.dpo, ccc=r.ccc, trend=t, seasonal=s, normalised=n)
              for r, t, s, n in zip(df.itertuples(), dec["trend"], dec["seasonal"], proposal["normalised"])]
    proposal = {k: v for k, v in proposal.items() if k != "normalised"}
    return dict(series=series, flags=flags, seasonality=dict(raw=_plain(dec), normalised=_plain(dec_norm)),
                peg=proposal, completion_month=completion, year_end_month=year_end_month,
                summary=summary(df, series))


def _plain(dec):
    keep = ("index", "level", "amplitude", "amplitude_pct", "consistency", "structural", "peak_months",
            "trough_months", "years_observed")
    out = {k: dec[k] for k in keep}
    out["index"] = {int(m): float(v) for m, v in dec["index"].items()}
    return out


def summary(df, series):
    last, first12 = df.iloc[-1], df.iloc[:12]
    return dict(
        first_month=df.month.iloc[0], last_month=last.month, months=len(df),
        latest_nwc=float(last.nwc), latest_rolling12=float(last.rolling12), latest_pct_revenue=float(last.pct_revenue),
        latest_dso=float(last.dso), latest_dio=float(last.dio), latest_dpo=float(last.dpo), latest_ccc=float(last.ccc),
        ltm_revenue=float(df.revenue.iloc[-12:].sum()), prior_ltm_revenue=float(df.revenue.iloc[-24:-12].sum()),
        nwc_min=float(df.nwc.min()), nwc_max=float(df.nwc.max()),
        nwc_min_month=df.month.iloc[int(df.nwc.idxmin())], nwc_max_month=df.month.iloc[int(df.nwc.idxmax())],
        first_rolling12=float(df.rolling12.dropna().iloc[0]),
    )
