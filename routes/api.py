from flask import Blueprint, request, jsonify, abort

from services.database import create_deal, get_deal, list_deals, delete_deal

api_bp = Blueprint("api", __name__, url_prefix="/api")


@api_bp.route("/deals", methods=["POST"])
def create_deal_route():
    data = request.get_json(force=True, silent=True)
    if not isinstance(data, dict):
        return jsonify({"error": "Send a JSON object"}), 400
    name = (data.get("name") or "").strip()
    if not name:
        return jsonify({"error": "name is required"}), 400
    deal_id = create_deal(
        name=name,
        industry=(data.get("industry") or "").strip() or None,
        description=(data.get("description") or "").strip() or None,
    )
    return jsonify({"id": deal_id}), 201


@api_bp.route("/deals", methods=["GET"])
def list_deals_route():
    return jsonify(list_deals())


@api_bp.route("/deals/<int:deal_id>", methods=["GET"])
def get_deal_route(deal_id):
    deal = get_deal(deal_id)
    if not deal:
        abort(404)
    return jsonify(deal)


@api_bp.route("/deals/<int:deal_id>", methods=["DELETE"])
def delete_deal_route(deal_id):
    delete_deal(deal_id)
    return jsonify({"ok": True})
