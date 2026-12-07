# DealSmart

**Live demo (read-only):** https://vaishwaryasingh.github.io/DealSmart/

A portfolio project showing financial due diligence workflows. All sample company data is synthetic.

## What is built
- **DealScout FDD:** EBITDA statement (Reported, Change, Adjusted), ledger reconciliation, trends and bridge, red flags, industry measures, revenue quality, Excel databook.
- **Net Debt Schedule:** adjusted net debt, enterprise-to-equity bridge, buyer and seller positions, double-counting and completeness checks, Excel export.
- Other modules in the sidebar are not built yet.

Without an Anthropic API key, adjustments are proposed by keyword rules. Industry ranges marked "Illustrative" are placeholders, not published benchmarks.

![EBITDA statement](docs/screenshots/ebitda-statement.png)

![Equity bridge](docs/screenshots/equity-bridge.png)

## Run locally
    pip install torch==2.5.1 --index-url https://download.pytorch.org/whl/cpu
    pip install -r requirements.txt
    cp .env.example .env
    python3 app.py          # http://127.0.0.1:5003

The local app has no login. Keep it on your own machine.

## Hosted demo
`render.yaml` runs `wsgi.py`: a read-only copy of `seed/demo.db`, with uploads, edits and deletes refused.
Rebuild the demo data with `python3 scripts/build_demo_db.py` (needs the full local install).

The GitHub Pages demo is a static snapshot of that read-only app: `python3 scripts/build_static_site.py` writes it to `site/`.

## Data sources
- NYU Stern (Damodaran) sector margin averages, January 2026
- CFO Pal UK balance sheet quartiles (Open Government Licence v3.0)
- The SaaS CFO 2026 planning ranges
- ReadyRatios US ratios (linked; figures are not included in this repository)
- ICAEW Corporate Finance Faculty Best-Practice Guideline 64, Completion Mechanisms
