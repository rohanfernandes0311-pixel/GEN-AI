"""
routes/projects.py — Project management endpoints
"""

import json
import logging
from flask import Blueprint, jsonify, current_app

logger = logging.getLogger(__name__)
projects_bp = Blueprint("projects", __name__)


def _safe_id(project_id: str) -> bool:
    return (
        bool(project_id)
        and len(project_id) <= 64
        and all(c.isalnum() or c == "-" for c in project_id)
    )


@projects_bp.get("/projects")
def list_projects():
    """GET /api/projects — list all projects sorted newest-first."""
    projects = []
    projects_dir = current_app.config["PROJECTS_DIR"]
    for meta_file in sorted(projects_dir.glob("*.json"), reverse=True):
        try:
            projects.append(json.loads(meta_file.read_text()))
        except Exception:
            pass
    return jsonify(success=True, projects=projects)


@projects_bp.get("/projects/<project_id>")
def get_project(project_id: str):
    """GET /api/projects/<project_id> — single project metadata."""
    if not _safe_id(project_id):
        return jsonify(success=False, error="Invalid project ID."), 400

    meta_path = current_app.config["PROJECTS_DIR"] / f"{project_id}.json"
    if not meta_path.exists():
        return jsonify(success=False, error="Project not found."), 404

    return jsonify(success=True, project=json.loads(meta_path.read_text()))


@projects_bp.get("/projects/<project_id>/code")
def get_project_code(project_id: str):
    """GET /api/projects/<project_id>/code — returns HTML/CSS/JS from ZIP."""
    if not _safe_id(project_id):
        return jsonify(success=False, error="Invalid project ID."), 400

    import zipfile
    zip_path = current_app.config["PROJECTS_DIR"] / f"{project_id}.zip"
    if not zip_path.exists():
        return jsonify(success=False, error="Project not found."), 404

    try:
        with zipfile.ZipFile(zip_path) as zf:
            html = zf.read("index.html").decode()
            css  = zf.read("style.css").decode()
            js   = zf.read("script.js").decode()
    except Exception as exc:
        logger.error("Failed to read ZIP for %s: %s", project_id, exc)
        return jsonify(success=False, error="Could not read project files."), 500

    return jsonify(success=True, html=html, css=css, js=js)


@projects_bp.delete("/projects/<project_id>")
def delete_project(project_id: str):
    """DELETE /api/projects/<project_id> — remove project files."""
    if not _safe_id(project_id):
        return jsonify(success=False, error="Invalid project ID."), 400

    projects_dir = current_app.config["PROJECTS_DIR"]
    deleted = []

    for ext in (".zip", ".json"):
        path = projects_dir / f"{project_id}{ext}"
        if path.exists():
            path.unlink()
            deleted.append(path.name)

    if not deleted:
        return jsonify(success=False, error="Project not found."), 404

    return jsonify(success=True, deleted=deleted)
