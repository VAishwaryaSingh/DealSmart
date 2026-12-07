import contextvars
import os
import threading
import pandas as pd

from services.database import set_module_status
from services.dealscout_fdd import db as fdd_db
from services.dealscout_fdd.statement import ensure_rule_adjustments
from services.dealscout_fdd.gl_parser import parse_ledger
from services.dealscout_fdd.account_classifier import classify_accounts
from services.dealscout_fdd.feature_engineering import build_features
from services.dealscout_fdd.anomaly_detector import score_transactions
from services.dealscout_fdd.claude_classifier import (
    select_candidates, classify_candidates, generate_concentration_narrative,
)
from services.dealscout_fdd.revenue_quality import analyze_revenue_quality
from services.dealscout_fdd.ebitda_bridge import compute_reported_ebitda, compute_bridge

MODULE_KEY = "dealscout_fdd"


def run_fdd_pipeline(deal_id, file_bytes, filename, ext, reported_ebitda_override=None):
    try:
        set_module_status(deal_id, MODULE_KEY, "processing", step="parsing")
        fdd_db.clear_ai_run_data(deal_id)

        df, column_mapping, sign_convention = parse_ledger(file_bytes, ext)
        if os.environ.get("TRY_MODE") == "1" and len(df) > 30000:
            raise ValueError("The test site accepts ledgers of up to 30,000 rows.")
        upload_id = fdd_db.save_ledger_upload(deal_id, filename, len(df), column_mapping)

        set_module_status(deal_id, MODULE_KEY, "processing", step="classifying_accounts")
        distinct_accounts = df["account_name"].dropna().unique().tolist()
        account_results = classify_accounts(distinct_accounts)
        fdd_db.save_accounts(deal_id, account_results)
        account_type_by_name = {a["account_name"]: a["account_type"] for a in account_results}
        df["account_type"] = df["account_name"].map(account_type_by_name).fillna("other")

        if sign_convention == "debit_credit":
            df.loc[df["account_type"] == "revenue", "amount"] *= -1

        fdd_db.save_transactions(deal_id, upload_id, df)

        stored = fdd_db.get_transactions(deal_id)
        stored_df = pd.DataFrame(stored)
        stored_df["txn_date"] = pd.to_datetime(stored_df["txn_date"], errors="coerce")

        set_module_status(deal_id, MODULE_KEY, "processing", step="detecting_anomalies")
        features = build_features(stored_df)
        scored = score_transactions(stored_df, features)
        update_rows = [
            (
                float(r.anomaly_score),
                bool(r.is_anomaly),
                None if pd.isna(r.keyword_hit) else r.keyword_hit,
                int(r.id),
            )
            for r in scored.itertuples()
        ]
        fdd_db.update_transaction_scores(update_rows)

        set_module_status(deal_id, MODULE_KEY, "processing", step="explaining")
        anomalies = fdd_db.get_transactions(deal_id, only_anomalies=True)
        candidates = select_candidates(anomalies)

        def persist_batch(batch_results):
            fdd_db.save_adjustments(deal_id, batch_results)

        classify_candidates(candidates, on_batch_done=persist_batch)
        ensure_rule_adjustments(deal_id)

        set_module_status(deal_id, MODULE_KEY, "processing", step="concentration")
        rq = analyze_revenue_quality(scored)
        if rq["concentration"]:
            fdd_db.save_customer_concentration(deal_id, rq["concentration"])
        if rq["bridge"]:
            fdd_db.save_revenue_bridge(deal_id, rq["bridge"])
        if rq["cohort_retention"]:
            fdd_db.save_cohort_retention(deal_id, rq["cohort_retention"])
        if rq["price_volume"]:
            fdd_db.save_price_volume(deal_id, rq["price_volume"])

        set_module_status(deal_id, MODULE_KEY, "processing", step="bridging")
        transactions_for_ebitda = fdd_db.get_transactions(deal_id)
        accounts = fdd_db.get_accounts(deal_id)
        reported, reported_source, revenue_total = compute_reported_ebitda(
            accounts, transactions_for_ebitda, reported_ebitda_override
        )
        all_adjustments = fdd_db.get_adjustments(deal_id)
        bridge = compute_bridge(reported, all_adjustments)
        fdd_db.save_ebitda_summary(
            deal_id, revenue_total, reported, reported_source,
            bridge["management_adjusted_ebitda"], bridge["normalized_ebitda"],
            hhi=rq["hhi"],
        )

        set_module_status(deal_id, MODULE_KEY, "complete", step="complete")
    except Exception as e:
        set_module_status(deal_id, MODULE_KEY, "error", error_message=str(e)[:800])


def start_fdd_pipeline(deal_id, file_bytes, filename, ext, reported_ebitda_override=None):
    # the copied context carries the visitor's database and API key into the thread
    t = threading.Thread(
        target=contextvars.copy_context().run,
        args=(run_fdd_pipeline, deal_id, file_bytes, filename, ext, reported_ebitda_override),
        daemon=True,
    )
    t.start()
