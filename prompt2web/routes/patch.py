"""
routes/patch.py
Partial update and component edit APIs.
"""

from __future__ import annotations

import logging
import os

from flask import Blueprint, current_app, jsonify, request

from services.agent_workflow import AgentWorkflow
from services.generator import WebsiteGenerator
from services.project_store import apply_patches, safe_project_id

logger = logging.getLogger(__name__)
patch_bp = Blueprint("patch", __name__)


def _workflow() -> AgentWorkflow:
    generator = WebsiteGenerator(
        api_key=os.getenv("OPENAI_API_KEY"),
        gemini_api_key=os.getenv("GEMINI_API_KEY"),
        anthropic_api_key=os.getenv("ANTHROPIC_API_KEY"),
        provider=os.getenv("AI_PROVIDER", "openai"),
        projects_dir=current_app.config["PROJECTS_DIR"],
        max_tokens=int(os.getenv("MAX_TOKENS", 4096)),
    )
    return AgentWorkflow(current_app.config["PROJECTS_DIR"], generator)


@patch_bp.post("/projects/<project_id>/patches")
def apply_project_patches(project_id: str):
    if not safe_project_id(project_id):
        return jsonify(success=False, error="Invalid project ID."), 400

    data = request.get_json(silent=True) or {}
    patches = data.get("patches") or []
    base_version = data.get("base_version") or data.get("baseVersion")

    if not isinstance(patches, list) or not patches:
        return jsonify(success=False, error="patches must be a non-empty list."), 400

    try:
        result = apply_patches(
            current_app.config["PROJECTS_DIR"],
            project_id,
            patches,
            expected_version=base_version,
        )
        return jsonify(
            success=True,
            applied=result["applied"],
            version=result["version"],
            code=result["code"],
        )
    except FileNotFoundError:
        return jsonify(success=False, error="Project not found."), 404
    except ValueError as exc:
        return jsonify(success=False, error=str(exc)), 409
    except Exception as exc:
        logger.exception("Patch application failed")
        return jsonify(success=False, error=str(exc)), 500


@patch_bp.post("/projects/<project_id>/components/<component>/edit")
def edit_component(project_id: str, component: str):
    if not safe_project_id(project_id):
        return jsonify(success=False, error="Invalid project ID."), 400

    component = (component or "").strip().lower()
    allowed = {"navbar", "hero", "footer", "contact"}
    if component not in allowed:
        return jsonify(success=False, error=f"Unsupported component. Allowed: {', '.join(sorted(allowed))}"), 400

    data = request.get_json(silent=True) or {}
    instruction = (data.get("instruction") or "").strip()
    if not instruction:
        return jsonify(success=False, error="instruction is required."), 400

    try:
        result = _workflow().run_component_edit(project_id, component, instruction)
        return jsonify(success=True, component=component, **result)
    except FileNotFoundError:
        return jsonify(success=False, error="Project not found."), 404
    except Exception as exc:
        logger.exception("Component edit failed")
        return jsonify(success=False, error=str(exc)), 500
