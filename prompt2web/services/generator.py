"""
services/generator.py — AI generation pipeline
===============================================
Handles prompt engineering, AI calls, response parsing,
ZIP creation, and metadata persistence.

Supports:
  - OpenAI GPT-4o
  - Google Gemini 1.5 Pro
  - Anthropic Claude (claude-sonnet-4-20250514)
  - Component modes: full | navbar | hero | footer | contact | react
  - AI iteration (improve existing project)
"""

import io
import json
import logging
import os
import re
import textwrap
import uuid
import zipfile
from datetime import datetime
from pathlib import Path
from typing import Optional

logger = logging.getLogger(__name__)


# ─────────────────────────────────────────────────────────────────────────────
# Prompt engineering
# ─────────────────────────────────────────────────────────────────────────────

BASE_REQUIREMENTS = [
    "Use modern, attractive UI design with a clear visual hierarchy.",
    "Ensure fully responsive layout (mobile, tablet, desktop).",
    "Write clean, semantic HTML5 with accessibility attributes (alt, aria-*, role).",
    "Use CSS custom properties for theming.",
    "Import Google Fonts for typography.",
    "Include smooth CSS animations and micro-interactions.",
    "Modern ES6+ JavaScript.",
    "Meaningful placeholder content — never use Lorem Ipsum.",
    "Sticky navigation bar.",
    "Footer with copyright notice.",
    "SEO meta tags (title, description, Open Graph).",
]

TAILWIND_EXTRA = (
    "Use Tailwind CSS via CDN. Keep style.css minimal — "
    "only add styles that Tailwind utility classes cannot express."
)

COMPONENT_INSTRUCTIONS = {
    "navbar":  "Generate ONLY a responsive navigation bar component. Include HTML, CSS, and JS for the navbar.",
    "hero":    "Generate ONLY a hero section component. Include HTML, CSS, and JS for the hero.",
    "footer":  "Generate ONLY a footer component. Include HTML, CSS, and JS for the footer.",
    "contact": "Generate ONLY a contact form component. Include HTML, CSS, and JS for the contact form.",
    "react":   "Generate a Vite-based React application structure (App.jsx, index.html, package.json). Return main component in ===HTML=== section, CSS in ===CSS===, and App.jsx in ===JS===.",
}

SYSTEM_PROMPT = textwrap.dedent("""\
    You are an expert frontend web developer specialising in modern, production-quality websites.

    STRICT OUTPUT FORMAT — follow exactly:

    ===HTML===
    <!DOCTYPE html>
    ... (full index.html) ...
    ===CSS===
    /* style.css */
    ... (full CSS) ...
    ===JS===
    // script.js
    ... (full JavaScript) ...

    Rules:
    - No explanation outside delimiters.
    - No markdown backticks.
    - Each section must be complete and standalone.
    - HTML must link to style.css and script.js with relative paths.
    - Generate realistic, meaningful content — no Lorem Ipsum.
    - Include SEO meta tags, Open Graph tags.
""")

IMPROVE_SYSTEM_PROMPT = textwrap.dedent("""\
    You are an expert frontend web developer. You will receive existing HTML, CSS, and JS code
    along with an improvement instruction. Modify the code intelligently to fulfil the instruction
    while preserving the overall structure and content where possible.

    STRICT OUTPUT FORMAT:

    ===HTML===
    ... (full updated index.html) ...
    ===CSS===
    ... (full updated style.css) ...
    ===JS===
    ... (full updated script.js) ...

    Rules:
    - No explanation outside delimiters.
    - No markdown backticks.
    - Preserve existing content and structure unless the instruction requires changes.
    - Apply the improvement cleanly and professionally.
""")


def _build_user_prompt(raw_prompt: str, use_tailwind: bool = False, mode: str = "full") -> str:
    requirements = BASE_REQUIREMENTS.copy()
    if use_tailwind:
        requirements.append(TAILWIND_EXTRA)
    if mode in COMPONENT_INSTRUCTIONS:
        requirements.insert(0, COMPONENT_INSTRUCTIONS[mode])

    reqs_text = "\n".join(f"- {r}" for r in requirements)
    return (
        f"Website description:\n{raw_prompt}\n\n"
        f"Requirements (follow all):\n{reqs_text}"
    )


def _build_improve_prompt(html: str, css: str, js: str, instruction: str) -> str:
    return (
        f"EXISTING CODE:\n\n"
        f"===HTML===\n{html}\n\n===CSS===\n{css}\n\n===JS===\n{js}\n\n"
        f"IMPROVEMENT INSTRUCTION:\n{instruction}"
    )


# ─────────────────────────────────────────────────────────────────────────────
# Response parser
# ─────────────────────────────────────────────────────────────────────────────

_SECTION_RE = re.compile(
    r"===HTML===\s*(.*?)\s*===CSS===\s*(.*?)\s*===JS===\s*(.*)",
    re.DOTALL,
)


def _parse_ai_response(text: str) -> dict[str, str]:
    match = _SECTION_RE.search(text)
    if match:
        return {
            "html": match.group(1).strip(),
            "css":  match.group(2).strip(),
            "js":   match.group(3).strip(),
        }

    logger.warning("AI response did not match expected format — fallback parse.")

    def _extract(start_marker: str, end_marker: Optional[str], src: str) -> str:
        i = src.find(start_marker)
        if i == -1:
            return ""
        i += len(start_marker)
        if end_marker:
            j = src.find(end_marker, i)
            return src[i:j].strip() if j != -1 else src[i:].strip()
        return src[i:].strip()

    html = _extract("===HTML===", "===CSS===", text)
    css  = _extract("===CSS===",  "===JS===",  text)
    js   = _extract("===JS===",   None,        text)

    if not html:
        raise RuntimeError(
            "AI did not return output in the expected format. "
            "Please try again or rephrase your prompt."
        )

    return {"html": html, "css": css, "js": js}


# ─────────────────────────────────────────────────────────────────────────────
# AI provider adapters
# ─────────────────────────────────────────────────────────────────────────────

def _call_openai(api_key: str, system: str, user_message: str, max_tokens: int) -> str:
    try:
        from openai import OpenAI
    except ModuleNotFoundError as exc:
        raise RuntimeError("OpenAI SDK not installed. Run: pip install -r requirements.txt") from exc
    client = OpenAI(api_key=api_key)
    resp = client.chat.completions.create(
        model="gpt-4o",
        messages=[
            {"role": "system", "content": system},
            {"role": "user",   "content": user_message},
        ],
        max_tokens=max_tokens,
        temperature=0.7,
    )
    return resp.choices[0].message.content or ""


def _call_gemini(
    api_key: str,
    system: str,
    user_message: str,
    max_tokens: int,
    model_name: str,
) -> str:
    try:
        import google.generativeai as genai
    except ModuleNotFoundError as exc:
        raise RuntimeError("Google Generative AI SDK not installed. Run: pip install -r requirements.txt") from exc
    genai.configure(api_key=api_key)
    cfg = genai.types.GenerationConfig(max_output_tokens=max_tokens)

    def _normalize(name: str) -> str:
        return name.split("/", 1)[1] if name.startswith("models/") else name

    def _generate_with(name: str) -> str:
        model = genai.GenerativeModel(_normalize(name), system_instruction=system)
        resp = model.generate_content(user_message, generation_config=cfg)
        return resp.text or ""

    try:
        return _generate_with(model_name)
    except Exception as exc:
        # If model name is rejected, retry with the same supported default.
        msg = str(exc).lower()
        if "not found" in msg or "not supported" in msg or "404" in msg:
            return _generate_with("gemini-2.5-flash")
        raise


def _call_anthropic(api_key: str, system: str, user_message: str, max_tokens: int) -> str:
    try:
        import anthropic
    except ModuleNotFoundError as exc:
        raise RuntimeError("Anthropic SDK not installed. Run: pip install -r requirements.txt") from exc
    client = anthropic.Anthropic(api_key=api_key)
    message = client.messages.create(
        model="claude-sonnet-4-20250514",
        max_tokens=max_tokens,
        system=system,
        messages=[{"role": "user", "content": user_message}],
    )
    return message.content[0].text or ""


# ─────────────────────────────────────────────────────────────────────────────
# Helper file generators
# ─────────────────────────────────────────────────────────────────────────────

def _make_readme(prompt: str, project_id: str, provider: str) -> str:
    now = datetime.utcnow().strftime("%Y-%m-%d %H:%M UTC")
    return textwrap.dedent(f"""\
        ╔══════════════════════════════════════════╗
        ║         Prompt2Web AI – README           ║
        ╚══════════════════════════════════════════╝

        Project ID : {project_id}
        Generated  : {now}
        AI Provider: {provider}

        ── Original Prompt ─────────────────────────
        {prompt}

        ── Files ───────────────────────────────────
        index.html   Main HTML (open in browser)
        style.css    Stylesheet
        script.js    JavaScript
        metadata.json Project metadata
        README.txt   This file

        ── How to run ──────────────────────────────
        Open index.html in any modern browser.
        Local server:
          Python : python -m http.server 8080
          Node   : npx serve .

        ── Deploy ──────────────────────────────────
        Netlify / Vercel / GitHub Pages — free static hosting.

        Generated by Prompt2Web AI
    """)


def _make_metadata(
    project_id: str,
    prompt: str,
    provider: str,
    use_tailwind: bool,
    mode: str = "full",
) -> dict:
    return {
        "project_id":   project_id,
        "prompt":       prompt,
        "provider":     provider,
        "use_tailwind": use_tailwind,
        "mode":         mode,
        "generated_at": datetime.utcnow().isoformat() + "Z",
        "files":        ["index.html", "style.css", "script.js", "README.txt", "metadata.json"],
    }


# ─────────────────────────────────────────────────────────────────────────────
# Generator
# ─────────────────────────────────────────────────────────────────────────────

class WebsiteGenerator:

    def __init__(
        self,
        api_key: Optional[str],
        gemini_api_key: Optional[str],
        anthropic_api_key: Optional[str],
        provider: str,
        projects_dir: Path,
        max_tokens: int = 4096,
    ):
        self.api_key            = api_key
        self.gemini_api_key     = gemini_api_key
        self.anthropic_api_key  = anthropic_api_key
        self.provider           = provider.lower()
        self.projects_dir       = projects_dir
        self.max_tokens         = max_tokens
        self._validate_config()

    def _validate_config(self):
        checks = {
            "openai":    (self.api_key,           "OPENAI_API_KEY"),
            "gemini":    (self.gemini_api_key,     "GEMINI_API_KEY"),
            "anthropic": (self.anthropic_api_key,  "ANTHROPIC_API_KEY"),
        }
        if self.provider not in checks:
            raise ValueError(f"Unknown AI_PROVIDER: {self.provider!r}. Use openai | gemini | anthropic.")
        key, env_var = checks[self.provider]
        if not key:
            raise ValueError(f"{env_var} is not set. Add it to your .env file.")

    def _call_ai(self, system: str, user_message: str) -> str:
        try:
            if self.provider == "openai":
                return _call_openai(self.api_key, system, user_message, self.max_tokens)
            if self.provider == "gemini":
                model_name = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")
                return _call_gemini(
                    self.gemini_api_key,
                    system,
                    user_message,
                    self.max_tokens,
                    model_name,
                )
            return _call_anthropic(self.anthropic_api_key, system, user_message, self.max_tokens)
        except RuntimeError:
            raise
        except Exception as exc:
            msg = str(exc) or exc.__class__.__name__
            raise RuntimeError(f"{self.provider} request failed: {msg}") from exc

    def _write_zip(self, project_id: str, files: dict, metadata: dict, readme: str) -> Path:
        zip_path = self.projects_dir / f"{project_id}.zip"
        with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
            zf.writestr("index.html",    files["html"])
            zf.writestr("style.css",     files["css"])
            zf.writestr("script.js",     files["js"])
            zf.writestr("README.txt",    readme)
            zf.writestr("metadata.json", json.dumps(metadata, indent=2))
        return zip_path

    def generate(self, raw_prompt: str, use_tailwind: bool = False, mode: str = "full") -> dict:
        project_id   = str(uuid.uuid4())
        user_message = _build_user_prompt(raw_prompt, use_tailwind, mode)

        logger.info("Generating [%s] %s — project %s", self.provider, mode, project_id)

        raw = self._call_ai(SYSTEM_PROMPT, user_message)
        if not raw:
            raise RuntimeError("AI returned an empty response.")

        files    = _parse_ai_response(raw)
        metadata = _make_metadata(project_id, raw_prompt, self.provider, use_tailwind, mode)
        readme   = _make_readme(raw_prompt, project_id, self.provider)

        self._write_zip(project_id, files, metadata, readme)
        (self.projects_dir / f"{project_id}.json").write_text(json.dumps(metadata, indent=2))

        logger.info("Project %s created", project_id)
        return {"project_id": project_id, "metadata": metadata}

    def improve(
        self,
        html: str,
        css: str,
        js: str,
        instruction: str,
        original_project_id: str,
    ) -> dict:
        project_id   = str(uuid.uuid4())
        user_message = _build_improve_prompt(html, css, js, instruction)

        logger.info("Improving project %s → %s", original_project_id, project_id)

        raw = self._call_ai(IMPROVE_SYSTEM_PROMPT, user_message)
        if not raw:
            raise RuntimeError("AI returned an empty response.")

        files = _parse_ai_response(raw)
        metadata = _make_metadata(
            project_id,
            f"[Improved from {original_project_id[:8]}] {instruction}",
            self.provider,
            False,
            "improvement",
        )
        readme = _make_readme(instruction, project_id, self.provider)

        self._write_zip(project_id, files, metadata, readme)
        (self.projects_dir / f"{project_id}.json").write_text(json.dumps(metadata, indent=2))

        return {"project_id": project_id, "metadata": metadata}
