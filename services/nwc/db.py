"""One JSON document per deal: the parsed monthly rows, the analysis, and the narrative."""
import json

from services.database import db_conn


def init_tables():
    with db_conn() as conn:
        conn.execute("""CREATE TABLE IF NOT EXISTS nwc (
            deal_id INTEGER PRIMARY KEY REFERENCES deals(id) ON DELETE CASCADE,
            data    TEXT NOT NULL)""")


def load(deal_id):
    with db_conn() as conn:
        row = conn.execute("SELECT data FROM nwc WHERE deal_id=?", (deal_id,)).fetchone()
    return json.loads(row["data"]) if row else None


def save(deal_id, data):
    with db_conn() as conn:
        conn.execute("INSERT INTO nwc (deal_id, data) VALUES (?,?) "
                     "ON CONFLICT(deal_id) DO UPDATE SET data=excluded.data", (int(deal_id), json.dumps(data)))
