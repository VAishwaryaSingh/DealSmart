import calendar
import csv
import io
import os
from urllib.parse import urlsplit

from flask import Blueprint, Response, abort, redirect, render_template, request, send_file, url_for

from services.database import get_deal, get_module_statuses, set_module_status
from services.module_registry import MODULE_REGISTRY
from services.net_debt import db as nd_db
from services.nwc import db, engine, excel, narrative, parser

nwc_bp = Blueprint("nwc", __name__, url_prefix="/deals/<int:deal_id>/nwc")

MODULE_KEY = "nwc_analyzer"
SAMPLE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "mock_data", "sample_nwc_36m.csv")


@nwc_bp.before_request
def _same_origin_only():
    origin = request.headers.get("Origin")
    if request.method == "POST" and origin and urlsplit(origin).netloc != request.host:
        abort(403)


def _deal(deal_id):
    return get_deal(deal_id) or abort(404)


def _fail(deal_id, message):
    return redirect(url_for("nwc.dashboard", deal_id=deal_id, error=message))


def _store(deal_id, rows, notes, completion=None, illustrative=False):
    analysis = engine.run(rows, completion)
    data = dict(rows=rows, notes=notes, analysis=analysis, illustrative=illustrative,
                narrative=narrative.draft(analysis))
    db.save(deal_id, data)
    set_module_status(deal_id, MODULE_KEY, "complete")


@nwc_bp.route("")
def dashboard(deal_id):
    deal = _deal(deal_id)
    data = db.load(deal_id)
    context = dict(deal=deal, modules=MODULE_REGISTRY, module_statuses=get_module_statuses(deal_id),
                   active_module=MODULE_KEY, error=request.args.get("error"), data=data,
                   month_names=list(calendar.month_name)[1:], has_net_debt=bool(nd_db.load(deal_id)))
    if not data:
        return render_template("nwc/start.html", **context)
    a = data["analysis"]
    context.update(a=a, nar=data["narrative"], label=narrative.month_label,
                   peg_row=next(c for c in a["peg"]["candidates"] if c["key"] == a["peg"]["recommended"]),
                   chart=dict(series=a["series"], flags=a["flags"], peg=a["peg"], seasonality=a["seasonality"]))
    return render_template("nwc/dashboard.html", **context)


@nwc_bp.route("/start", methods=["POST"])
def start(deal_id):
    _deal(deal_id)
    if request.form.get("source") == "sample":
        rows, notes = parser.parse(open(SAMPLE, "rb").read(), "csv")
        _store(deal_id, rows, notes, illustrative=True)
        return redirect(url_for("nwc.dashboard", deal_id=deal_id))
    file = request.files.get("file")
    ext = file.filename.rsplit(".", 1)[-1].lower() if file and file.filename and "." in file.filename else ""
    if ext not in ("csv", "xlsx"):
        return _fail(deal_id, "Choose a .csv or .xlsx file.")
    try:
        rows, notes = parser.parse(file.read(), ext)
    except ValueError as exc:
        return _fail(deal_id, str(exc))
    _store(deal_id, rows, notes)
    return redirect(url_for("nwc.dashboard", deal_id=deal_id))


@nwc_bp.route("/settings", methods=["POST"])
def settings(deal_id):
    _deal(deal_id)
    data = db.load(deal_id) or abort(404)
    month = request.form.get("completion_month", type=int)
    if month not in range(1, 13):
        return _fail(deal_id, "Choose a completion month.")
    _store(deal_id, data["rows"], data["notes"], month, data.get("illustrative", False))
    return redirect(url_for("nwc.dashboard", deal_id=deal_id))


@nwc_bp.route("/narrative", methods=["POST"])
def redraft(deal_id):
    _deal(deal_id)
    data = db.load(deal_id) or abort(404)
    data["narrative"] = narrative.draft(data["analysis"])
    db.save(deal_id, data)
    return redirect(url_for("nwc.dashboard", deal_id=deal_id))


@nwc_bp.route("/use-in-net-debt", methods=["POST"])
def use_in_net_debt(deal_id):
    _deal(deal_id)
    data = db.load(deal_id) or abort(404)
    nd = nd_db.load(deal_id)
    if not nd:
        return _fail(deal_id, "This deal has no net debt schedule yet. Start one in the Net Debt module first.")
    a = data["analysis"]
    nd["settings"]["nwc_actual"] = round(a["summary"]["latest_nwc"], 3)
    nd["settings"]["nwc_peg"] = round(a["peg"]["value"], 3)
    nd_db.save(deal_id, nd)
    return redirect(url_for("net_debt.bridge_page", deal_id=deal_id))


@nwc_bp.route("/template.csv")
def template(deal_id):
    _deal(deal_id)
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(["Month", "Revenue", "COGS", "Trade receivables", "Inventory", "Trade payables",
                     "Other current assets", "Other current liabilities"])
    writer.writerow(["2024-01", 0, 0, 0, 0, 0, 0, 0])
    return Response(out.getvalue(), mimetype="text/csv",
                    headers={"Content-Disposition": "attachment; filename=nwc_template.csv"})


@nwc_bp.route("/sample.csv")
def sample(deal_id):
    _deal(deal_id)
    return send_file(SAMPLE, mimetype="text/csv", as_attachment=True, download_name="sample_nwc_36m.csv")


@nwc_bp.route("/export")
def export(deal_id):
    _deal(deal_id)
    data = db.load(deal_id) or abort(404)
    return send_file(excel.build(data), as_attachment=True, download_name=f"capcurve_nwc_deal_{deal_id}.xlsx",
                     mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
