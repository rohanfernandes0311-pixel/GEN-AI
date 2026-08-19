"""
services/agent_workflow.py
Agent pipeline for plan -> generate/refine -> patch update.
"""

from __future__ import annotations

import difflib
import json
from datetime import datetime
from pathlib import Path
from typing import Any, Generator

from services.chat_sessions import ChatSessionStore
from services.generator import (
    SYSTEM_PROMPT,
    WebsiteGenerator,
    _build_user_prompt,
    _parse_ai_response,
)
from services.project_memory import ProjectMemoryStore
from services.project_store import (
    apply_patches,
    extract_body_fragment,
    find_component_range,
    read_project,
)


class AgentWorkflow:
    def __init__(self, projects_dir: Path, generator: WebsiteGenerator):
        self.projects_dir = projects_dir
        self.generator = generator
        self.sessions = ChatSessionStore(projects_dir)
        self.memory = ProjectMemoryStore(projects_dir)

    def create_session(self, project_id: str | None = None, title: str = "") -> dict[str, Any]:
        return self.sessions.create_session(project_id=project_id, title=title)

    def get_messages(self, session_id: str) -> list[dict[str, Any]]:
        return self.sessions.messages(session_id)

    def _build_plan(self, message: str, component: str | None = None) -> list[str]:
        scope = component if component else "project"
        return [
            f"Analyze request and {scope} context",
            "Generate refined code changes",
            "Compute minimal file patches",
            "Apply patches and refresh live preview",
        ]

    def _token_events(self, text: str) -> Generator[dict[str, Any], None, None]:
        for i, token in enumerate(text.split()):
            yield {"event": "token", "data": {"index": i, "token": token + " "}}

    def _diff_to_patches(self, old_text: str, new_text: str, file_name: str) -> list[dict[str, Any]]:
        old_lines = old_text.splitlines()
        new_lines = new_text.splitlines()
        matcher = difflib.SequenceMatcher(a=old_lines, b=new_lines)

        patches: list[dict[str, Any]] = []
        for tag, i1, i2, j1, j2 in matcher.get_opcodes():
            if tag == "equal":
                continue
            content = "\n".join(new_lines[j1:j2])
            patches.append(
                {
                    "op": "replace_range",
                    "file": file_name,
                    "start_line": i1 + 1,
                    "end_line": i2,
                    "content": content,
                }
            )
        return patches

    def _generate_component_files(
        self,
        component: str,
        instruction: str,
        project_context: str,
    ) -> dict[str, str]:
        prompt = (
            f"Target component: {component}.\n"
            f"Instruction: {instruction}\n\n"
            f"Project context:\n{project_context[:2500]}\n"
            "Generate compatible component code for this project."
        )
        user_prompt = _build_user_prompt(prompt, use_tailwind=False, mode=component)
        raw = self.generator._call_ai(SYSTEM_PROMPT, user_prompt)
        return _parse_ai_response(raw)

    def _component_patches(self, project_id: str, component: str, instruction: str) -> list[dict[str, Any]]:
        current = read_project(self.projects_dir, project_id)
        generated = self._generate_component_files(component, instruction, current["html"])

        fragment = extract_body_fragment(generated.get("html", ""))
        target_range = find_component_range(current["html"], component)

        patches: list[dict[str, Any]] = []
        if target_range:
            start_line, end_line = target_range
            patches.append(
                {
                    "op": "replace_range",
                    "file": "index.html",
                    "start_line": start_line,
                    "end_line": end_line,
                    "content": fragment,
                }
            )
        else:
            patches.append(
                {
                    "op": "append",
                    "file": "index.html",
                    "content": f"\n<!-- AI Component: {component} -->\n{fragment}\n",
                }
            )

        css_content = (generated.get("css") or "").strip()
        if css_content:
            patches.append(
                {
                    "op": "append",
                    "file": "style.css",
                    "content": f"/* AI {component} update */\n{css_content}",
                }
            )

        js_content = (generated.get("js") or "").strip()
        if js_content:
            patches.append(
                {
                    "op": "append",
                    "file": "script.js",
                    "content": f"// AI {component} update\n{js_content}",
                }
            )

        return patches

    def run_component_edit(self, project_id: str, component: str, instruction: str) -> dict[str, Any]:
        patches = self._component_patches(project_id, component, instruction)
        result = apply_patches(self.projects_dir, project_id, patches)
        self.memory.append_event(project_id, "component_edit", f"{component}: {instruction}")
        return {
            "patches": patches,
            "version": result["version"],
            "code": result["code"],
        }

    def _improve_with_context(self, project_id: str, instruction: str) -> dict[str, Any]:
        project = read_project(self.projects_dir, project_id)
        context = self.memory.context(project_id)

        merged_instruction = instruction
        if context:
            merged_instruction = (
                "Project memory context:\n"
                f"{context}\n\n"
                "Current request:\n"
                f"{instruction}"
            )

        improved = self.generator.improve(
            html=project["html"],
            css=project["css"],
            js=project["js"],
            instruction=merged_instruction,
            original_project_id=project_id,
        )

        improved_code = read_project(self.projects_dir, improved["project_id"])

        patches = []
        patches += self._diff_to_patches(project["html"], improved_code["html"], "index.html")
        patches += self._diff_to_patches(project["css"], improved_code["css"], "style.css")
        patches += self._diff_to_patches(project["js"], improved_code["js"], "script.js")

        if not patches:
            return {
                "patches": [],
                "code": {"html": project["html"], "css": project["css"], "js": project["js"]},
                "version": project["version"],
            }

        applied = apply_patches(self.projects_dir, project_id, patches)
        self.memory.append_event(project_id, "refine", instruction)

        return {
            "patches": patches,
            "code": applied["code"],
            "version": applied["version"],
        }

    def stream_update(
        self,
        session_id: str,
        project_id: str,
        message: str,
        component: str | None = None,
    ) -> Generator[dict[str, Any], None, None]:
        self.sessions.add_message(session_id, "user", message, {"project_id": project_id, "component": component})

        yield {"event": "session", "data": {"session_id": session_id, "project_id": project_id}}

        for i, step in enumerate(self._build_plan(message, component), start=1):
            yield {"event": "plan_step", "data": {"index": i, "text": step}}

        intro = "Planning complete. Generating incremental code updates now."
        for token in self._token_events(intro):
            yield token

        if component:
            result = self.run_component_edit(project_id, component, message)
        else:
            result = self._improve_with_context(project_id, message)

        for patch in result["patches"]:
            yield {"event": "file_patch", "data": patch}

        assistant_summary = (
            f"Applied {len(result['patches'])} patch operations "
            f"at {datetime.utcnow().isoformat()}Z"
        )
        self.sessions.add_message(
            session_id,
            "assistant",
            assistant_summary,
            {
                "patch_count": len(result["patches"]),
                "version": result["version"],
                "component": component,
            },
        )

        yield {"event": "preview_status", "data": {"status": "ready"}}
        yield {"event": "preview_payload", "data": result["code"]}
        yield {
            "event": "done",
            "data": {
                "ok": True,
                "version": result["version"],
                "patch_count": len(result["patches"]),
            },
        }
