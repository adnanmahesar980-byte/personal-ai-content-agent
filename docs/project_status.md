# Project Status

## Product scope

The application is focused on VS Code workspace understanding and manual
LinkedIn publishing. Daily planning, tasks, achievements, reporting,
notifications, scheduling, and unrelated productivity workflows are no longer
part of the active application.

## Architecture

- `vscode-extension/`: trusted-workspace selection and explicit scan approval.
- `backend/app/services/workspace_analyzer.py`: bounded local structure,
  dependency, import, route, component, and Git metadata analysis.
- FastAPI routes: workspace selection, provider status, and LinkedIn post
  management.
- SQLite: workspace analysis metadata and post metadata.
- `data/linkedin_posts/`: editable Markdown copies of posts.
- `frontend/`: project analysis, generation consent, and manual post review.

## Privacy and data

AI calls require a per-generation consent confirmation. The provider receives
only a compact project evidence summary and optional user-confirmed context;
source bodies and absolute workspace paths are not sent. Existing SQLite
databases and backups are preserved. Historical tables remain in the database
for compatibility and are not exposed through active API routes.

## Verification

Run the instructions in [manual_verification.md](./manual_verification.md).
