"""
routes/main.py — Page routes (HTML views)
"""

from flask import Blueprint, render_template

main_bp = Blueprint("main", __name__)


@main_bp.get("/")
def index():
    return render_template("index.html")


@main_bp.get("/dashboard")
def dashboard():
    return render_template("dashboard.html")


@main_bp.get("/preview/<project_id>")
def preview(project_id: str):
    return render_template("preview.html", project_id=project_id)


@main_bp.get("/editor/<project_id>")
def editor(project_id: str):
    return render_template("editor.html", project_id=project_id)


@main_bp.get("/studio")
def studio():
    return render_template("studio.html")
