"""
routes/chat.py
Chat session and streaming endpoints for real-time AI coding workflows.
"""

from __future__ import annotations

import json
import logging
import os

from flask import Blueprint, Response, current_app, jsonify, request, stream_with_context

from services.agent_workflow import AgentWorkflow
from services.generator import WebsiteGenerator
from services.project_store import safe_project_id

logger = logging.getLogger(__name__)
chat_bp = Blueprint("chat", __name__)


def _get_generator() -> WebsiteGenerator:
    return WebsiteGenerator(
        api_key=os.getenv("OPENAI_API_KEY"),
        gemini_api_key=os.getenv("GEMINI_API_KEY"),
        anthropic_api_key=os.getenv("ANTHROPIC_API_KEY"),
        provider=os.getenv("AI_PROVIDER", "openai"),
        projects_dir=current_app.config["PROJECTS_DIR"],
        max_tokens=int(os.getenv("MAX_TOKENS", 4096)),
    )


def _workflow() -> AgentWorkflow:
    return AgentWorkflow(current_app.config["PROJECTS_DIR"], _get_generator())


def _sse(event: str, data: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(data)}\n\n"


@chat_bp.post("/chat/sessions")
def create_session():
    data = request.get_json(silent=True) or {}
    project_id = (data.get("project_id") or "").strip() or None
    title = (data.get("title") or "").strip()

    if project_id and not safe_project_id(project_id):
        return jsonify(success=False, error="Invalid project ID."), 400

    try:
        session = _workflow().create_session(project_id=project_id, title=title)
        return jsonify(success=True, session=session), 201
    except Exception as exc:
        logger.exception("Failed to create chat session")
        return jsonify(success=False, error=str(exc)), 500


@chat_bp.get("/chat/sessions/<session_id>/messages")
def get_messages(session_id: str):
    try:
        messages = _workflow().get_messages(session_id)
        return jsonify(success=True, messages=messages)
    except FileNotFoundError:
        return jsonify(success=False, error="Session not found."), 404
    except Exception as exc:
        logger.exception("Failed to get messages")
        return jsonify(success=False, error=str(exc)), 500


@chat_bp.post("/chat/sessions/<session_id>/stream")
def stream_chat(session_id: str):
    data = request.get_json(silent=True) or {}
    project_id = (data.get("project_id") or "").strip()
    message = (data.get("message") or "").strip()
    component = (data.get("component") or "").strip().lower() or None

    if not project_id or not safe_project_id(project_id):
        return jsonify(success=False, error="Valid project_id is required."), 400
    if not message:
        return jsonify(success=False, error="message is required."), 400

    def event_stream():
        try:
            for evt in _workflow().stream_update(
                session_id=session_id,
                project_id=project_id,
                message=message,
                component=component,
            ):
                yield _sse(evt["event"], evt["data"])
        except FileNotFoundError:
            yield _sse("error", {"message": "Project or session not found."})
        except ValueError as exc:
            yield _sse("error", {"message": str(exc)})
        except Exception as exc:
            logger.exception("Streaming workflow failed")
            yield _sse("error", {"message": str(exc)})

    return Response(
        stream_with_context(event_stream()),
        mimetype="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
