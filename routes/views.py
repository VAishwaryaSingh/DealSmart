from flask import Blueprint, render_template, abort

from services.database import list_deals, get_deal, get_module_statuses
from services.module_registry import MODULE_REGISTRY

views_bp = Blueprint("views", __name__)


@views_bp.route("/")
def deal_room():
    deals = list_deals()
    for d in deals:
        d["module_statuses"] = get_module_statuses(d["id"])
    return render_template("index.html", deals=deals)


@views_bp.route("/deals/<int:deal_id>")
def deal_workspace(deal_id):
    deal = get_deal(deal_id)
    if not deal:
        abort(404)
    module_statuses = get_module_statuses(deal_id)
    return render_template(
        "deal_workspace.html",
        deal=deal,
        modules=MODULE_REGISTRY,
        module_statuses=module_statuses,
        active_module=None,
    )


@views_bp.route("/methodology")
def methodology():
    return render_template("methodology.html")
