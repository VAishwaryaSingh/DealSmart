"""Monthly NWC, rolling averages and day counts. Amounts in GBP '000.

Day counts use the balance at month end over the trailing three months (fewer at the start of the file):
  DSO = receivables / revenue x days,  DIO = inventory / COGS x days,  DPO = payables / COGS x days.
"""
import pandas as pd

DAYS_PER_MONTH = 365 / 12


def build(rows):
    df = pd.DataFrame(rows)
    df["nwc"] = df.receivables + df.inventory + df.other_ca - df.payables - df.other_cl
    df["trade_nwc"] = df.receivables + df.inventory - df.payables
    window = [min(3, i + 1) for i in range(len(df))]
    rev3 = [df.revenue.iloc[max(0, i - 2): i + 1].sum() for i in range(len(df))]
    cogs3 = [df.cogs.iloc[max(0, i - 2): i + 1].sum() for i in range(len(df))]
    days = [w * DAYS_PER_MONTH for w in window]
    df["dso"] = df.receivables / pd.Series(rev3) * pd.Series(days)
    df["dio"] = df.inventory / pd.Series(cogs3) * pd.Series(days)
    df["dpo"] = df.payables / pd.Series(cogs3) * pd.Series(days)
    df["ccc"] = df.dso + df.dio - df.dpo
    df["rolling12"] = df.nwc.rolling(12).mean()
    ltm_rev = df.revenue.rolling(12).sum()
    df["pct_revenue"] = df.rolling12 / ltm_rev * 100
    return df
