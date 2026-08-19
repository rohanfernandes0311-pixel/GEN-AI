"""
Prompt2Web AI — Production Flask Application
=============================================
Modular, secure, scalable backend for AI website generation.
"""

import os
import logging
from datetime import datetime
from pathlib import Path

from flask import Flask, jsonify
from flask_cors import CORS
from dotenv import load_dotenv

load_dotenv()

# ── Logging ────────────────────────────────────────────────────────────────────
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s — %(message)s",
)
logger = logging.getLogger(__name__)

# ── App factory ────────────────────────────────────────────────────────────────

def create_app() -> Flask:
    app = Flask(__name__, template_folder="templates", static_folder="static")

    app.config["SECRET_KEY"] = os.getenv("SECRET_KEY", "dev-secret-change-in-prod")
    app.config["PROJECTS_DIR"] = Path(os.getenv("PROJECTS_DIR", "generated_projects"))
    app.config["PROJECTS_DIR"].mkdir(exist_ok=True)

    CORS(app, supports_credentials=True)

    # ── Register blueprints ────────────────────────────────────────────────────
    from routes.main      import main_bp
    from routes.generate  import gen_bp
    from routes.projects  import projects_bp
    from routes.editor    import editor_bp
    from routes.deploy    import deploy_bp
    from routes.chat      import chat_bp
    from routes.patch     import patch_bp

    app.register_blueprint(main_bp)
    app.register_blueprint(gen_bp,      url_prefix="/api")
    app.register_blueprint(projects_bp, url_prefix="/api")
    app.register_blueprint(editor_bp,   url_prefix="/api")
    app.register_blueprint(deploy_bp,   url_prefix="/api")
    app.register_blueprint(chat_bp,     url_prefix="/api")
    app.register_blueprint(patch_bp,    url_prefix="/api")

    # ── Centralised error handlers ─────────────────────────────────────────────
    @app.errorhandler(400)
    def bad_request(e):
        return jsonify(success=False, error=str(e)), 400

    @app.errorhandler(404)
    def not_found(e):
        return jsonify(success=False, error="Resource not found."), 404

    @app.errorhandler(429)
    def too_many(e):
        return jsonify(success=False, error="Rate limit exceeded. Please wait before retrying."), 429

    @app.errorhandler(500)
    def internal(e):
        logger.exception("Unhandled server error")
        return jsonify(success=False, error="Internal server error."), 500

    # ── Health check ───────────────────────────────────────────────────────────
    @app.get("/health")
    def health():
        return jsonify(
            status="ok",
            provider=os.getenv("AI_PROVIDER", "openai"),
            timestamp=datetime.utcnow().isoformat() + "Z",
        )

    return app


app = create_app()

if __name__ == "__main__":
    port  = int(os.getenv("PORT", 5000))
    debug = os.getenv("FLASK_DEBUG", "false").lower() == "true"
    app.run(host="0.0.0.0", port=port, debug=debug)
