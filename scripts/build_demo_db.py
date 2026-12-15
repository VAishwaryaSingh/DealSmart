"""Builds seed/demo.db, the synthetic data served by the hosted read-only demo."""
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SEED = ROOT / "seed" / "demo.db"
SEED.parent.mkdir(exist_ok=True)
SEED.unlink(missing_ok=True)
os.environ["DEALSMART_DB"] = str(SEED)
os.environ["ANTHROPIC_API_KEY"] = ""
sys.path.insert(0, str(ROOT))

from app import app  # noqa: E402,F401  (creates the tables)
from services import database  # noqa: E402
from services.dealscout_fdd import analytics, statement, tieout  # noqa: E402
from services.dealscout_fdd.pipeline import run_fdd_pipeline  # noqa: E402
from services import shared_uploads  # noqa: E402
from services.net_debt import db as nd_db, example, hidden_scan  # noqa: E402

deal = database.create_deal("Project Alder (synthetic demo)", "IT services",
                            "Fictional company and data, for demonstration only")
ledger = ROOT / "mock_data" / "sample_gl_clean.csv"
run_fdd_pipeline(deal, ledger.read_bytes(), ledger.name, "csv")
status = database.get_module_status(deal, "dealscout_fdd")
assert status["status"] == "complete", status

full = statement.load(deal)
for period in analytics.periods(full[0]):
    if period["key"] == "all":
        continue
    rows = statement.build_statement(*analytics.in_period(period, *full))
    totals = {r["key"]: r["reported"] for r in rows if r["kind"] == "total"}
    # a small invented difference on the latest year, to show the comparison working
    gap = 1850 if period["key"] == "p0" else 0
    tieout.save(deal, period["label"], round(totals["revenue"], 2), round(-totals["cogs"], 2),
                round(-totals["opex"] + gap, 2), "Synthetic management accounts (demo)")

document = dict(settings=dict(example.SETTINGS), items=example.items(), mapping=example.mapping())
# sample trial balance with hidden items, and its rule-based scan (no API key in the seed)
tb_file = ROOT / "mock_data" / "sample_trial_balance_hidden.csv"
tb_lines, has_prior, _ = shared_uploads.parse_trial_balance(tb_file.read_bytes(), "csv")
document["tb"] = [l for l in tb_lines if not l["pl"]]
document["tb_has_prior"] = has_prior
document["scan"] = hidden_scan.scan(document["tb"], set(), use_claude=False)
nd_db.save(deal, document)
database.set_module_status(deal, "net_debt_builder", "complete")
print("built", SEED, "deal", deal)
