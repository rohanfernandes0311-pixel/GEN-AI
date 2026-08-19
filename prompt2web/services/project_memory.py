"""
services/project_memory.py
Project-level memory used to provide context-aware AI edits.
"""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any


class ProjectMemoryStore:
    def __init__(self, projects_dir: Path):
        self.projects_dir = projects_dir

    def _path(self, project_id: str) -> Path:
        return self.projects_dir / f"{project_id}.memory.json"

    def read(self, project_id: str) -> dict[str, Any]:
        path = self._path(project_id)
        if not path.exists():
            return {"events": [], "summary": ""}
        return json.loads(path.read_text(encoding="utf-8"))

    def append_event(self, project_id: str, event_type: str, content: str) -> None:
        doc = self.read(project_id)
        events = doc.setdefault("events", [])
        events.append(
            {
                "type": event_type,
                "content": content,
                "created_at": datetime.utcnow().isoformat() + "Z",
            }
        )
        doc["events"] = events[-50:]

        # Keep a compact rolling summary that can be injected into prompts.
        latest = [e["content"] for e in doc["events"][-6:]]
        doc["summary"] = "\n".join(f"- {line}" for line in latest if line.strip())

        self._path(project_id).write_text(json.dumps(doc, indent=2), encoding="utf-8")

    def context(self, project_id: str) -> str:
        doc = self.read(project_id)
        return (doc.get("summary") or "").strip()
