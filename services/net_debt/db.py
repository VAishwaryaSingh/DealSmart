"""One JSON document per deal: {settings, items, mapping}."""
import json

from services.database import db_conn

BLANK_SETTINGS = dict(
    dates=["Prior year 2", "Prior year 1", "Reference date"], basis="pre", mechanism="locked_box",
    ebitda_post=[0, 0, 0], rent=[0, 0, 0], interest=[0, 0, 0],
    multiple=0, nwc_actual=0, nwc_peg=0, nwc_manual=False, daily_accrual=0, days=0, leakage=0, illustrative=False,
)


def init_tables():
    with db_conn() as conn:
        conn.execute("""CREATE TABLE IF NOT EXISTS net_debt (
            deal_id INTEGER PRIMARY KEY REFERENCES deals(id) ON DELETE CASCADE,
            data    TEXT NOT NULL)""")


def load(deal_id):
    with db_conn() as conn:
        row = conn.execute("SELECT data FROM net_debt WHERE deal_id=?", (deal_id,)).fetchone()
    if not row:
        return None
    data = json.loads(row["data"])
    _live_nwc(deal_id, data["settings"])
    return data


def _live_nwc(deal_id, s):
    """When the deal has CapCurve data, actual NWC and the peg are read from it, so the two modules cannot disagree.
    Typed figures are used only if the user ticks 'type my own' on the Inputs page."""
    from services.nwc import db as nwc_db
    cap = nwc_db.load(deal_id)
    s["nwc_available"] = bool(cap)
    if cap and not s.get("nwc_manual"):
        s["nwc_actual"] = round(cap["analysis"]["summary"]["latest_nwc"], 3)
        s["nwc_peg"] = round(cap["analysis"]["peg"]["value"], 3)
        s["nwc_source"] = "capcurve"
    else:
        s["nwc_source"] = "manual"


def save(deal_id, data):
    items = data["items"]
    next_id = max((i.get("id") or 0 for i in items), default=0)
    for item in items:
        if not item.get("id"):
            next_id += 1
            item["id"] = next_id
    with db_conn() as conn:
        conn.execute("INSERT INTO net_debt (deal_id, data) VALUES (?,?) "
                     "ON CONFLICT(deal_id) DO UPDATE SET data=excluded.data", (deal_id, json.dumps(data)))
