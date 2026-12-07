import sqlite3
import os
from contextlib import contextmanager
from contextvars import ContextVar

DB_PATH = os.environ.get("DEALSMART_DB") or os.path.join(os.path.dirname(os.path.dirname(__file__)), "dealsmart.db")


# set per request in "try it" mode, so each visitor has a separate database
current_db = ContextVar("current_db", default=None)


def get_db():
    conn = sqlite3.connect(current_db.get() or DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


@contextmanager
def db_conn():
    """Guarantees the connection is closed (and any dangling transaction rolled
    back) even on exception — a bare get_db()/commit()/close() sequence leaks an
    open transaction (and its write lock) if anything raises before commit()."""
    conn = get_db()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db():
    with db_conn() as conn:
        conn.executescript("""
            CREATE TABLE IF NOT EXISTS deals (
                id           INTEGER PRIMARY KEY AUTOINCREMENT,
                name         TEXT NOT NULL,
                industry     TEXT,
                description  TEXT,
                created_at   TEXT DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS deal_modules (
                id            INTEGER PRIMARY KEY AUTOINCREMENT,
                deal_id       INTEGER NOT NULL REFERENCES deals(id) ON DELETE CASCADE,
                module_key    TEXT NOT NULL,
                status        TEXT DEFAULT 'not_started',
                step          TEXT,
                error_message TEXT,
                updated_at    TEXT DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(deal_id, module_key)
            );
        """)

    from services.dealscout_fdd.db import init_fdd_tables
    init_fdd_tables()


# ── DEALS ─────────────────────────────────────────────────────────

def create_deal(name, industry=None, description=None):
    with db_conn() as conn:
        cur = conn.execute(
            "INSERT INTO deals (name, industry, description) VALUES (?,?,?)",
            (name, industry, description),
        )
        deal_id = cur.lastrowid
    return deal_id


def get_deal(deal_id):
    with db_conn() as conn:
        row = conn.execute("SELECT * FROM deals WHERE id=?", (deal_id,)).fetchone()
    return dict(row) if row else None


def list_deals():
    with db_conn() as conn:
        rows = conn.execute("SELECT * FROM deals ORDER BY created_at DESC").fetchall()
    return [dict(r) for r in rows]


def delete_deal(deal_id):
    with db_conn() as conn:
        conn.execute("DELETE FROM deals WHERE id=?", (deal_id,))


# ── DEAL MODULES ──────────────────────────────────────────────────

def get_module_statuses(deal_id):
    with db_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM deal_modules WHERE deal_id=?", (deal_id,)
        ).fetchall()
    return {r["module_key"]: dict(r) for r in rows}


def set_module_status(deal_id, module_key, status, step=None, error_message=None):
    with db_conn() as conn:
        conn.execute("""
            INSERT INTO deal_modules (deal_id, module_key, status, step, error_message, updated_at)
            VALUES (?,?,?,?,?, CURRENT_TIMESTAMP)
            ON CONFLICT(deal_id, module_key) DO UPDATE SET
                status=excluded.status, step=excluded.step,
                error_message=excluded.error_message, updated_at=CURRENT_TIMESTAMP
        """, (deal_id, module_key, status, step, error_message))


def get_module_status(deal_id, module_key):
    with db_conn() as conn:
        row = conn.execute(
            "SELECT * FROM deal_modules WHERE deal_id=? AND module_key=?",
            (deal_id, module_key),
        ).fetchone()
    return dict(row) if row else None
