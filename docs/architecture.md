# Architecture

```text
VS Code extension
  └─ trusted open workspaces (automatic 60-second polling)
      └─ local FastAPI workspace analysis endpoint
          ├─ bounded local project and Git metadata analysis
          ├─ SQLite workspace/project metadata and pending changes
          └─ up to three automatic drafts per day
              └─ compact evidence sent to configured AI provider
                  └─ SQLite post metadata + Markdown post file
                      └─ local dashboard for review and manual publishing
```

The analyzer runs on the user's computer. It does not save source file bodies.
Automatic generation sends the project summary, detected technologies,
architecture metadata, and a selected redacted commit subject and relative
changed paths to the configured provider, without a per-draft prompt. It does
not send source bodies, `.env` contents, secrets, or absolute workspace paths.
Automatic monitoring can be disabled with
`personalAiLinkedInAgent.autoDraftsEnabled`. The extension never publishes to
LinkedIn; users review and publish drafts manually.

The schema migrations are additive. Previously created productivity tables and
records are retained for compatibility and user-data preservation, but their
features are not wired into active app routes or UI.
