# DealSmart

**Live demo (read-only):** https://vaishwaryasingh.github.io/DealSmart/

**Try it with your own files:** https://dealsmart-sx5j.onrender.com (free hosting, so the first visit can take about a minute; do not upload confidential data)

A portfolio project showing financial due diligence workflows. All sample company data is synthetic. The demo is one fictional UK manufacturer, Project Birch: its monthly ledger, trial balance and 36-month balance sheet agree with each other, so you can follow one deal from EBITDA to net debt to the working capital peg to equity value.

## What is built
- **DealScout FDD:** EBITDA statement (Reported, Change, Adjusted), ledger reconciliation, trends and bridge, red flags, industry measures, revenue quality, Excel databook.
- **Net Debt Schedule:** adjusted net debt, enterprise-to-equity bridge, buyer and seller positions, double-counting and completeness checks, Excel export.
- **NWC Peg Analyzer (CapCurve):** 24 to 36 months of balance sheet data in; NWC, DSO, DIO and DPO, 12-month rolling average, seasonal decomposition, flagged months (year-end window dressing, one-offs), four target peg methods with a proposed peg, a draft NWC narrative (Claude, with template fallback) and Excel export. One click feeds the peg and latest NWC into the Net Debt bridge. Sample data is synthetic.
- **Hidden liabilities scan:** reads balance sheet accounts from a trial balance, flags possible debt-like items and restricted cash against a knowledge base, and shows their effect on equity value. Amounts always come from the trial balance. Without an API key only account-name rules run.
- Other modules in the sidebar are not built yet.

Without an Anthropic API key, adjustments are proposed by keyword rules. Industry ranges marked "Illustrative" are placeholders, not published benchmarks.

![EBITDA statement](docs/screenshots/ebitda-statement.png)

![Equity bridge](docs/screenshots/equity-bridge.png)

![Hidden liabilities scan](docs/screenshots/hidden-liabilities-scan.png)

## Run locally
    pip install torch==2.5.1 --index-url https://download.pytorch.org/whl/cpu
    pip install -r requirements.txt
    cp .env.example .env
    python3 app.py          # http://127.0.0.1:5003

The local app has no login. Keep it on your own machine.

## Try it with your own files
**New Deal** takes a general ledger and/or a trial balance, plus optional financial statements (CSV, Excel, or PDF with your own Anthropic key).

[Deploy to Render](https://render.com/deploy?repo=https://github.com/VAishwaryaSingh/DealSmart) runs `wsgi.py` as a public test site: each browser gets a private temporary workspace, keys are held in memory only, and the small server uses simpler text matching than the local language model. Do not upload confidential data.
Rebuild the demo data with `python3 scripts/build_demo_db.py` (needs the full local install).

The GitHub Pages demo is a static snapshot of that read-only app: `python3 scripts/build_static_site.py` writes it to `site/`.

## Data sources
- NYU Stern (Damodaran) sector margin averages, January 2026
- CFO Pal UK balance sheet quartiles (Open Government Licence v3.0)
- The SaaS CFO 2026 planning ranges
- ReadyRatios US ratios (linked; figures are not included in this repository)
- ICAEW Corporate Finance Faculty Best-Practice Guideline 64, Completion Mechanisms
