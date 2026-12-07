"""Ties ledger totals to figures from the company's accounts, per 12-month period."""
from services.database import db_conn

LINES = (("revenue", "Revenue"), ("cogs", "Cost of sales"), ("opex", "Operating expenses"))
TOLERANCE = 0.005  # 0.5% of the accounts figure


def init_table():
    with db_conn() as conn:
        conn.execute("""CREATE TABLE IF NOT EXISTS fdd_tieout (
            deal_id INTEGER NOT NULL REFERENCES deals(id) ON DELETE CASCADE,
            period_label TEXT NOT NULL, revenue REAL, cogs REAL, opex REAL, source TEXT,
            PRIMARY KEY (deal_id, period_label))""")


def load(deal_id):
    with db_conn() as conn:
        rows = conn.execute("SELECT * FROM fdd_tieout WHERE deal_id=?", (deal_id,)).fetchall()
    return {r["period_label"]: dict(r) for r in rows}


def save(deal_id, label, revenue, cogs, opex, source):
    with db_conn() as conn:
        conn.execute("INSERT OR REPLACE INTO fdd_tieout VALUES (?,?,?,?,?,?)",
                     (deal_id, label, revenue, cogs, opex, source))


def compare(rows, figures):
    """rows: statement rows for the period. Costs are compared as positive amounts."""
    totals = {r["key"]: r["reported"] for r in rows if r["kind"] == "total"}
    ledger = {"revenue": totals["revenue"], "cogs": -totals["cogs"], "opex": -totals["opex"]}
    out = []
    for key, title in LINES + (("ebitda", "EBITDA"),):
        if key == "ebitda":
            book = ledger["revenue"] - ledger["cogs"] - ledger["opex"]
            accounts = figures and figures["revenue"] - figures["cogs"] - figures["opex"]
        else:
            book, accounts = ledger[key], figures and figures[key]
        difference = None if figures is None else book - accounts
        ok = None if figures is None else abs(difference) <= max(1.0, abs(accounts) * TOLERANCE)
        out.append(dict(title=title, ledger=book, accounts=accounts, difference=difference, ok=ok))
    return out


def status(rows, figures):
    if figures is None:
        return "none"
    return "ok" if all(c["ok"] for c in compare(rows, figures)) else "differences"
