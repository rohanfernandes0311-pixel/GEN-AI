"""
services/chat_sessions.py
Simple JSON-backed chat session persistence.
"""

from __future__ import annotations

import json
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any


class ChatSessionStore:
    def __init__(self, projects_dir: Path):
        self.sessions_dir = projects_dir / "sessions"
        self.sessions_dir.mkdir(exist_ok=True)

    def _path(self, session_id: str) -> Path:
        return self.sessions_dir / f"{session_id}.json"

    def create_session(self, project_id: str | None = None, title: str = "") -> dict[str, Any]:
        session_id = str(uuid.uuid4())
        now = datetime.utcnow().isoformat() + "Z"
        session = {
            "session_id": session_id,
            "project_id": project_id,
            "title": title or "Prompt2Web Chat",
            "created_at": now,
            "updated_at": now,
            "messages": [],
        }
        self._path(session_id).write_text(json.dumps(session, indent=2), encoding="utf-8")
        return session

    def get(self, session_id: str) -> dict[str, Any]:
        path = self._path(session_id)
        if not path.exists():
            raise FileNotFoundError("Session not found")
        return json.loads(path.read_text(encoding="utf-8"))

    def add_message(self, session_id: str, role: str, content: str, meta: dict[str, Any] | None = None) -> dict[str, Any]:
        session = self.get(session_id)
        message = {
            "id": str(uuid.uuid4()),
            "role": role,
            "content": content,
            "meta": meta or {},
            "created_at": datetime.utcnow().isoformat() + "Z",
        }
        session["messages"].append(message)
        session["updated_at"] = datetime.utcnow().isoformat() + "Z"
        self._path(session_id).write_text(json.dumps(session, indent=2), encoding="utf-8")
        return message

    def messages(self, session_id: str) -> list[dict[str, Any]]:
        return self.get(session_id).get("messages", [])
