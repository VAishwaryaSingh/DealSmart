"""Builds seed/demo.db, the synthetic data served by the hosted read-only demo: one company, Project Birch.

The monthly ledger, the trial balance and the 36 months of balance sheet data all describe the same
fictional manufacturer and agree with each other (see scripts/generate_mock_birch.py), so one deal shows the
whole flow: EBITDA bridge, net debt and hidden liabilities, working capital peg, equity bridge.
"""
import os
import sys
from datetime import date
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
from services.net_debt import db as nd_db, hidden_scan  # noqa: E402
from services.nwc import db as nwc_db, engine as nwc_engine, narrative as nwc_narrative, parser as nwc_parser  # noqa: E402
from routes.new_company import _build  # noqa: E402

COMPLETION_MONTH = 3   # a sale completing in March 2026, three months after the December 2025 balance sheet date

# Built through the same path as a visitor's New Deal: ledger for the EBITDA work, trial balance for net debt
ledger = ROOT / "mock_data" / "birch_gl.csv"
tb_file = ROOT / "mock_data" / "sample_trial_balance_hidden.csv"
deal, _ = _build("Project Birch (synthetic demo)", "manufacturing",
                 "Fictional UK manufacturer. Ledger, trial balance and monthly balance sheet are synthetic and agree with each other",
                 (ledger.read_bytes(), "csv", ledger.name), (tb_file.read_bytes(), "csv", tb_file.name), None, date(2025, 12, 31))
assert database.get_module_status(deal, "dealscout_fdd")["status"] == "complete"

# Working capital peg from the 36 month file, fed into net debt the same way the button does
rows, notes = nwc_parser.parse((ROOT / "mock_data" / "sample_nwc_36m.csv").read_bytes(), "csv")
analysis = nwc_engine.run(rows, COMPLETION_MONTH)
nwc_db.save(deal, dict(rows=rows, notes=notes, analysis=analysis, illustrative=True,
                       narrative=nwc_narrative.draft(analysis)))
database.set_module_status(deal, "nwc_analyzer", "complete")

doc = nd_db.load(deal)
doc["settings"].update(multiple=6.5, basis="post", interest=[0, 210, 180], illustrative=False,
                       nwc_actual=round(analysis["summary"]["latest_nwc"], 3), nwc_peg=round(analysis["peg"]["value"], 3))
refs = {i["ref"] for i in doc["items"] if i["ref"] and i["ref"].lower() != "memo"}
doc["scan"] = hidden_scan.scan(doc["tb"], refs, use_claude=False)
nd_db.save(deal, doc)
s = doc["settings"]
print("built", SEED, "deal", deal, "EBITDA", s["ebitda_post"], "NWC actual", s["nwc_actual"], "peg", s["nwc_peg"],
      "flags", [(f["month"], f["kind"]) for f in analysis["flags"]])
