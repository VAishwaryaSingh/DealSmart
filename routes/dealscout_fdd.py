import math
from urllib.parse import urlsplit

import pandas as pd
from flask import Blueprint, current_app, render_template, request, jsonify, abort, redirect, url_for

from services.database import get_deal, get_module_status, get_module_statuses
from services.module_registry import MODULE_REGISTRY
from services.dealscout_fdd import db as fdd_db
from services.dealscout_fdd import statement as stmt
from services.dealscout_fdd import analytics
from services.dealscout_fdd import benchmarks
from services.dealscout_fdd import uk_balance_sheet
from services.dealscout_fdd import us_ratios
from services.dealscout_fdd import tieout
from services.net_debt.schedule import number
from services.dealscout_fdd import revenue_quality as revenue
from services.dealscout_fdd.pipeline import start_fdd_pipeline
from services.dealscout_fdd.ebitda_bridge import compute_bridge
from services.dealscout_fdd.claude_classifier import generate_concentration_narrative
from services.dealscout_fdd.excel_exporter import export_fdd_report

dealscout_fdd_bp = Blueprint("dealscout_fdd", __name__, url_prefix="/deals/<int:deal_id>/fdd")

MODULE_KEY = "dealscout_fdd"
ALLOWED_EXT = {"csv", "xlsx", "xls"}


def _require_deal(deal_id):
    deal = get_deal(deal_id)
    if not deal:
        abort(404)
    return deal


def _recompute_and_save_bridge(deal_id):
    summary = fdd_db.get_ebitda_summary(deal_id)
    if not summary:
        return None
    adjustments = fdd_db.get_adjustments(deal_id)
    bridge = compute_bridge(summary["reported_ebitda"], adjustments)
    fdd_db.save_ebitda_summary(
        deal_id, summary["revenue_total"], summary["reported_ebitda"], summary["reported_ebitda_source"],
        bridge["management_adjusted_ebitda"], bridge["normalized_ebitda"],
    )
    return bridge


@dealscout_fdd_bp.route("")
def upload_page(deal_id):
    deal = _require_deal(deal_id)
    status = get_module_status(deal_id, MODULE_KEY)
    module_statuses = get_module_statuses(deal_id)

    if status and status["status"] == "processing":
        return render_template(
            "dealscout_fdd/processing.html", deal=deal, modules=MODULE_REGISTRY,
            module_statuses=module_statuses, active_module=MODULE_KEY, status=status,
        )

    if status and status["status"] == "complete" and (current_app.config["DEMO"] or not request.args.get("reupload")):
        return _render_statement(deal, module_statuses, status)

    return render_template(
        "dealscout_fdd/upload.html", deal=deal, modules=MODULE_REGISTRY,
        module_statuses=module_statuses, active_module=MODULE_KEY, status=status,
    )


def _statement_data(deal_id, period_key=None):
    """Ledger, adjustments and statement for one period (default: latest 12 months).
    `full` holds the unfiltered data for cross-period measures."""
    stmt.ensure_rule_adjustments(deal_id)
    _recompute_and_save_bridge(deal_id)
    full = stmt.load(deal_id)
    all_periods = analytics.periods(full[0])
    period = next((p for p in all_periods if p["key"] == period_key), all_periods[0])
    transactions, adjustments, risks = analytics.in_period(period, *full)
    return dict(
        full=full, periods=all_periods, period=period,
        previous=analytics.previous_period(all_periods, period),
        transactions=transactions, adjustments=adjustments, risks=risks,
        rows=stmt.build_statement(transactions, adjustments, risks),
    )


def _analysis_page(deal_id):
    """Shared setup for the trends, flags and industry tabs."""
    deal = _require_deal(deal_id)
    status = get_module_status(deal_id, MODULE_KEY)
    if not status or status["status"] != "complete":
        abort(404)
    data = _statement_data(deal_id, request.args.get("period"))
    transactions, adjustments, _ = data["full"]
    quality = analytics.revenue_quality(data["period"], data["previous"], transactions, adjustments)
    context = dict(periods=data["periods"], period=data["period"], industry=None, **_context(deal))
    return deal, data, quality, context


@dealscout_fdd_bp.route("/trends")
def trends_page(deal_id):
    _, data, _, context = _analysis_page(deal_id)
    transactions, adjustments, _ = data["full"]
    return render_template(
        "dealscout_fdd/trends.html", tab="trends_page",
        bridge=analytics.bridge_steps(data["transactions"], data["adjustments"]),
        monthly=analytics.monthly_series(transactions, adjustments), **context,
    )


@dealscout_fdd_bp.route("/flags")
def flags_page(deal_id):
    _, data, quality, context = _analysis_page(deal_id)
    transactions, adjustments, _ = data["full"]
    return render_template(
        "dealscout_fdd/flags.html", tab="flags_page",
        flags=analytics.red_flags(data["period"], data["periods"], transactions, adjustments, quality), **context,
    )


@dealscout_fdd_bp.route("/industry")
def industry_page(deal_id):
    deal, data, quality, context = _analysis_page(deal_id)
    transactions, adjustments, _ = data["full"]
    chosen = request.args.get("industry")
    chosen = chosen if chosen in analytics.INDUSTRIES else analytics.guess_industry(deal["industry"])
    industry = chosen or "services"
    context["industry"] = industry
    # the company's size comes from its latest 12 months, whichever period is shown
    latest = analytics.in_period(data["periods"][0], transactions, adjustments, [])
    own_size = benchmarks.size_for(
        sum(t["amount"] for t in latest[0] if t["account_type"] == "revenue"))
    size = request.args.get("size")
    size = size if size in benchmarks.SIZE_BANDS else own_size
    context["size"] = size
    region = request.args.get("region")
    region = region if region in benchmarks.REGIONS else "europe"
    context["region"] = region
    return render_template(
        "dealscout_fdd/industry.html", tab="industry_page", assumed=chosen is None,
        industries=analytics.INDUSTRIES, size_bands=benchmarks.SIZE_BANDS, own_size=own_size,
        uk_sectors=uk_balance_sheet.BY_INDUSTRY[industry] if region in ("europe", "uk") else [], uk_figures=uk_balance_sheet.FIGURES,
        us_sector=us_ratios.BY_INDUSTRY[industry] if region == "us" else None,
        us_link_only=current_app.config["DEMO"] or not us_ratios.AVAILABLE,
        us_ratios=us_ratios.RATIOS, us_year=us_ratios.YEAR,
        public_url=benchmarks.DAMODARAN_URL, regions=benchmarks.REGIONS,
        reference=benchmarks.public_reference(industry, region),
        measures=benchmarks.compare(
            industry, size, region, data["period"], data["previous"], transactions, adjustments, quality),
        **context,
    )


def _context(deal, module_statuses=None):
    return dict(
        deal=deal, modules=MODULE_REGISTRY, active_module=MODULE_KEY,
        tb_only=(get_module_status(deal["id"], MODULE_KEY) or {}).get("step") == "tb_only",
        module_statuses=module_statuses or get_module_statuses(deal["id"]),
        groups=stmt.GROUPS, type_labels=fdd_db.ADJUSTMENT_TYPE_LABELS, type_group=stmt.TYPE_GROUP,
    )


def _render_statement(deal, module_statuses, status):
    data = _statement_data(deal["id"], request.args.get("period"))
    transactions, adjustments, _ = data["full"]
    rows = data["rows"]
    return render_template(
        "dealscout_fdd/statement.html", tab="upload_page", rows=rows, ebitda=rows[-1],
        periods=data["periods"], period=data["period"], industry=None,
        totals=stmt.group_totals(data["adjustments"], data["risks"]),
        adjustments=data["adjustments"], risks=data["risks"],
        summary_rows=analytics.period_summary(data["periods"], transactions, adjustments),
        quality=analytics.revenue_quality(data["period"], data["previous"], transactions, adjustments),
        summary=fdd_db.get_ebitda_summary(deal["id"]), **_context(deal, module_statuses),
    )


@dealscout_fdd_bp.route("/line")
def line_analysis(deal_id):
    deal = _require_deal(deal_id)
    data = _statement_data(deal_id, request.args.get("period"))
    transactions, rows = data["transactions"], data["rows"]
    key, kind = request.args.get("key"), request.args.get("kind")
    line = next((r for r in rows if r.get("key") == key and r["kind"] == kind), None)
    if not line:
        abort(404)

    if kind == "account":
        accounts = [key]
    else:
        sections = {"revenue": ["revenue"], "cogs": ["cogs"], "gross_profit": ["revenue", "cogs"],
                    "opex": ["opex"], "ebitda": list(stmt.OPERATING)}.get(key, [])
        accounts = [t["account_name"] for t in transactions if t["account_type"] in sections]
    entries = [t for t in transactions if t["account_name"] in set(accounts)]

    monthly = {}
    for t in entries:
        month = (t["txn_date"] or "")[:7]
        monthly[month] = monthly.get(month, 0) + stmt.contribution(t)
    peak = max((abs(v) for v in monthly.values()), default=0) or 1

    return render_template(
        "dealscout_fdd/analysis.html", line=line, item=None, period=data["period"],
        monthly=[(m, v, abs(v) / peak * 100) for m, v in sorted(monthly.items())],
        entries=sorted(entries, key=lambda t: -abs(t["amount"] or 0))[:25], entry_count=len(entries),
        breakdown=[r for r in rows if r["kind"] == "account" and r["key"] in set(accounts)] if kind == "total" else [],
        **_context(deal),
    )


@dealscout_fdd_bp.route("/item/<int:adjustment_id>")
def item_analysis(deal_id, adjustment_id):
    deal = _require_deal(deal_id)
    data = _statement_data(deal_id)
    transactions, adjustments, _ = data["full"]
    item = next((a for a in adjustments if a["id"] == adjustment_id), None)
    if not item:
        abort(404)
    txn = next((t for t in transactions if t["id"] == item["transaction_id"]), None)
    # show the line in the period this entry belongs to
    key = next((p["key"] for p in data["periods"] if txn and (txn["txn_date"] or "")[:7] in p["months"]), "p0")
    data = _statement_data(deal_id, key)
    line = next((r for r in data["rows"] if r["kind"] == "account" and r["key"] == item["account_name"]), None)
    match = stmt.rule_for(txn["description"]) if txn else None
    return render_template(
        "dealscout_fdd/analysis.html", item=item, line=line, txn=txn, period=data["period"],
        effect=stmt.contribution(txn) if txn else None,
        question=match[2] if match else None, monthly=[], entries=[], breakdown=[], **_context(deal),
    )


@dealscout_fdd_bp.route("/charts")
def charts_page(deal_id):
    deal, data, _, context = _analysis_page(deal_id)
    period, previous = data["period"], data["previous"]
    transactions = data["full"][0]
    stored = fdd_db.get_ebitda_summary(deal_id)

    reported, source = data["rows"][-1]["reported"], "gl_derived"
    if period["key"] == "all" and stored and stored["reported_ebitda_source"] == "user_supplied":
        reported, source = stored["reported_ebitda"], "user_supplied"

    ledger = pd.DataFrame(transactions)
    ledger["txn_date"] = pd.to_datetime(ledger["txn_date"], errors="coerce")
    month = ledger["txn_date"].dt.strftime("%Y-%m")
    current = ledger[month.isin(period["months"])]
    concentration, hhi = revenue.compute_concentration(current)

    bridge_rows, compared = [], None
    if period["key"] == "all":
        bridge_rows = revenue.compute_customer_bridge(ledger)
        compared = "second half of the ledger v first half"
    elif previous:
        both = ledger[month.isin(previous["months"] + period["months"])]
        bridge_rows = revenue.compute_customer_bridge(both, split=period["months"][0] + "-01")
        compared = f"{period['label']} v {previous['label']}"

    # month-on-month and cohort figures need the history before the period
    price_volume = [r for r in revenue.compute_price_volume(ledger) if r["period"] in period["months"]]
    history = ledger[month <= max(period["months"], default="")]

    narrative = generate_concentration_narrative(concentration, hhi) if concentration else None
    return render_template(
        "dealscout_fdd/dashboard.html", tab="charts_page",
        summary={"reported_ebitda": reported, "reported_ebitda_source": source, "hhi": hhi},
        adjustments=data["adjustments"], concentration=concentration, revenue_bridge=bridge_rows,
        compared=compared, cohort_retention=revenue.compute_cohort_retention(history),
        price_volume=price_volume, upload=fdd_db.get_latest_ledger_upload(deal_id),
        concentration_narrative=narrative, adjustment_type_labels=fdd_db.ADJUSTMENT_TYPE_LABELS,
        can_add=period["key"] in ("p0", "all"), **context,
    )


@dealscout_fdd_bp.route("/run", methods=["POST"])
def run_pipeline(deal_id):
    _require_deal(deal_id)
    if "file" not in request.files:
        return jsonify({"error": "No file provided"}), 400
    file = request.files["file"]
    filename = file.filename or ""
    ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    if ext not in ALLOWED_EXT:
        return jsonify({"error": f"Unsupported file type: .{ext}"}), 400

    file_bytes = file.read()
    reported_ebitda = request.form.get("reported_ebitda", "").strip()
    override = None
    if reported_ebitda:
        try:
            override = float(reported_ebitda.replace(",", "").replace("$", "").replace("£", ""))
        except ValueError:
            return jsonify({"error": "Reported EBITDA must be a number"}), 400

    start_fdd_pipeline(deal_id, file_bytes, filename, ext, reported_ebitda_override=override)
    return jsonify({"ok": True})


@dealscout_fdd_bp.route("/status")
def status(deal_id):
    _require_deal(deal_id)
    s = get_module_status(deal_id, MODULE_KEY)
    if not s:
        return jsonify({"status": "not_started"})
    return jsonify(s)


@dealscout_fdd_bp.route("/adjustments/<int:adjustment_id>", methods=["PATCH"])
def update_adjustment(deal_id, adjustment_id):
    _require_deal(deal_id)
    data = request.get_json(force=True, silent=True)
    if not isinstance(data, dict):
        return jsonify({"error": "Send a JSON object"}), 400
    fields = {}
    if "included" in data:
        fields["included"] = int(bool(data["included"]))
    if "impact_amount" in data:
        try:
            fields["impact_amount"] = float(data["impact_amount"])
        except (TypeError, ValueError):
            return jsonify({"error": "impact_amount must be a number"}), 400
        if not math.isfinite(fields["impact_amount"]):
            return jsonify({"error": "impact_amount must be a number"}), 400
    if data.get("adjustment_type") in fdd_db.ADJUSTMENT_TYPES:
        fields["adjustment_type"] = data["adjustment_type"]
    if "rationale" in data:
        fields["rationale"] = str(data["rationale"] or "")
    fdd_db.update_adjustment(adjustment_id, deal_id, **fields)
    bridge = _recompute_and_save_bridge(deal_id)
    return jsonify({"ok": True, "bridge": bridge})


@dealscout_fdd_bp.route("/adjustments", methods=["POST"])
def add_manual_adjustment(deal_id):
    _require_deal(deal_id)
    data = request.get_json(force=True, silent=True)
    if not isinstance(data, dict):
        return jsonify({"error": "Send a JSON object"}), 400
    label = (data.get("label") or "").strip()
    try:
        impact_amount = float(data.get("impact_amount"))
    except (TypeError, ValueError):
        return jsonify({"error": "impact_amount must be a number"}), 400
    if not label:
        return jsonify({"error": "label is required"}), 400

    adj_id = fdd_db.add_manual_adjustment(
        deal_id, label, impact_amount,
        adjustment_type=data.get("adjustment_type", "other_addback"),
        rationale=data.get("rationale"),
        account_name=data.get("account_name"),
    )
    bridge = _recompute_and_save_bridge(deal_id)
    return jsonify({"ok": True, "id": adj_id, "bridge": bridge})


@dealscout_fdd_bp.route("/adjustments/<int:adjustment_id>", methods=["DELETE"])
def remove_manual_adjustment(deal_id, adjustment_id):
    _require_deal(deal_id)
    fdd_db.delete_adjustment(adjustment_id, deal_id)
    bridge = _recompute_and_save_bridge(deal_id)
    return jsonify({"ok": True, "bridge": bridge})


@dealscout_fdd_bp.route("/export")
def export(deal_id):
    deal = _require_deal(deal_id)
    status = get_module_status(deal_id, MODULE_KEY)
    if not status or status["status"] != "complete":
        abort(404)
    data = _statement_data(deal_id)
    transactions, adjustments, risks = data["full"]
    views = []
    for period in data["periods"]:
        txns, adj, flagged = analytics.in_period(period, transactions, adjustments, risks)
        views.append((period, stmt.build_statement(txns, adj, flagged)))
    latest = set(data["periods"][0]["months"])
    ledger = pd.DataFrame([t for t in transactions if (t["txn_date"] or "")[:7] in latest])
    concentration = revenue.compute_concentration(ledger, top_n=1000)[0] if not ledger.empty else []
    dates = {t["id"]: (t["txn_date"] or "")[:10] for t in transactions}
    return export_fdd_report(deal, views, adjustments, dates, concentration, tieout.load(deal_id))


@dealscout_fdd_bp.route("/reconciliation", methods=["GET", "POST"])
def tieout_page(deal_id):
    deal = _require_deal(deal_id)
    status = get_module_status(deal_id, MODULE_KEY)
    if not status or status["status"] != "complete":
        abort(404)
    if request.method == "POST":
        origin = request.headers.get("Origin")
        if origin and urlsplit(origin).netloc != request.host:
            abort(403)
        try:
            figures = [number(request.form.get(key), default=None) for key, _ in tieout.LINES]
        except ValueError:
            figures = [None]
        label = request.form.get("period_label", "")
        valid = {p["label"] for p in _statement_data(deal_id)["periods"] if p["key"] != "all"}
        if label not in valid or None in figures:
            return redirect(url_for("dealscout_fdd.tieout_page", deal_id=deal_id,
                                    error="Enter a number for all three lines."))
        tieout.save(deal_id, label, *figures, request.form.get("source", "").strip()[:200])
        return redirect(url_for("dealscout_fdd.tieout_page", deal_id=deal_id))

    data = _statement_data(deal_id)
    transactions, adjustments, risks = data["full"]
    saved, views = tieout.load(deal_id), []
    for period in (p for p in data["periods"] if p["key"] != "all"):
        rows = stmt.build_statement(*analytics.in_period(period, transactions, adjustments, risks))
        figures = saved.get(period["label"])
        views.append(dict(period=period, figures=figures, lines=tieout.compare(rows, figures),
                          status=tieout.status(rows, figures)))
    context = _context(deal)
    return render_template(
        "dealscout_fdd/tieout.html", tab="tieout_page", period=None, industry=None, views=views,
        lines=tieout.LINES, tolerance=tieout.TOLERANCE, error=request.args.get("error"), **context)
