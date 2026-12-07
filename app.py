import os
from flask import Flask, jsonify, request
from dotenv import load_dotenv

load_dotenv()

from services.database import init_db
from routes.views import views_bp
from routes.api import api_bp
from routes.dealscout_fdd import dealscout_fdd_bp
from routes.net_debt import net_debt_bp
from services.net_debt.db import init_tables as init_net_debt_tables
from services.dealscout_fdd.tieout import init_table as init_tieout_table


def create_app():
    app = Flask(__name__)
    app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY", "dev-key-change-me")
    app.config["MAX_CONTENT_LENGTH"] = 100 * 1024 * 1024  # 100MB, GLs can be large

    demo = os.environ.get("DEMO_MODE") == "1"
    app.config["DEMO"] = demo

    @app.before_request
    def _read_only_demo():
        if demo and request.method not in ("GET", "HEAD", "OPTIONS"):
            return jsonify({"error": "This is a read-only demo."}), 403

    @app.context_processor
    def _demo_flag():
        return {"demo": demo}

    app.register_blueprint(views_bp)
    app.register_blueprint(api_bp)
    app.register_blueprint(dealscout_fdd_bp)
    app.register_blueprint(net_debt_bp)

    init_db()
    init_net_debt_tables()
    init_tieout_table()
    return app


app = create_app()

if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5003, debug=True)
