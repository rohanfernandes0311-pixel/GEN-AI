"""
routes/deploy.py — One-click deployment to Netlify / Vercel
"""

import base64
import json
import logging
import os
import zipfile
from flask import Blueprint, request, jsonify, current_app

logger    = logging.getLogger(__name__)
deploy_bp = Blueprint("deploy", __name__)


def _safe_id(pid: str) -> bool:
    return bool(pid) and len(pid) <= 64 and all(c.isalnum() or c == "-" for c in pid)


# ── Netlify ──────────────────────────────────────────────────────────────────

def _deploy_netlify(project_id: str, zip_path) -> dict:
    """Deploy to Netlify Sites API using ZIP upload."""
    import urllib.request
    import urllib.error

    token = os.getenv("NETLIFY_TOKEN")
    if not token:
        raise ValueError("NETLIFY_TOKEN is not set in .env")

    with open(zip_path, "rb") as fh:
        payload = fh.read()

    url = "https://api.netlify.com/api/v1/sites"
    req = urllib.request.Request(
        url,
        data=payload,
        headers={
            "Content-Type":  "application/zip",
            "Authorization": f"Bearer {token}",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            data = json.loads(resp.read())
            return {"url": data.get("ssl_url") or data.get("url"), "provider": "netlify", "id": data.get("id")}
    except urllib.error.HTTPError as exc:
        body = exc.read().decode()
        raise RuntimeError(f"Netlify error {exc.code}: {body}") from exc


# ── Vercel ────────────────────────────────────────────────────────────────────

def _deploy_vercel(project_id: str, zip_path) -> dict:
    """Deploy to Vercel using the Deployments API."""
    import urllib.request
    import urllib.error

    token = os.getenv("VERCEL_TOKEN")
    if not token:
        raise ValueError("VERCEL_TOKEN is not set in .env")

    # Extract files from ZIP
    files = []
    with zipfile.ZipFile(zip_path) as zf:
        for name in zf.namelist():
            content = zf.read(name)
            files.append({
                "file": name,
                "data": base64.b64encode(content).decode(),
                "encoding": "base64",
            })

    payload = json.dumps({
        "name":    f"prompt2web-{project_id[:8]}",
        "files":   files,
        "projectSettings": {"framework": None},
    }).encode()

    req = urllib.request.Request(
        "https://api.vercel.com/v13/deployments",
        data=payload,
        headers={
            "Content-Type":  "application/json",
            "Authorization": f"Bearer {token}",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            data = json.loads(resp.read())
            deploy_url = f"https://{data.get('url')}"
            return {"url": deploy_url, "provider": "vercel", "id": data.get("id")}
    except urllib.error.HTTPError as exc:
        body = exc.read().decode()
        raise RuntimeError(f"Vercel error {exc.code}: {body}") from exc


# ── Route ─────────────────────────────────────────────────────────────────────

@deploy_bp.post("/deploy")
def deploy():
    """
    POST /api/deploy
    Body: { "project_id": str, "provider": "netlify" | "vercel" }
    """
    data       = request.get_json(silent=True) or {}
    project_id = (data.get("project_id") or "").strip()
    provider   = (data.get("provider") or "netlify").lower()

    if not _safe_id(project_id):
        return jsonify(success=False, error="Invalid project ID."), 400

    if provider not in ("netlify", "vercel"):
        return jsonify(success=False, error="Provider must be 'netlify' or 'vercel'."), 400

    zip_path = current_app.config["PROJECTS_DIR"] / f"{project_id}.zip"
    if not zip_path.exists():
        return jsonify(success=False, error="Project not found."), 404

    try:
        if provider == "netlify":
            result = _deploy_netlify(project_id, zip_path)
        else:
            result = _deploy_vercel(project_id, zip_path)
    except ValueError as exc:
        return jsonify(success=False, error=str(exc)), 400
    except RuntimeError as exc:
        logger.error("Deploy failed: %s", exc)
        return jsonify(success=False, error=str(exc)), 502
    except Exception:
        logger.exception("Unexpected deploy error")
        return jsonify(success=False, error="Deployment failed."), 500

    logger.info("Deployed %s to %s → %s", project_id, provider, result["url"])
    return jsonify(success=True, **result), 200
