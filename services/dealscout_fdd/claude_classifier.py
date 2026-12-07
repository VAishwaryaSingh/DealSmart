import json

from services.dealscout_fdd.claude_utils import has_api_key, get_client, extract_json_from_response, CLAUDE_MODEL
from services.dealscout_fdd.db import ADJUSTMENT_TYPES

MAX_CANDIDATES = 300
BATCH_SIZE = 50

SYSTEM_PROMPT = f"""You are a Quality of Earnings (QoE) analyst performing financial due diligence on a \
target company's General Ledger. For each flagged transaction, decide whether it represents a legitimate \
EBITDA normalization adjustment, and if so, classify it using the same taxonomy a QoE report uses.

Valid adjustment_type values: {", ".join(ADJUSTMENT_TYPES)}

Definitions:
- non_recurring_legal_settlement: one-off legal/litigation settlement costs or proceeds
- owner_compensation_normalization: owner/officer compensation above or below fair market rate
- related_party_transaction: transactions with related parties at non-market rates (e.g. rent to an owner-affiliated LLC)
- revenue_cutoff_out_of_period: revenue or expense recorded in the wrong period
- capitalized_cost_misclassification: costs that should have been capitalized but were expensed, or vice versa
- covid_era_grant: COVID-related government grants/relief (PPP, etc.)
- fx_gain_loss: foreign exchange gains/losses
- insurance_proceeds: insurance settlement/payout income
- asset_disposal_gain_loss: gain or loss on sale/disposal of an asset
- restructuring_one_time: one-time restructuring, severance, or relocation costs
- discretionary_owner_expense: personal/discretionary expenses run through the business
- other_addback: a legitimate one-time item that doesn't fit any category above
- not_an_adjustment: on review, this is normal recurring operating activity — do not adjust

For each transaction return an object with:
- transaction_id (integer, echoed back exactly as given)
- is_adjustment (boolean)
- adjustment_type (one of the values above)
- direction ("add_back" if excluding this item from earnings INCREASES normalized EBITDA — \
typically a non-recurring expense/cost; "deduct" if excluding it DECREASES normalized EBITDA — \
typically non-recurring/non-operating income)
- confidence ("high", "medium", or "low")
- rationale (1-2 plain-English sentences suitable as a workpaper footnote)

Respond with ONLY a JSON array of these objects, one per transaction given, no other text."""


def select_candidates(transactions):
    """transactions: list of dicts from fdd_transactions where is_anomaly=1.
    Ranks by materiality (amount magnitude weighted by anomaly strength) and caps the count
    sent to Claude, since cost/latency should scale with the flagged subset, not total rows."""
    candidates = list(transactions)
    for t in candidates:
        t["_impact"] = abs(t.get("amount") or 0) * (1 - (t.get("anomaly_score") or 0))
    candidates.sort(key=lambda t: t["_impact"], reverse=True)
    return candidates[:MAX_CANDIDATES]


def classify_candidates(candidates, on_batch_done=None):
    """Returns a list of adjustment dicts (tier='diligence', source='ai') for transactions
    Claude judged to be genuine adjustments. Persists incrementally: on_batch_done(batch_results)
    is called after each batch so a later failure doesn't discard earlier progress."""
    if not has_api_key() or not candidates:
        return []

    all_results = []
    for i in range(0, len(candidates), BATCH_SIZE):
        batch = candidates[i:i + BATCH_SIZE]
        payload = [
            {
                "transaction_id": t["id"],
                "date": str(t.get("txn_date")),
                "account": t.get("account_name"),
                "description": t.get("description"),
                "amount": t.get("amount"),
                "keyword_hit": t.get("keyword_hit"),
            }
            for t in batch
        ]
        batch_results = []
        try:
            response = get_client().messages.create(
                model=CLAUDE_MODEL,
                max_tokens=4000,
                system=SYSTEM_PROMPT,
                messages=[{"role": "user", "content": json.dumps(payload)}],
            )
            parsed = extract_json_from_response(response.content[0].text)
        except Exception:
            parsed = None

        if isinstance(parsed, list):
            by_id = {t["id"]: t for t in batch}
            for item in parsed:
                txn_id = item.get("transaction_id")
                txn = by_id.get(txn_id)
                if not txn or not item.get("is_adjustment"):
                    continue
                adjustment_type = item.get("adjustment_type")
                if adjustment_type not in ADJUSTMENT_TYPES or adjustment_type == "not_an_adjustment":
                    if adjustment_type != "not_an_adjustment":
                        adjustment_type = "other_addback"
                    else:
                        continue
                direction = item.get("direction", "add_back")
                magnitude = abs(txn.get("amount") or 0)
                impact = magnitude if direction == "add_back" else -magnitude
                confidence_label = item.get("confidence", "medium")
                confidence = {"high": 0.85, "medium": 0.6, "low": 0.35}.get(confidence_label, 0.5)
                desc = (txn.get("description") or "")[:60]
                batch_results.append({
                    "transaction_id": txn_id,
                    "tier": "diligence",
                    "source": "ai",
                    "adjustment_type": adjustment_type,
                    "label": f"{txn.get('account_name')}: {desc}",
                    "impact_amount": round(impact, 2),
                    "confidence": confidence,
                    "rationale": item.get("rationale", ""),
                    "included": confidence >= 0.5,
                })

        if batch_results and on_batch_done:
            on_batch_done(batch_results)
        all_results.extend(batch_results)

    return all_results


def generate_concentration_narrative(concentration_rows, hhi):
    """A single cheap Claude call turning the top-customer breakdown into a short
    plain-English risk narrative — math stays in pandas, Claude is used only for judgment."""
    if not has_api_key() or not concentration_rows:
        return None

    summary = ", ".join(f"{r['customer']} ({r['pct_of_total']}%)" for r in concentration_rows[:5])
    prompt = (
        "You are a due diligence analyst. In 2-3 concise sentences, flag the customer "
        f"concentration risk in this revenue breakdown: {summary}. HHI index: {hhi}. "
        "Mention the top customer's share explicitly and whether concentration risk is low, "
        "moderate, or high. Plain English, no preamble."
    )
    try:
        response = get_client().messages.create(
            model=CLAUDE_MODEL,
            max_tokens=200,
            messages=[{"role": "user", "content": prompt}],
        )
        return response.content[0].text.strip()
    except Exception:
        return None
