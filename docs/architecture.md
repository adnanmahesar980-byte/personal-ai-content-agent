# Architecture

```text
VS Code extension
  └─ trusted-workspace prompt
      └─ local FastAPI workspace analysis endpoint
          ├─ bounded local project and Git metadata analysis
          ├─ SQLite workspace/project metadata
          └─ dashboard
              └─ per-request AI consent
                  └─ configurable OpenAI-compatible provider
                      └─ SQLite post metadata + Markdown post file
```

The analyzer runs on the user's computer. It does not save source file bodies.
Only the explicit generation request sends the project's compact analyzed
metadata and optional user-confirmed context to the provider. The extension
does not publish to LinkedIn; the dashboard supports manual review and posting.

The schema migrations are additive. Previously created productivity tables and
records are retained for compatibility and user-data preservation, but their
features are not wired into active app routes or UI.
