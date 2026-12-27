# Project Status

## Product scope

The application is focused on understanding VS Code workspaces and preparing
LinkedIn drafts for manual publishing. It watches trusted, open workspaces for
Git HEAD changes and creates one standard local AI draft per day. A second
requires explicit approval and a reason; SQLite rejects further drafts for
that day. The dashboard focuses on project details, draft creation/review, and
settings. Project-report endpoints remain in the backend but are not exposed
in the dashboard.

## Architecture

- `vscode-extension/`: trusted-workspace Git watchers, status bar, automatic
  draft generation, and a manual approval flow.
- `backend/app/services/workspace_analyzer.py`: bounded local structure,
  dependency, import, route, component, and Git metadata analysis.
- FastAPI routes: workspace selection, provider status, and LinkedIn post
  management.
- SQLite: workspace analysis metadata, post metadata, and daily draft quota.
- `data/linkedin_posts/`: editable Markdown copies of posts.
- `data/reports/`: backend-only Markdown project reports; no dashboard controls.
- `frontend/`: project analysis, automatic draft status, and manual post review.

## Privacy and data

Automatic drafts send compact project and selected-commit metadata, including
diff statistics, to the configured AI provider without per-draft prompts; this
behavior can be disabled in VS Code settings. Source bodies, `.env` contents,
secrets, and absolute workspace paths are not sent. Drafts remain local and
publishing is manual. Existing SQLite databases and backups are preserved.
Historical tables remain in the database for compatibility and are not exposed
through active API routes.

## Verification

The backend test suite passes (29 tests), the VS Code extension compiles, and
the frontend JavaScript syntax checks pass. The local health endpoint and
dashboard assets were also verified. Run the remaining manual steps in
[manual_verification.md](./manual_verification.md), including extension-host
and real AI-provider checks.

## Remaining work

- Provider settings are currently read-only in the dashboard; configure the
  provider in the local `.env`. A provider connection-test action is not yet
  implemented.
- The dashboard uses a native ES module for shared API requests, but its view
  rendering is not yet split into separate overview, draft, and settings
  modules.
- A one-click demo workspace and sample drafts are not implemented.
- The optional outbound webhook is not implemented. No webhook or LinkedIn
  publishing is performed by the application.
- Browser-based end-to-end checks and extension-host workflow checks remain.
- A real AI-provider generation has not been exercised in this environment.
