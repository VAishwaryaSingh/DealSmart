import csv
import io
import os
from urllib.parse import urlsplit

from flask import Blueprint, Response, abort, redirect, render_template, request, send_file, url_for

from services.database import get_deal, get_module_statuses, set_module_status
from services.module_registry import MODULE_REGISTRY
from services import shared_uploads
from services.net_debt import db, example, excel, hidden_scan, knowledge, schedule

net_debt_bp = Blueprint("net_debt", __name__, url_prefix="/deals/<int:deal_id>/net-debt")

MODULE_KEY = "net_debt_builder"
SAMPLE_TB = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "mock_data",
                         "sample_trial_balance_hidden.csv")
CSV_HEADER = ["section", "name", "ref", "is_lease", "value_1", "value_2", "value_3", "buyer", "seller", "rationale"]


@net_debt_bp.before_request
def _same_origin_only():
    origin = request.headers.get("Origin")
    if request.method == "POST" and origin and urlsplit(origin).netloc != request.host:
        abort(403)


def _deal(deal_id):
    return get_deal(deal_id) or abort(404)


def _data(deal_id):
    _deal(deal_id)
    return db.load(deal_id) or abort(404)


def _page(deal_id, template, tab, **extra):
    deal = _deal(deal_id)
    data = db.load(deal_id)
    context = dict(deal=deal, modules=MODULE_REGISTRY, module_statuses=get_module_statuses(deal_id),
                   active_module=MODULE_KEY, tab=tab, sections=schedule.SECTIONS,
                   mechanisms=schedule.MECHANISMS, error=request.args.get("error"))
    if not data:
        return render_template("net_debt/start.html", **context)
    items, settings = data["items"], data["settings"]
    return render_template(
        template, data=data, s=settings, nd=schedule.build(items, settings),
        warnings=schedule.warnings(items, data["mapping"]), **context,
        **{k: (v(data) if callable(v) else v) for k, v in extra.items()},
    )


def _done(deal_id, data, page="schedule_page"):
    db.save(deal_id, data)
    set_module_status(deal_id, MODULE_KEY, "complete")
    return redirect(url_for(f"net_debt.{page}", deal_id=deal_id))


def _fail(deal_id, message, page="schedule_page"):
    return redirect(url_for(f"net_debt.{page}", deal_id=deal_id, error=message))


@net_debt_bp.route("")
def schedule_page(deal_id):
    return _page(deal_id, "net_debt/schedule.html", "schedule_page")


@net_debt_bp.route("/bridge")
def bridge_page(deal_id):
    return _page(
        deal_id, "net_debt/bridge.html", "bridge_page",
        buyer=lambda d: schedule.build(d["items"], d["settings"], "buyer"),
        seller=lambda d: schedule.build(d["items"], d["settings"], "seller"),
        disputed=lambda d: schedule.negotiation(d["items"]),
        comparison=schedule.MECHANISM_COMPARISON,
    )


@net_debt_bp.route("/checks")
def checks_page(deal_id):
    return _page(
        deal_id, "net_debt/checks.html", "checks_page",
        mapping=lambda d: schedule.mapping_check(d["mapping"], d["items"]),
        checklist=lambda d: schedule.completeness(d["items"]),
        cash_checklist=lambda d: schedule.completeness(d["items"], schedule.CASH_CHECKLIST),
    )


def _scan_context(data):
    record = data.get("scan")
    findings = record["findings"] if record else []
    open_ = [f for f in findings if f["status"] == "open"]
    return dict(scan=record, findings=findings, open_findings=open_,
                has_tb=bool(data.get("tb")), tb_count=len(data.get("tb") or []),
                kb=knowledge.KNOWLEDGE)


@net_debt_bp.route("/scan")
def scan_page(deal_id):
    return _page(deal_id, "net_debt/scan.html", "scan_page", sc=_scan_context)


@net_debt_bp.route("/scan/run", methods=["POST"])
def scan_run(deal_id):
    data = _data(deal_id)
    if not data.get("tb"):
        return _fail(deal_id, "Upload a trial balance first.", "scan_page")
    refs = {i["ref"] for i in data["items"] if i["ref"] and i["ref"].lower() != "memo"}
    data["scan"] = hidden_scan.scan(data["tb"], refs)
    return _done(deal_id, data, "scan_page")


@net_debt_bp.route("/scan/apply", methods=["POST"])
def scan_apply(deal_id):
    data = _data(deal_id)
    codes = set(request.form.getlist("code"))
    if not codes:
        return _fail(deal_id, "Tick at least one finding.", "scan_page")
    hidden_scan.apply(data, codes, dismiss=request.form.get("action") == "dismiss")
    return _done(deal_id, data, "scan_page")


@net_debt_bp.route("/scan/upload", methods=["POST"])
def scan_upload(deal_id):
    _deal(deal_id)
    file = request.files.get("file")
    ext = file.filename.rsplit(".", 1)[-1].lower() if file and file.filename and "." in file.filename else ""
    if ext not in ("csv", "xlsx"):
        return _fail(deal_id, "Choose a .csv or .xlsx trial balance.", "scan_page")
    try:
        lines, has_prior, _ = shared_uploads.parse_trial_balance(file.read(), ext)
    except ValueError as exc:
        return _fail(deal_id, str(exc), "scan_page")
    data = db.load(deal_id) or dict(settings=dict(db.BLANK_SETTINGS), items=[], mapping=[])
    data["tb"] = [l for l in lines if not l["pl"]]
    data["tb_has_prior"] = has_prior
    data.pop("scan", None)
    if not data["tb"]:
        return _fail(deal_id, "No balance sheet accounts were found in that trial balance.", "scan_page")
    return _done(deal_id, data, "scan_page")


@net_debt_bp.route("/scan/sample.csv")
def scan_sample(deal_id):
    _deal(deal_id)
    return send_file(SAMPLE_TB, mimetype="text/csv", as_attachment=True, download_name="sample_trial_balance.csv")


@net_debt_bp.route("/inputs")
def inputs_page(deal_id):
    edit = request.args.get("item", type=int)
    return _page(deal_id, "net_debt/inputs.html", "inputs_page",
                 item=lambda d: next((i for i in d["items"] if i["id"] == edit), None))


@net_debt_bp.route("/start", methods=["POST"])
def start(deal_id):
    _deal(deal_id)
    if request.form.get("source") == "example":
        data = dict(settings=dict(example.SETTINGS), items=example.items(), mapping=example.mapping())
        return _done(deal_id, data)

    file = request.files.get("file")
    if not file or not file.filename:
        return _fail(deal_id, "Choose a CSV file.")
    try:
        reader = csv.DictReader(io.StringIO(file.read().decode("utf-8-sig")))
        missing = [c for c in ("section", "name", "value_3") if c not in (reader.fieldnames or [])]
        if missing:
            return _fail(deal_id, f"Missing column(s): {', '.join(missing)}. Download the template.")
        items = []
        for line, row in enumerate(reader, 2):
            if not any((v or "").strip() for v in row.values() if isinstance(v, str)):
                continue
            section = (row.get("section") or "").strip().lower()
            name = (row.get("name") or "").strip()
            if section not in schedule.SECTIONS or not name:
                return _fail(deal_id, f"Row {line}: needs a name and a section from {', '.join(schedule.SECTIONS)}.")
            items.append(_item(section, row))
    except (UnicodeDecodeError, ValueError, csv.Error):
        return _fail(deal_id, "Could not read the file. Use the CSV template with numbers in the value columns.")
    if not items:
        return _fail(deal_id, "The file has no rows.")
    mapping = {i["ref"]: dict(ref=i["ref"], name=i["name"], net_debt=1, nwc=0, excluded=0)
               for i in items if i["ref"] and i["ref"].lower() != "memo"}
    old = db.load(deal_id)
    settings = old["settings"] if old and not old["settings"]["illustrative"] else dict(db.BLANK_SETTINGS)
    return _done(deal_id, dict(settings=settings, items=items, mapping=list(mapping.values())), "inputs_page")


def _item(section, row):
    def position(key):
        value = schedule.number(row.get(key), default=None)
        return schedule.signed(section, value)

    lease = str(row.get("is_lease") or "").strip().lower() in ("1", "yes", "y", "true", "on")
    return dict(
        section=section, name=(row.get("name") or "").strip(), ref=(row.get("ref") or "").strip(),
        tag=schedule.LEASE if lease and section == "debt" else "",
        values=[schedule.signed(section, schedule.number(row.get(f"value_{n}"))) for n in (1, 2, 3)],
        buyer=position("buyer"), seller=position("seller"), rationale=(row.get("rationale") or "").strip(),
    )


@net_debt_bp.route("/item", methods=["POST"])
def save_item(deal_id):
    data = _data(deal_id)
    item_id = request.form.get("id", type=int)
    if request.form.get("delete"):
        data["items"] = [i for i in data["items"] if i["id"] != item_id]
        return _done(deal_id, data)
    section = request.form.get("section")
    if section not in schedule.SECTIONS or not request.form.get("name", "").strip():
        return _fail(deal_id, "A line needs a name and a section.", "inputs_page")
    try:
        item = _item(section, request.form)
    except ValueError:
        return _fail(deal_id, "Amounts must be numbers.", "inputs_page")
    index = next((n for n, i in enumerate(data["items"]) if i["id"] == item_id), None)
    if index is None:
        data["items"].append(item)
    else:
        data["items"][index] = dict(item, id=item_id)
    ref = item["ref"]
    if ref and ref.lower() != "memo" and not any(m["ref"] == ref for m in data["mapping"]):
        data["mapping"].append(dict(ref=ref, name=item["name"], net_debt=1, nwc=0, excluded=0))
    return _done(deal_id, data)


@net_debt_bp.route("/settings", methods=["POST"])
def save_settings(deal_id):
    data = _data(deal_id)
    s, form = data["settings"], request.form
    try:
        for key in ("ebitda_post", "rent", "interest"):
            s[key] = [schedule.number(form.get(f"{key}_{n}")) for n in (0, 1, 2)]
        s["nwc_manual"] = bool(form.get("nwc_manual"))
        typed_nwc = s["nwc_manual"] or not s.get("nwc_available")     # otherwise CapCurve supplies them
        for key in ("multiple", "daily_accrual", "days", "leakage") + (("nwc_actual", "nwc_peg") if typed_nwc else ()):
            s[key] = schedule.number(form.get(key))
    except ValueError:
        return _fail(deal_id, "Amounts must be numbers.", "inputs_page")
    s["dates"] = [form.get(f"date_{n}", "").strip() or s["dates"][n] for n in (0, 1, 2)]
    s["basis"] = "post" if form.get("basis") == "post" else "pre"
    s["mechanism"] = form.get("mechanism") if form.get("mechanism") in schedule.MECHANISMS else s["mechanism"]
    return _done(deal_id, data, "bridge_page")


@net_debt_bp.route("/mapping", methods=["POST"])
def save_mapping(deal_id):
    data = _data(deal_id)
    rows = schedule.mapping_check(data["mapping"], data["items"])
    new_ref = request.form.get("new_ref", "").strip()
    if new_ref and not any(r["ref"] == new_ref for r in rows):
        rows.append(dict(ref=new_ref, name=request.form.get("new_name", "").strip(), net_debt=0, nwc=0, excluded=0))
    data["mapping"] = [
        dict(ref=r["ref"], name=r["name"], **{
            k: int(f"{k}:{r['ref']}" in request.form) if r["ref"] != new_ref else r[k]
            for k in ("net_debt", "nwc", "excluded")})
        for r in rows
    ]
    return _done(deal_id, data, "checks_page")


@net_debt_bp.route("/template.csv")
def template(deal_id):
    _deal(deal_id)
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(CSV_HEADER)
    writer.writerow(["debt", "Term loan", "BS-210", "", 0, 0, 0, "", "", "Principal repayable at completion"])
    writer.writerow(["debt", "Lease liabilities", "BS-215", "yes", 0, 0, 0, "", "", ""])
    writer.writerow(["cash", "Cash at bank", "BS-100", "", 0, 0, 0, "", "", ""])
    writer.writerow(["debt_like", "Corporation tax payable", "BS-245", "", 0, 0, 0, "", "", ""])
    writer.writerow(["cash_adj", "Rent deposit", "BS-105", "", 0, 0, 0, "", "", ""])
    return Response(out.getvalue(), mimetype="text/csv",
                    headers={"Content-Disposition": "attachment; filename=net_debt_template.csv"})


@net_debt_bp.route("/export")
def export(deal_id):
    data = _data(deal_id)
    return send_file(excel.build(data), as_attachment=True, download_name=f"net_debt_deal_{deal_id}.xlsx",
                     mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
