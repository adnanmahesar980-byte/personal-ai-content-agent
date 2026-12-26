# Project Status

## Product scope

The application is focused on VS Code workspace understanding and manual
LinkedIn publishing. It automatically monitors trusted, open workspaces for
new meaningful Git commits and creates up to three local drafts per day.
Daily planning, tasks, achievements, reporting, notifications, scheduling, and
unrelated productivity workflows are not part of the active application.

## Architecture

- `vscode-extension/`: trusted-workspace monitoring and automatic draft
  generation, with an optional manual approval flow.
- `backend/app/services/workspace_analyzer.py`: bounded local structure,
  dependency, import, route, component, and Git metadata analysis.
- FastAPI routes: workspace selection, provider status, and LinkedIn post
  management.
- SQLite: workspace analysis metadata and post metadata.
- `data/linkedin_posts/`: editable Markdown copies of posts.
- `frontend/`: project analysis, automatic draft status, and manual post review.

## Privacy and data

Automatic drafts send compact project and selected-commit metadata to the
configured AI provider without per-draft prompts; this behavior can be
disabled in VS Code settings. Source bodies, `.env` contents, secrets, and
absolute workspace paths are not sent. Drafts remain local and publishing is
manual. Existing SQLite databases and backups are preserved. Historical tables
remain in the database for compatibility and are not exposed through active API
routes.

## Verification

Run the instructions in [manual_verification.md](./manual_verification.md).
