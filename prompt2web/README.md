# Prompt2Web AI 🌐⚡

> **Turn a sentence into a full website.** A production-grade Flask backend that
> accepts natural language prompts and returns complete, editable, deployable
> HTML/CSS/JS projects — powered by GPT-4o, Google Gemini, or Anthropic Claude.

---

## ✨ Features

| Feature | Detail |
|---|---|
| 🤖 AI Providers | OpenAI GPT-4o · Google Gemini 1.5 Pro · Anthropic Claude Sonnet |
| 📦 Output | `index.html` + `style.css` + `script.js` + README + metadata in a ZIP |
| 🎨 Design | Modern UI, responsive layout, Google Fonts, CSS animations, SEO meta tags |
| 🎚️ Tailwind Toggle | Optional Tailwind CSS generation |
| 🧩 Component Modes | Full Site · Navbar · Hero · Footer · Contact Form · React App |
| 🖥️ Live Preview | Iframe with Mobile / Tablet / Desktop toggle |
| ✏️ Code Editor | Split-pane CodeMirror editor with syntax highlighting + live preview |
| 🔄 AI Iteration | "Improve Website" — describe changes, AI regenerates while preserving structure |
| 🚀 One-Click Deploy | Netlify & Vercel API integration |
| 📋 Dashboard | Project grid with search, filter, preview, edit, download, delete |
| 🔒 Security | Prompt sanitisation, injection detection, safe file IDs |
| ⚡ Cache | In-memory TTL cache deduplicates repeated prompts |
| 🏥 Health Check | `GET /health` |

---

## 🗂️ Project Structure

```
prompt2web/
├── app.py                      # Flask app factory + error handlers
├── routes/
│   ├── main.py                 # Page routes (HTML views)
│   ├── generate.py             # /api/generate, /api/improve, /api/download
│   ├── projects.py             # /api/projects CRUD
│   ├── editor.py               # /api/editor/<id>/save
│   └── deploy.py               # /api/deploy (Netlify + Vercel)
├── services/
│   └── generator.py            # AI pipeline: prompt → AI → parse → ZIP
├── utils/
│   ├── validation.py           # Input validation + sanitisation
│   └── cache.py                # Thread-safe in-memory TTL cache
├── templates/
│   ├── index.html              # Landing page + generator
│   ├── dashboard.html          # Project management dashboard
│   ├── preview.html            # Live preview with device toggles + deploy
│   └── editor.html             # Split-pane CodeMirror editor
├── .env.example                # Config template
├── requirements.txt
└── generated_projects/         # Auto-created — ZIPs + metadata JSON files
```

---

## 🚀 Quick Start

### 1. Clone the project

```bash
git clone https://github.com/yourname/prompt2web.git
cd prompt2web
```

### 2. Create a virtual environment

```bash
python -m venv venv
source venv/bin/activate      # macOS/Linux
venv\Scripts\Activate.ps1     # Windows PowerShell
```

### 3. Install dependencies

```bash
pip install -r requirements.txt
```

### 4. Configure API keys

```bash
cp .env.example .env
```

Edit `.env` and add at minimum one AI key:

```dotenv
AI_PROVIDER=openai
OPENAI_API_KEY=sk-proj-...
```

### 5. Run the server

```bash
python app.py
```

Open **http://localhost:5000** — you'll see the generation form.

### 6. Production with Gunicorn

```bash
gunicorn -w 4 -b 0.0.0.0:5000 "app:app"
```

---

## 📡 API Reference

### `POST /api/generate`

```json
{
  "prompt":       "Dark portfolio for a frontend developer",
  "use_tailwind": false,
  "mode":         "full"
}
```

**Modes:** `full` · `navbar` · `hero` · `footer` · `contact` · `react`

**Response:**

```json
{
  "success":      true,
  "project_id":  "3fa85f64-...",
  "download_url": "/api/download/3fa85f64-...",
  "preview_url":  "/preview/3fa85f64-...",
  "editor_url":   "/editor/3fa85f64-...",
  "metadata":     { ... }
}
```

---

### `POST /api/improve`

```json
{ "project_id": "3fa85f64-...", "instruction": "Add dark mode and animations" }
```

Returns same shape as `/api/generate` with a new project_id.

---

### `GET /api/download/<project_id>`

Streams the ZIP file.

---

### `GET /api/projects`

Lists all projects (newest first).

---

### `GET /api/projects/<project_id>/code`

Returns `{ html, css, js }` strings from the ZIP.

---

### `DELETE /api/projects/<project_id>`

Deletes ZIP + metadata.

---

### `POST /api/editor/<project_id>/save`

```json
{ "html": "...", "css": "...", "js": "..." }
```

Rewrites the ZIP with updated code.

---

## New: AI Studio (Real-Time)

Open `/studio` for a chat-first workflow with streaming updates and live preview.

### `POST /api/chat/sessions`

Creates a chat session bound to a project.

```json
{ "project_id": "3fa85f64-...", "title": "Studio Session" }
```

### `GET /api/chat/sessions/<session_id>/messages`

Returns persisted chat history.

### `POST /api/chat/sessions/<session_id>/stream`

SSE endpoint for the agent workflow:

1. plan
2. token stream
3. incremental patches
4. preview payload

```json
{ "project_id": "3fa85f64-...", "message": "Make hero more premium", "component": "hero" }
```

### `POST /api/projects/<project_id>/patches`

Apply partial file patches without full regeneration.

```json
{
  "baseVersion": "sha256:...",
  "patches": [
    {
      "op": "replace_range",
      "file": "index.html",
      "startLine": 20,
      "endLine": 30,
      "content": "<section class=\"hero\">...</section>"
    }
  ]
}
```

### `POST /api/projects/<project_id>/components/<component>/edit`

Component-level AI editing (`navbar`, `hero`, `footer`, `contact`).

```json
{ "instruction": "Make CTA brighter and add social proof" }
```

---

### `POST /api/deploy`

```json
{ "project_id": "3fa85f64-...", "provider": "netlify" }
```

**Providers:** `netlify` · `vercel`  
Requires `NETLIFY_TOKEN` or `VERCEL_TOKEN` in `.env`.

---

## 🔧 Configuration

| Variable | Default | Description |
|---|---|---|
| `AI_PROVIDER` | `openai` | `openai` · `gemini` · `anthropic` |
| `OPENAI_API_KEY` | — | Required for OpenAI |
| `GEMINI_API_KEY` | — | Required for Gemini |
| `ANTHROPIC_API_KEY` | — | Required for Anthropic |
| `NETLIFY_TOKEN` | — | For one-click Netlify deploy |
| `VERCEL_TOKEN` | — | For one-click Vercel deploy |
| `MAX_TOKENS` | `4096` | Max AI response tokens |
| `PORT` | `5000` | HTTP port |
| `FLASK_DEBUG` | `false` | Enable Flask debug mode |
| `SECRET_KEY` | — | Flask session secret (change in prod!) |
| `PROJECTS_DIR` | `generated_projects` | Where ZIPs are stored |

---

## 🛠️ Switching AI Providers

Set `AI_PROVIDER` in `.env` to `openai`, `gemini`, or `anthropic` and add the
corresponding API key. No code changes needed — the app auto-routes.

---

## 📄 License

MIT © 2024 Prompt2Web AI
