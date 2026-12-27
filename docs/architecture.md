# Architecture

```text
VS Code extension
  └─ trusted open workspaces (.git/HEAD and logs/HEAD watchers + debounce)
      └─ local FastAPI workspace analysis endpoint
          ├─ bounded local project and Git metadata analysis
          ├─ SQLite workspace/project metadata and pending changes
          └─ SQLite daily quota (one standard + one explicitly approved extra)
              └─ compact evidence sent to configured AI provider
                  └─ SQLite post metadata + Markdown post file
                      └─ local dashboard for review and manual publishing
```

The analyzer runs on the user's computer. It does not save source file bodies.
Automatic generation sends the project summary, detected technologies,
architecture metadata, and a selected redacted commit subject, relative changed
paths, and diff statistics to the configured provider, without a per-draft
prompt. It does not send source bodies, `.env` contents, secrets, or absolute
workspace paths. The first daily draft uses the standard quota. A second
requires explicit approval and a reason; the SQLite quota rejects additional
drafts.
Automatic monitoring can be disabled with
`personalAiLinkedInAgent.autoDraftsEnabled`. The extension never publishes to
LinkedIn; users review and publish drafts manually.

The project-report API and storage remain available in the backend for future
use, but report controls are intentionally not shown in the dashboard.

The schema migrations are additive. Previously created productivity tables and
records are retained for compatibility and user-data preservation, but their
features are not wired into active app routes or UI.
