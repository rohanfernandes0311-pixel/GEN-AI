"""
routes/editor.py — Code editor save endpoints
"""

import json
import logging
import zipfile
from flask import Blueprint, request, jsonify, current_app

logger     = logging.getLogger(__name__)
editor_bp  = Blueprint("editor", __name__)


def _safe_id(pid: str) -> bool:
    return bool(pid) and len(pid) <= 64 and all(c.isalnum() or c == "-" for c in pid)


@editor_bp.post("/editor/<project_id>/save")
def save_code(project_id: str):
    """
    POST /api/editor/<project_id>/save
    Body: { "html": str, "css": str, "js": str }
    Updates the ZIP with edited code.
    """
    if not _safe_id(project_id):
        return jsonify(success=False, error="Invalid project ID."), 400

    projects_dir = current_app.config["PROJECTS_DIR"]
    zip_path     = projects_dir / f"{project_id}.zip"
    meta_path    = projects_dir / f"{project_id}.json"

    if not zip_path.exists():
        return jsonify(success=False, error="Project not found."), 404

    data = request.get_json(silent=True) or {}
    html = data.get("html", "")
    css  = data.get("css",  "")
    js   = data.get("js",   "")

    if not html:
        return jsonify(success=False, error="HTML content is required."), 400

    # Read existing metadata + readme
    try:
        with zipfile.ZipFile(zip_path) as zf:
            metadata = json.loads(zf.read("metadata.json").decode())
            readme   = zf.read("README.txt").decode()
    except Exception as exc:
        logger.error("Failed to read project %s: %s", project_id, exc)
        return jsonify(success=False, error="Could not read project."), 500

    # Rewrite ZIP
    try:
        with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
            zf.writestr("index.html",    html)
            zf.writestr("style.css",     css)
            zf.writestr("script.js",     js)
            zf.writestr("README.txt",    readme)
            zf.writestr("metadata.json", json.dumps(metadata, indent=2))
    except Exception as exc:
        logger.error("Failed to write ZIP for %s: %s", project_id, exc)
        return jsonify(success=False, error="Could not save project."), 500

    logger.info("Saved edited code for project %s", project_id)
    return jsonify(success=True, message="Project saved successfully.")
