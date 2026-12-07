import json

from services.database import db_conn

# QoE adjustment taxonomy — mirrors how a real Quality of Earnings report
# categorizes normalization items, not just "statistical outlier".
ADJUSTMENT_TYPES = [
    "non_recurring_legal_settlement",
    "owner_compensation_normalization",
    "related_party_transaction",
    "revenue_cutoff_out_of_period",
    "capitalized_cost_misclassification",
    "covid_era_grant",
    "fx_gain_loss",
    "insurance_proceeds",
    "asset_disposal_gain_loss",
    "restructuring_one_time",
    "discretionary_owner_expense",
    "other_addback",
    "not_an_adjustment",
]

ADJUSTMENT_TYPE_LABELS = {
    "non_recurring_legal_settlement": "Non-Recurring Legal Settlement",
    "owner_compensation_normalization": "Owner Compensation Normalization",
    "related_party_transaction": "Related-Party Transaction (Non-Market)",
    "revenue_cutoff_out_of_period": "Revenue Cutoff / Out-of-Period",
    "capitalized_cost_misclassification": "Capitalized Cost Misclassification",
    "covid_era_grant": "COVID-Era Grant Income",
    "fx_gain_loss": "FX Gain / Loss",
    "insurance_proceeds": "Insurance Proceeds",
    "asset_disposal_gain_loss": "Gain / Loss on Asset Disposal",
    "restructuring_one_time": "One-Time Restructuring Cost",
    "discretionary_owner_expense": "Discretionary Owner Expense",
    "other_addback": "Other Add-Back",
    "not_an_adjustment": "Not an Adjustment (Reviewed)",
}


def init_fdd_tables():
    with db_conn() as conn:
        conn.executescript("""
            CREATE TABLE IF NOT EXISTS fdd_ledger_uploads (
                id                  INTEGER PRIMARY KEY AUTOINCREMENT,
                deal_id             INTEGER NOT NULL REFERENCES deals(id) ON DELETE CASCADE,
                filename            TEXT,
                row_count           INTEGER,
                column_mapping_json TEXT,
                parse_status        TEXT DEFAULT 'pending',
                error_message       TEXT,
                uploaded_at         TEXT DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS fdd_accounts (
                id                     INTEGER PRIMARY KEY AUTOINCREMENT,
                deal_id                INTEGER NOT NULL REFERENCES deals(id) ON DELETE CASCADE,
                account_name           TEXT NOT NULL,
                account_type           TEXT,
                classification_source  TEXT,
                UNIQUE(deal_id, account_name)
            );

            CREATE TABLE IF NOT EXISTS fdd_transactions (
                id             INTEGER PRIMARY KEY AUTOINCREMENT,
                deal_id        INTEGER NOT NULL REFERENCES deals(id) ON DELETE CASCADE,
                upload_id      INTEGER REFERENCES fdd_ledger_uploads(id),
                txn_date       TEXT,
                account_name   TEXT,
                account_type   TEXT,
                description    TEXT,
                amount         REAL,
                customer       TEXT,
                anomaly_score  REAL,
                is_anomaly     BOOLEAN DEFAULT 0,
                keyword_hit    TEXT
            );
            CREATE INDEX IF NOT EXISTS idx_fdd_txn_deal ON fdd_transactions(deal_id);
            CREATE INDEX IF NOT EXISTS idx_fdd_txn_anomaly ON fdd_transactions(deal_id, is_anomaly);

            CREATE TABLE IF NOT EXISTS fdd_adjustments (
                id               INTEGER PRIMARY KEY AUTOINCREMENT,
                deal_id          INTEGER NOT NULL REFERENCES deals(id) ON DELETE CASCADE,
                transaction_id   INTEGER REFERENCES fdd_transactions(id),
                tier             TEXT NOT NULL DEFAULT 'diligence',  -- management | diligence
                source           TEXT NOT NULL DEFAULT 'ai',         -- ai | manual
                adjustment_type  TEXT NOT NULL,
                label            TEXT NOT NULL,
                impact_amount    REAL NOT NULL,                       -- signed: + increases EBITDA
                confidence       REAL,
                rationale        TEXT,
                included         BOOLEAN NOT NULL DEFAULT 1,
                created_at       TEXT DEFAULT CURRENT_TIMESTAMP
            );
            CREATE INDEX IF NOT EXISTS idx_fdd_adj_deal ON fdd_adjustments(deal_id);

            CREATE TABLE IF NOT EXISTS fdd_ebitda_summary (
                id                          INTEGER PRIMARY KEY AUTOINCREMENT,
                deal_id                     INTEGER NOT NULL UNIQUE REFERENCES deals(id) ON DELETE CASCADE,
                revenue_total               REAL,
                reported_ebitda             REAL,
                reported_ebitda_source      TEXT,   -- 'user_supplied' | 'gl_derived'
                management_adjusted_ebitda  REAL,
                normalized_ebitda           REAL,
                hhi                         REAL,
                computed_at                 TEXT DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS fdd_customer_concentration (
                id            INTEGER PRIMARY KEY AUTOINCREMENT,
                deal_id       INTEGER NOT NULL REFERENCES deals(id) ON DELETE CASCADE,
                customer      TEXT,
                revenue       REAL,
                pct_of_total  REAL,
                rank          INTEGER
            );

            CREATE TABLE IF NOT EXISTS fdd_revenue_bridge (
                id        INTEGER PRIMARY KEY AUTOINCREMENT,
                deal_id   INTEGER NOT NULL REFERENCES deals(id) ON DELETE CASCADE,
                customer  TEXT,
                category  TEXT,   -- new | growth | contraction | churned
                amount    REAL,
                rank      INTEGER
            );

            CREATE TABLE IF NOT EXISTS fdd_cohort_retention (
                id             INTEGER PRIMARY KEY AUTOINCREMENT,
                deal_id        INTEGER NOT NULL REFERENCES deals(id) ON DELETE CASCADE,
                cohort_period  TEXT,
                period_offset  INTEGER,
                revenue_amount REAL,
                retention_pct  REAL
            );

            CREATE TABLE IF NOT EXISTS fdd_price_volume (
                id             INTEGER PRIMARY KEY AUTOINCREMENT,
                deal_id        INTEGER NOT NULL REFERENCES deals(id) ON DELETE CASCADE,
                period         TEXT,
                price_effect   REAL,
                volume_effect  REAL,
                total_growth   REAL
            );
        """)
        columns = [r["name"] for r in conn.execute("PRAGMA table_info(fdd_adjustments)")]
        if "account_name" not in columns:
            conn.execute("ALTER TABLE fdd_adjustments ADD COLUMN account_name TEXT")


# ── LEDGER UPLOADS ────────────────────────────────────────────────

def save_ledger_upload(deal_id, filename, row_count, column_mapping):
    with db_conn() as conn:
        cur = conn.execute(
            "INSERT INTO fdd_ledger_uploads (deal_id, filename, row_count, column_mapping_json, parse_status) "
            "VALUES (?,?,?,?, 'complete')",
            (deal_id, filename, row_count, json.dumps(column_mapping)),
        )
        upload_id = cur.lastrowid
    return upload_id


def get_latest_ledger_upload(deal_id):
    with db_conn() as conn:
        row = conn.execute(
            "SELECT * FROM fdd_ledger_uploads WHERE deal_id=? ORDER BY uploaded_at DESC LIMIT 1",
            (deal_id,),
        ).fetchone()
    if not row:
        return None
    result = dict(row)
    result["column_mapping"] = json.loads(result["column_mapping_json"] or "{}")
    return result


# ── RUN RESET ─────────────────────────────────────────────────────

def clear_ai_run_data(deal_id):
    """Clear derived data from a prior pipeline run, preserving user-entered
    management adjustments (source='manual') since those aren't re-derivable."""
    with db_conn() as conn:
        conn.execute("DELETE FROM fdd_adjustments WHERE deal_id=? AND source IN ('ai','rule')", (deal_id,))
        conn.execute("UPDATE fdd_adjustments SET transaction_id=NULL WHERE deal_id=?", (deal_id,))
        conn.execute("DELETE FROM fdd_transactions WHERE deal_id=?", (deal_id,))
        conn.execute("DELETE FROM fdd_accounts WHERE deal_id=?", (deal_id,))
        conn.execute("DELETE FROM fdd_customer_concentration WHERE deal_id=?", (deal_id,))
        conn.execute("DELETE FROM fdd_revenue_bridge WHERE deal_id=?", (deal_id,))
        conn.execute("DELETE FROM fdd_cohort_retention WHERE deal_id=?", (deal_id,))
        conn.execute("DELETE FROM fdd_price_volume WHERE deal_id=?", (deal_id,))
        conn.execute("DELETE FROM fdd_ebitda_summary WHERE deal_id=?", (deal_id,))


# ── ACCOUNTS ──────────────────────────────────────────────────────

def save_accounts(deal_id, accounts):
    """accounts: list of dicts {account_name, account_type, classification_source}"""
    with db_conn() as conn:
        conn.executemany(
            "INSERT INTO fdd_accounts (deal_id, account_name, account_type, classification_source) "
            "VALUES (?,?,?,?) ON CONFLICT(deal_id, account_name) DO UPDATE SET "
            "account_type=excluded.account_type, classification_source=excluded.classification_source",
            [(deal_id, a["account_name"], a["account_type"], a["classification_source"]) for a in accounts],
        )


def get_accounts(deal_id):
    with db_conn() as conn:
        rows = conn.execute("SELECT * FROM fdd_accounts WHERE deal_id=?", (deal_id,)).fetchall()
    return [dict(r) for r in rows]


def update_account_type(deal_id, account_name, account_type):
    with db_conn() as conn:
        conn.execute(
            "UPDATE fdd_accounts SET account_type=?, classification_source='manual' "
            "WHERE deal_id=? AND account_name=?",
            (account_type, deal_id, account_name),
        )


# ── TRANSACTIONS ──────────────────────────────────────────────────

def save_transactions(deal_id, upload_id, df):
    """Bulk insert transactions from a parsed+classified DataFrame.

    Builds rows with plain Python types explicitly — pandas/numpy scalars
    (numpy.int64, numpy.float64) silently break SQLite's FOREIGN KEY check
    even though the printed value looks correct, so deal_id/upload_id in
    particular must be cast to plain int before binding."""
    deal_id = int(deal_id)
    upload_id = int(upload_id)
    rows = [
        (
            deal_id, upload_id,
            row.txn_date.isoformat() if hasattr(row.txn_date, "isoformat") else str(row.txn_date),
            str(row.account_name), str(row.account_type), str(row.description),
            float(row.amount),
            None if row.customer is None or (isinstance(row.customer, float) and row.customer != row.customer) else str(row.customer),
        )
        for row in df.itertuples(index=False)
    ]
    with db_conn() as conn:
        conn.executemany(
            "INSERT INTO fdd_transactions "
            "(deal_id, upload_id, txn_date, account_name, account_type, description, amount, customer) "
            "VALUES (?,?,?,?,?,?,?,?)",
            rows,
        )


def update_transaction_scores(rows):
    """rows: list of (anomaly_score, is_anomaly, keyword_hit, transaction_id)"""
    with db_conn() as conn:
        conn.executemany(
            "UPDATE fdd_transactions SET anomaly_score=?, is_anomaly=?, keyword_hit=? WHERE id=?",
            rows,
        )


def get_transactions(deal_id, only_anomalies=False):
    q = "SELECT * FROM fdd_transactions WHERE deal_id=?"
    if only_anomalies:
        q += " AND is_anomaly=1"
    with db_conn() as conn:
        rows = conn.execute(q, (deal_id,)).fetchall()
    return [dict(r) for r in rows]


# ── ADJUSTMENTS ───────────────────────────────────────────────────

def save_adjustments(deal_id, adjustments):
    """adjustments: list of dicts with transaction_id, tier, source, adjustment_type,
    label, impact_amount, confidence, rationale, included"""
    with db_conn() as conn:
        conn.executemany(
            "INSERT INTO fdd_adjustments "
            "(deal_id, transaction_id, tier, source, adjustment_type, label, impact_amount, "
            " confidence, rationale, included, account_name) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
            [(deal_id, a.get("transaction_id"), a.get("tier", "diligence"), a.get("source", "ai"),
              a["adjustment_type"], a["label"], a["impact_amount"], a.get("confidence"),
              a.get("rationale"), int(a.get("included", True)), a.get("account_name")) for a in adjustments],
        )


def add_manual_adjustment(deal_id, label, impact_amount, adjustment_type="other_addback", rationale=None,
                          account_name=None):
    with db_conn() as conn:
        cur = conn.execute(
            "INSERT INTO fdd_adjustments "
            "(deal_id, tier, source, adjustment_type, label, impact_amount, rationale, included, account_name) "
            "VALUES (?, 'management', 'manual', ?, ?, ?, ?, 1, ?)",
            (deal_id, adjustment_type, label, impact_amount, rationale, account_name),
        )
        adj_id = cur.lastrowid
    return adj_id


def get_adjustments(deal_id):
    with db_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM fdd_adjustments WHERE deal_id=? ORDER BY tier, ABS(impact_amount) DESC",
            (deal_id,),
        ).fetchall()
    return [dict(r) for r in rows]


def update_adjustment(adjustment_id, deal_id, **fields):
    allowed = {"included", "impact_amount", "adjustment_type", "rationale"}
    fields = {k: v for k, v in fields.items() if k in allowed}
    if not fields:
        return
    assignments = ", ".join(f"{k}=?" for k in fields)
    with db_conn() as conn:
        conn.execute(
            f"UPDATE fdd_adjustments SET {assignments} WHERE id=? AND deal_id=?",
            (*fields.values(), adjustment_id, deal_id),
        )


def delete_adjustment(adjustment_id, deal_id):
    with db_conn() as conn:
        conn.execute(
            "DELETE FROM fdd_adjustments WHERE id=? AND deal_id=? AND source='manual'",
            (adjustment_id, deal_id),
        )


# ── EBITDA SUMMARY ────────────────────────────────────────────────

def save_ebitda_summary(deal_id, revenue_total, reported_ebitda, reported_source,
                         management_adjusted_ebitda, normalized_ebitda, hhi=None):
    with db_conn() as conn:
        if hhi is None:
            existing = conn.execute(
                "SELECT hhi FROM fdd_ebitda_summary WHERE deal_id=?", (deal_id,)
            ).fetchone()
            if existing:
                hhi = existing["hhi"]
        conn.execute("""
            INSERT INTO fdd_ebitda_summary
                (deal_id, revenue_total, reported_ebitda, reported_ebitda_source,
                 management_adjusted_ebitda, normalized_ebitda, hhi, computed_at)
            VALUES (?,?,?,?,?,?,?, CURRENT_TIMESTAMP)
            ON CONFLICT(deal_id) DO UPDATE SET
                revenue_total=excluded.revenue_total,
                reported_ebitda=excluded.reported_ebitda,
                reported_ebitda_source=excluded.reported_ebitda_source,
                management_adjusted_ebitda=excluded.management_adjusted_ebitda,
                normalized_ebitda=excluded.normalized_ebitda,
                hhi=excluded.hhi,
                computed_at=CURRENT_TIMESTAMP
        """, (deal_id, revenue_total, reported_ebitda, reported_source,
              management_adjusted_ebitda, normalized_ebitda, hhi))


def get_ebitda_summary(deal_id):
    with db_conn() as conn:
        row = conn.execute("SELECT * FROM fdd_ebitda_summary WHERE deal_id=?", (deal_id,)).fetchone()
    return dict(row) if row else None


# ── REVENUE QUALITY ───────────────────────────────────────────────

def save_customer_concentration(deal_id, rows):
    with db_conn() as conn:
        conn.executemany(
            "INSERT INTO fdd_customer_concentration (deal_id, customer, revenue, pct_of_total, rank) "
            "VALUES (?,?,?,?,?)",
            [(deal_id, r["customer"], r["revenue"], r["pct_of_total"], r["rank"]) for r in rows],
        )


def get_customer_concentration(deal_id):
    with db_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM fdd_customer_concentration WHERE deal_id=? ORDER BY rank", (deal_id,)
        ).fetchall()
    return [dict(r) for r in rows]


def save_revenue_bridge(deal_id, rows):
    with db_conn() as conn:
        conn.executemany(
            "INSERT INTO fdd_revenue_bridge (deal_id, customer, category, amount, rank) VALUES (?,?,?,?,?)",
            [(deal_id, r["customer"], r["category"], r["amount"], r.get("rank")) for r in rows],
        )


def get_revenue_bridge(deal_id):
    with db_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM fdd_revenue_bridge WHERE deal_id=? ORDER BY rank", (deal_id,)
        ).fetchall()
    return [dict(r) for r in rows]


def save_cohort_retention(deal_id, rows):
    with db_conn() as conn:
        conn.executemany(
            "INSERT INTO fdd_cohort_retention (deal_id, cohort_period, period_offset, revenue_amount, retention_pct) "
            "VALUES (?,?,?,?,?)",
            [(deal_id, r["cohort_period"], r["period_offset"], r["revenue_amount"], r["retention_pct"]) for r in rows],
        )


def get_cohort_retention(deal_id):
    with db_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM fdd_cohort_retention WHERE deal_id=? ORDER BY cohort_period, period_offset",
            (deal_id,),
        ).fetchall()
    return [dict(r) for r in rows]


def save_price_volume(deal_id, rows):
    with db_conn() as conn:
        conn.executemany(
            "INSERT INTO fdd_price_volume (deal_id, period, price_effect, volume_effect, total_growth) "
            "VALUES (?,?,?,?,?)",
            [(deal_id, r["period"], r["price_effect"], r["volume_effect"], r["total_growth"]) for r in rows],
        )


def get_price_volume(deal_id):
    with db_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM fdd_price_volume WHERE deal_id=? ORDER BY period", (deal_id,)
        ).fetchall()
    return [dict(r) for r in rows]
