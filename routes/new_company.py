"""New deal: optionally from a ledger or trial balance, plus financial statements."""
import threading
from datetime import date

from flask import Blueprint, Response, g, redirect, render_template, request, url_for

from services import shared_uploads, workspace
from services.database import create_deal, delete_deal, get_module_status, list_deals, set_module_status
from services.dealscout_fdd import analytics, claude_utils, statement, tieout
from services.dealscout_fdd import db as fdd_db
from services.dealscout_fdd.ebitda_bridge import compute_bridge, compute_reported_ebitda
from services.dealscout_fdd.pipeline import run_fdd_pipeline
from services.net_debt import db as nd_db

new_company_bp = Blueprint("new_company", __name__, url_prefix="/new")
_busy = threading.Lock()
MAX_COMPANIES = 6


def _form(error=None):
    return render_template("new_company.html", error=error, has_key=claude_utils.has_api_key(),
                           industries=analytics.INDUSTRIES, values=request.form)


def _upload(field, allowed):
    file = request.files.get(field)
    if not file or not file.filename:
        return None
    ext = file.filename.rsplit(".", 1)[-1].lower()
    if ext not in allowed:
        raise ValueError(f"{file.filename}: use {', '.join('.' + a for a in allowed)}.")
    return file.read(), ext, file.filename[:80]


@new_company_bp.route("", methods=["GET"])
def form():
    return _form()


@new_company_bp.route("", methods=["POST"])
def create():
    name = request.form.get("name", "").strip()[:80]
    key = request.form.get("api_key", "").strip()
    try:
        if not name:
            raise ValueError("Give the company a name.")
        if workspace.enabled() and len(list_deals()) >= MAX_COMPANIES:
            raise ValueError("This workspace is full. Delete a company in the Deal Room first.")
        if key:
            if not claude_utils.check_key(key):
                raise ValueError("Anthropic did not accept that API key.")
            claude_utils.use_key(key)
            if workspace.enabled():
                workspace.set_key(g.workspace, key)
        ledger = _upload("ledger", ("csv", "xlsx"))
        trial = _upload("trial_balance", ("csv", "xlsx"))
        accounts = _upload("statements", ("csv", "xlsx", "pdf"))
        industry = request.form.get("industry", "")
        notes_text = request.form.get("description", "").strip()[:300]
        if not ledger and not trial:
            if accounts:
                raise ValueError("Add a general ledger or a trial balance to compare the financial statements with.")
            deal_id = create_deal(name, analytics.INDUSTRIES.get(industry), notes_text or None)
            return redirect(url_for("views.deal_workspace", deal_id=deal_id))
        year_end = None
        if trial:
            try:
                year_end = date.fromisoformat(request.form.get("year_end", ""))
            except ValueError:
                raise ValueError("Enter the trial balance year end date.")
        if not _busy.acquire(timeout=60):
            raise ValueError("Another upload is being processed. Try again in a minute.")
        try:
            deal_id, notes = _build(name, industry, notes_text, ledger, trial, accounts, year_end)
        finally:
            _busy.release()
    except ValueError as exc:
        return _form(str(exc)), 400
    return render_template("new_company_done.html", deal_id=deal_id, notes=notes, name=name,
                           has_net_debt=bool(nd_db.load(deal_id)))


def _build(name, industry, description, ledger, trial, accounts, year_end):
    lines, has_prior, notes = None, False, []
    if trial:
        lines, has_prior, notes = shared_uploads.parse_trial_balance(trial[0], trial[1])
    statements = None
    if accounts:
        statements, note = shared_uploads.parse_financial_statements(accounts[0], accounts[1])
        notes.append("Financial statements: " + note)

    deal_id = create_deal(name, analytics.INDUSTRIES.get(industry), description or "Added from uploaded files")
    try:
        if ledger:
            run_fdd_pipeline(deal_id, ledger[0], ledger[2], ledger[1])
            status = get_module_status(deal_id, "dealscout_fdd")
            if status["status"] != "complete":
                raise ValueError("General ledger: " + (status["error_message"] or "could not be processed."))
        else:
            _from_trial_balance(deal_id, trial[2], lines, has_prior, year_end)

        full = statement.load(deal_id)
        periods = [p for p in analytics.periods(full[0]) if p["key"] != "all"]
        for index, period in enumerate(periods[:2]):
            figures, source = None, None
            if statements and statements[index]:
                figures, source = statements[index], f"Financial statements: {accounts[2]}"
            elif ledger and lines and (index == 0 or has_prior):
                figures, source = shared_uploads.profit_and_loss(lines, index), f"Trial balance: {trial[2]}"
            if figures:
                tieout.save(deal_id, period["label"], figures["revenue"], figures["cogs"], figures["opex"], source)

        if lines:
            ebitda = [0, 0]
            for index, period in enumerate(periods[:2]):
                rows = statement.build_statement(*analytics.in_period(period, *full))
                ebitda[1 - index] = rows[-1]["adjusted"]
            document = shared_uploads.net_debt_document(lines, has_prior, year_end, ebitda)
            if document:
                nd_db.save(deal_id, document)
                set_module_status(deal_id, "net_debt_builder", "complete")
                notes.append("Net debt lines were classified by account name. Review them, then enter the multiple "
                             "and the working capital peg.")
    except Exception as exc:
        delete_deal(deal_id)
        if isinstance(exc, ValueError):
            raise
        raise ValueError("The files could not be processed. Check them against the templates.") from exc
    return deal_id, notes


def _from_trial_balance(deal_id, filename, lines, has_prior, year_end):
    frame = shared_uploads.ledger_frame(lines, has_prior, year_end)
    upload_id = fdd_db.save_ledger_upload(deal_id, filename, len(frame), {"source": "trial balance"})
    fdd_db.save_accounts(deal_id, [dict(account_name=l["name"], account_type=l["pl"] or "other",
                                        classification_source="rule") for l in lines])
    fdd_db.save_transactions(deal_id, upload_id, frame)
    statement.ensure_rule_adjustments(deal_id)
    transactions = fdd_db.get_transactions(deal_id)
    reported, source, revenue = compute_reported_ebitda([], transactions)
    bridge = compute_bridge(reported, fdd_db.get_adjustments(deal_id))
    fdd_db.save_ebitda_summary(deal_id, revenue, reported, source,
                               bridge["management_adjusted_ebitda"], bridge["normalized_ebitda"])
    set_module_status(deal_id, "dealscout_fdd", "complete", step="tb_only")


def _csv(name, text):
    return Response(text, mimetype="text/csv", headers={"Content-Disposition": f"attachment; filename={name}"})


@new_company_bp.route("/trial-balance-template.csv")
def tb_template():
    return _csv("trial_balance_template.csv", """Code,Account,Type,FY25,FY24
4000,Sales revenue,revenue,-1200000,-1050000
5000,Cost of sales,cogs,480000,430000
7000,Salaries and wages,opex,310000,290000
7100,Rent expense,opex,60000,60000
7200,Restructuring costs,opex,25000,0
8000,Depreciation expense,da,30000,28000
1200,Cash at bank,,150000,110000
1100,Trade debtors,,180000,160000
2100,Trade creditors,,-95000,-90000
2300,Bank loan,,-220000,-260000
2400,Corporation tax payable,,-45000,-38000
1500,Fixed assets at cost,,625000,590000
3000,Share capital and retained earnings,,-300000,-230000
""")


@new_company_bp.route("/statements-template.csv")
def statements_template():
    return _csv("financial_statements_template.csv", """Line,FY25,FY24
Revenue,1200000,1050000
Cost of sales,480000,430000
Operating expenses,395000,350000
""")
