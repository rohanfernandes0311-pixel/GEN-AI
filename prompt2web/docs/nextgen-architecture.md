# Prompt2Web AI Studio Architecture

## Runtime Flow

1. User opens `/studio` and selects a project.
2. Frontend creates a chat session.
3. User sends request to stream endpoint.
4. Backend agent runs:
   - plan
   - generate/refine
   - patch
   - preview payload
5. Frontend applies patch events and updates preview without page reload.

## Text Diagram

```text
Browser Studio UI
  |- Chat panel
  |- Project selector
  |- Live preview iframe
  v
Flask API
  |- /api/chat/sessions
  |- /api/chat/sessions/:id/stream (SSE)
  |- /api/projects/:id/patches
  |- /api/projects/:id/components/:component/edit
  v
Agent Workflow
  |- Project memory store
  |- Session store
  |- AI provider adapter
  |- Patch engine
  v
Generated project ZIP + metadata JSON
```

## Notes

- Existing `/api/generate` and `/api/improve` remain unchanged.
- New patch APIs enable partial updates and optimistic live preview.
- Project memory is persisted per project in `<project_id>.memory.json`.
