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

nd_db.save(deal, dict(settings=dict(example.SETTINGS), items=example.items(), mapping=example.mapping()))
database.set_module_status(deal, "net_debt_builder", "complete")

# CapCurve: the synthetic 36 month sample, ending at the same date as the net debt example (Sep-26)
from services.nwc import db as nwc_db, engine as nwc_engine, narrative as nwc_narrative, parser as nwc_parser  # noqa: E402

nwc_rows, nwc_notes = nwc_parser.parse((ROOT / "mock_data" / "sample_nwc_36m.csv").read_bytes(), "csv")
nwc_analysis = nwc_engine.run(nwc_rows)
nwc_db.save(deal, dict(rows=nwc_rows, notes=nwc_notes, analysis=nwc_analysis, illustrative=True,
                       narrative=nwc_narrative.draft(nwc_analysis)))
database.set_module_status(deal, "nwc_analyzer", "complete")

# Project Birch: built from the sample trial balance through the same path as a visitor's New Deal
from datetime import date  # noqa: E402
from routes.new_company import _build  # noqa: E402

tb_file = ROOT / "mock_data" / "sample_trial_balance_hidden.csv"
birch, _ = _build("Project Birch (synthetic demo)", "manufacturing",
                  "Fictional manufacturer built from a sample trial balance, for demonstration only",
                  None, (tb_file.read_bytes(), "csv", tb_file.name), None, date(2025, 12, 31))
doc = nd_db.load(birch)
doc["settings"].update(multiple=6.5, basis="post", interest=[0, 210, 180], illustrative=False,
                       nwc_peg=round(doc["settings"]["nwc_actual"] + 150, 3))
refs = {i["ref"] for i in doc["items"] if i["ref"] and i["ref"].lower() != "memo"}
doc["scan"] = hidden_scan.scan(doc["tb"], refs, use_claude=False)
nd_db.save(birch, doc)
print("built", SEED, "deals", deal, birch, "EBITDA", doc["settings"]["ebitda_post"],
      "NWC", doc["settings"]["nwc_actual"], doc["settings"]["nwc_peg"])
