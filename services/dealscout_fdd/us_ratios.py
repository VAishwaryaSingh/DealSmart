"""US listed-company ratio medians by SIC group, from ReadyRatios
(https://www.readyratios.com/sec/industry/). The site's terms do not clearly allow
republishing, so the figures live in an untracked local file; without it the app
only links to the source."""
import json
from pathlib import Path

BASE_URL = "https://www.readyratios.com/sec/industry/"
YEAR = 2024

RATIOS = (("gross_margin", "Gross margin", "{:.1f}%"),
          ("operating_margin", "Operating margin", "{:.1f}%"),
          ("profit_margin", "Profit margin", "{:.1f}%"),
          ("current", "Current ratio", "{:.2f}x"),
          ("quick", "Quick ratio", "{:.2f}x"),
          ("debt", "Debt ratio", "{:.2f}"),
          ("receivable_days", "Receivables turnover", "{:.0f} days"),
          ("inventory_days", "Inventory turnover", "{:.0f} days"))


_LOCAL = Path(__file__).with_name("us_ratios_local.json")
_VALUES = json.loads(_LOCAL.read_text()) if _LOCAL.exists() else {}
AVAILABLE = bool(_VALUES)


def _sector(key, code, name):
    return {"name": name, "code": code, "url": f"{BASE_URL}{code}/", "values": _VALUES.get(key, {})}


BY_INDUSTRY = {key: _sector(key, code, name) for key, code, name in (
    ("services", "73", "Business Services (SIC 73, includes software)"),
    ("saas", "73", "Business Services (SIC 73, includes software)"),
    ("manufacturing", "35", "Industrial and Commercial Machinery and Computer Equipment (SIC 35)"),
    ("retail", "G", "Retail Trade (SIC division G)"),
    ("healthcare", "80", "Health Services (SIC 80)"),
)}
