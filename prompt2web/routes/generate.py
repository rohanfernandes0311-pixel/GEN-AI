"""
routes/generate.py — Website generation endpoints
"""

import logging
import os
from flask import Blueprint, request, jsonify, send_file, current_app

from services.generator import WebsiteGenerator
from utils.validation   import sanitize_prompt, validate_prompt
from utils.cache        import prompt_cache

logger = logging.getLogger(__name__)
gen_bp = Blueprint("generate", __name__)


def _get_generator() -> WebsiteGenerator:
    return WebsiteGenerator(
        api_key=os.getenv("OPENAI_API_KEY"),
        gemini_api_key=os.getenv("GEMINI_API_KEY"),
        anthropic_api_key=os.getenv("ANTHROPIC_API_KEY"),
        provider=os.getenv("AI_PROVIDER", "openai"),
        projects_dir=current_app.config["PROJECTS_DIR"],
        max_tokens=int(os.getenv("MAX_TOKENS", 4096)),
    )


@gen_bp.post("/generate")
def generate():
    """
    POST /api/generate
    Body: { "prompt": str, "use_tailwind": bool, "mode": str }
    mode: "full" | "navbar" | "hero" | "footer" | "contact" | "react"
    """
    data         = request.get_json(silent=True) or {}
    raw_prompt   = (data.get("prompt") or "").strip()
    use_tailwind = bool(data.get("use_tailwind", False))
    mode         = data.get("mode", "full")

    # ── Validate ────────────────────────────────────────────────────────
    err = validate_prompt(raw_prompt)
    if err:
        return jsonify(success=False, error=err), 400

    prompt = sanitize_prompt(raw_prompt)

    # ── Cache check ─────────────────────────────────────────────────────
    cache_key = f"{prompt}|{use_tailwind}|{mode}"
    cached = prompt_cache.get(cache_key)
    if cached:
        logger.info("Cache hit for prompt: %r", prompt[:60])
        return jsonify(cached), 200

    logger.info("Generate | mode=%s | tailwind=%s | prompt=%r", mode, use_tailwind, prompt[:80])

    # ── Generate ─────────────────────────────────────────────────────────
    try:
        generator = _get_generator()
        result    = generator.generate(prompt, use_tailwind=use_tailwind, mode=mode)
    except ValueError as exc:
        return jsonify(success=False, error=str(exc)), 400
    except RuntimeError as exc:
        logger.error("Generation failed: %s", exc)
        return jsonify(success=False, error=str(exc)), 502
    except Exception:
        logger.exception("Unexpected generation error")
        return jsonify(success=False, error="Internal server error."), 500

    project_id = result["project_id"]
    response   = {
        "success":      True,
        "project_id":   project_id,
        "download_url": f"/api/download/{project_id}",
        "preview_url":  f"/preview/{project_id}",
        "editor_url":   f"/editor/{project_id}",
        "metadata":     result["metadata"],
    }

    prompt_cache.set(cache_key, response, ttl=3600)
    return jsonify(response), 200


@gen_bp.post("/improve")
def improve():
    """
    POST /api/improve
    Body: { "project_id": str, "instruction": str }
    Sends existing code + instruction to AI for targeted improvements.
    """
    data        = request.get_json(silent=True) or {}
    project_id  = (data.get("project_id") or "").strip()
    instruction = (data.get("instruction") or "").strip()

    if not project_id or not instruction:
        return jsonify(success=False, error="project_id and instruction are required."), 400

    err = validate_prompt(instruction)
    if err:
        return jsonify(success=False, error=err), 400

    projects_dir = current_app.config["PROJECTS_DIR"]

    try:
        import zipfile, json as _json
        zip_path = projects_dir / f"{project_id}.zip"
        if not zip_path.exists():
            return jsonify(success=False, error="Project not found."), 404

        # Read existing code from ZIP
        with zipfile.ZipFile(zip_path) as zf:
            html = zf.read("index.html").decode()
            css  = zf.read("style.css").decode()
            js   = zf.read("script.js").decode()

        generator = _get_generator()
        result = generator.improve(
            html=html, css=css, js=js,
            instruction=sanitize_prompt(instruction),
            original_project_id=project_id,
        )
    except Exception as exc:
        logger.exception("Improve failed")
        return jsonify(success=False, error=str(exc)), 500

    new_id = result["project_id"]
    return jsonify(
        success=True,
        project_id=new_id,
        download_url=f"/api/download/{new_id}",
        preview_url=f"/preview/{new_id}",
        editor_url=f"/editor/{new_id}",
        metadata=result["metadata"],
    ), 200


@gen_bp.get("/download/<project_id>")
def download(project_id: str):
    """GET /api/download/<project_id> — stream ZIP file."""
    if not all(c.isalnum() or c == "-" for c in project_id) or len(project_id) > 64:
        return jsonify(success=False, error="Invalid project ID."), 400

    zip_path = current_app.config["PROJECTS_DIR"] / f"{project_id}.zip"
    if not zip_path.exists():
        return jsonify(success=False, error="Project not found."), 404

    return send_file(
        zip_path,
        mimetype="application/zip",
        as_attachment=True,
        download_name=f"prompt2web_{project_id[:8]}.zip",
    )
