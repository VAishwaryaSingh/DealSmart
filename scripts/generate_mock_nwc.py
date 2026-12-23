"""Writes mock_data/sample_nwc_36m.csv: 36 months of synthetic balance sheet data, GBP '000.

Built-in features for the analysis to find: a seasonal inventory build before Q4, higher receivables
after the Q4 sales peak, a year-end receivables collection push with stretched payables every December
(window dressing), and one late payment from a large customer in a single month (a one-off).
"""
import csv
import math
from pathlib import Path

import numpy as np

OUT = Path(__file__).resolve().parent.parent / "mock_data" / "sample_nwc_36m.csv"
rng = np.random.default_rng(23)

START_YEAR, START_MONTH = 2023, 10          # Oct 2023 to Sep 2026
SEASON = {1: -.12, 2: -.10, 3: -.02, 4: 0.0, 5: .02, 6: .03, 7: -.03, 8: -.06, 9: .04, 10: .11, 11: .15, 12: .08}
TARGET_LAST_NWC = 3200.0                    # ties to the worked net debt example


def main():
    rows = []
    for n in range(36):
        year = START_YEAR + (START_MONTH - 1 + n) // 12
        month = (START_MONTH - 1 + n) % 12 + 1
        growth = 1.07 ** (n / 12)
        revenue = 2150 * growth * (1 + SEASON[month]) * (1 + rng.normal(0, .015))
        cogs = revenue * (.66 + rng.normal(0, .005))
        prev_rev = rows[-1]["revenue"] if rows else revenue
        ar = (0.55 * revenue + 0.45 * prev_rev) * 1.45
        # stock is built ahead of the Q4 peak and run down by year end
        build = {7: .04, 8: .09, 9: .15, 10: .17, 11: .08, 12: -.06, 1: -.08, 2: -.05}.get(month, 0)
        inv = 1900 * growth * (1 + build) * (1 + rng.normal(0, .01))
        ap = cogs * 1.55 * (1 + rng.normal(0, .015))
        other_ca = 240 * growth
        other_cl = 520 * growth * (1 + rng.normal(0, .01))
        if month == 12:                         # window dressing: collect hard, pay late, stock run down
            ar *= .82
            ap *= 1.12
            inv *= .97
        if (year, month) == (2025, 5):          # a large customer pays a month late
            ar += 640
        rows.append(dict(month=f"{year}-{month:02d}", revenue=revenue, cogs=cogs, receivables=ar,
                         inventory=inv, payables=ap, other_ca=other_ca, other_cl=other_cl))
    last = rows[-1]
    shift = TARGET_LAST_NWC - (last["receivables"] + last["inventory"] + last["other_ca"] - last["payables"] - last["other_cl"])
    for r in rows:
        r["other_ca"] += shift
    OUT.parent.mkdir(exist_ok=True)
    with open(OUT, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["Month", "Revenue", "COGS", "Trade receivables", "Inventory", "Trade payables",
                    "Other current assets", "Other current liabilities"])
        for r in rows:
            w.writerow([r["month"]] + [round(r[k], 1) for k in
                       ("revenue", "cogs", "receivables", "inventory", "payables", "other_ca", "other_cl")])
    print("wrote", OUT, "last NWC", TARGET_LAST_NWC)


if __name__ == "__main__":
    main()
