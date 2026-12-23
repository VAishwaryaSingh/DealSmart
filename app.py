import os
from urllib.parse import urlsplit

from flask import Flask, abort, g, jsonify, request
from dotenv import load_dotenv

load_dotenv()

from services.database import init_db
from routes.views import views_bp
from routes.api import api_bp
from routes.dealscout_fdd import dealscout_fdd_bp
from routes.net_debt import net_debt_bp
from routes.nwc import nwc_bp
from routes.new_company import new_company_bp
from services import database, workspace
from services.dealscout_fdd import claude_utils
from services.net_debt.db import init_tables as init_net_debt_tables
from services.nwc.db import init_tables as init_nwc_tables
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
    def _mode_flags():
        return {"demo": demo, "try_mode": workspace.enabled()}

    @app.before_request
    def _same_origin_writes():
        origin = request.headers.get("Origin")
        if request.method not in ("GET", "HEAD", "OPTIONS") and origin and urlsplit(origin).netloc != request.host:
            abort(403)

    if workspace.enabled():
        app.config["MAX_CONTENT_LENGTH"] = 10 * 1024 * 1024

        @app.before_request
        def _open_workspace():
            if request.endpoint == "static":
                return
            g.workspace, g.new_workspace = workspace.open_workspace(request.cookies.get(workspace.COOKIE))
            database.current_db.set(str(workspace.path_for(g.workspace)))
            claude_utils.use_key(workspace.get_key(g.workspace))

        @app.after_request
        def _keep_workspace(response):
            if g.get("new_workspace"):
                response.set_cookie(workspace.COOKIE, g.workspace, max_age=workspace.MAX_AGE, httponly=True,
                                    samesite="Lax", secure=request.headers.get("X-Forwarded-Proto") == "https")
            return response

    app.register_blueprint(views_bp)
    app.register_blueprint(api_bp)
    app.register_blueprint(dealscout_fdd_bp)
    app.register_blueprint(net_debt_bp)
    app.register_blueprint(nwc_bp)
    app.register_blueprint(new_company_bp)

    init_db()
    init_net_debt_tables()
    init_nwc_tables()
    init_tieout_table()
    return app


app = create_app()

if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5003, debug=True)
