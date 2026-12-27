# Personal AI LinkedIn Content Agent

A local FastAPI dashboard and VS Code extension that analyze a selected software
workspace and turn evidenced engineering progress into editable LinkedIn drafts.
Publishing remains manual.

See [the workflow and architecture guide](docs/project_workflow_architecture.md)
for the component map, end-to-end workflow, dashboard walkthrough, and front-end
improvement suggestions.

## Scope

- Automatically analyze currently open trusted VS Code workspaces while the
  extension host is running. Git `HEAD` and `logs/HEAD` file watchers trigger a
  debounced analysis; workspace trust/folder events and the manual command are
  also supported. No periodic polling is used.
- Inspect bounded project file structure, dependency manifests, Python imports
  and route declarations, frontend component names, and recent Git subjects and
  changed paths with lightweight insertion/deletion statistics.
- Exclude environment files, credentials, key material, secret-named paths,
  dependency folders, generated outputs, symlinks, and oversized files.
- Establish a Git baseline on the first scan, then create one standard
  evidence-based AI draft per local calendar day. A second draft is allowed
  only after explicit user approval with a non-empty reason; a third is
  rejected. Pending commits remain queued.
- Send only compact project and selected-commit metadata to the configured AI
  provider for automatic drafts. No per-draft approval prompt is shown.
  Drafts are concise, professional, and written in English; unsupported
  challenges and next steps are omitted.
- Save each post as a Markdown file under
  `data\linkedin_posts\<project-name>\LinkedIn post\post_<YYYY-MM-DD>_<feature>_<id>.md`.
- Let you inspect, edit, regenerate, copy, download, and manually mark posts.
- Never publish or upload posts automatically; you review and publish them.
- Disable automatic drafts with the VS Code setting
  `personalAiLinkedInAgent.autoDraftsEnabled` if you want to pause monitoring.

There is no task management, daily planning, achievement tracking, daily
reporting, notification, scheduling, employee monitoring, or automatic LinkedIn
publishing.

## Setup

Use Python 3.11 or newer. The backend uses the standard-library `tomllib`
module, which is not available in earlier Python versions.

```powershell
python -m venv venv
.\venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
```

Edit `.env` to configure `AI_API_BASE_URL`, `AI_API_KEY`, and `AI_MODEL`.
`AI_API_KEY` stays in the local ignored `.env` file and is never returned by the
API or dashboard.

## Start the dashboard

Run these commands from the **project root** (`personal_ai_content_agent`),
not from the `vscode-extension` subfolder. If your terminal is currently in
`vscode-extension`, first run `cd ..`.

```powershell
$env:PYTHONPATH="backend"
python scripts\init_db.py
python scripts\run_dev.py
```

Alternatively, run the **Run Personal AI Content Agent** configuration in VS
Code with `Ctrl+F5`.

Open `http://127.0.0.1:8000`. The database initialization command applies versioned migrations. Migrations
add the workspace-analysis, post, and daily-draft-quota tables without deleting
existing database tables, records, or backups.

## Connect VS Code

In a separate terminal, install and compile the extension dependencies:

```powershell
cd vscode-extension
npm install
npm run compile
cd ..
```

Choose **Run LinkedIn Agent Extension** in VS Code's Run and Debug selector and
press `F5`. In the Extension Development Host, open a trusted project. The
extension watches the workspace Git `HEAD` files and analyzes changes after a
short debounce; it does not poll every 60 seconds. The first scan establishes a
baseline and does not draft older commits. One standard AI draft can be created
per day; pending candidates stay queued after that. A second requires a reason
and explicit approval in the dashboard or manual VS Code command. The backend
and AI provider must be running/configured. The extension status bar shows
backend availability and today's draft count.

## Privacy and AI use

Workspace scanning is local. The agent reads selected source files only to
extract Python imports/routes and JavaScript/TypeScript component names; it
keeps structured names and metadata, not source bodies. Git subjects are
redacted for common credentials, and sensitive changed paths are excluded.

Automatic mode sends the project summary, detected technologies, architecture
metadata, and the selected redacted commit subject, changed relative paths, and
diff statistics to the configured provider without a per-draft prompt. It does
not send source file bodies, `.env` contents, secrets, or absolute workspace
paths. A second daily draft requires explicit approval and a reason. Turn off
`personalAiLinkedInAgent.autoDraftsEnabled` to stop automatic scans and AI
requests. Manual scans retain their explicit approval flow.
Posts are never sent to LinkedIn by the app.

## LinkedIn post drafts

Each post is saved in its own file beneath
`data\linkedin_posts\<project-name>\LinkedIn post`. Filenames include the date,
feature-specific title, and unique post ID. Files are excluded from Git by
default because they may contain personal content. Editing a post updates its
Markdown file; deleting a post removes that post's file. Existing Markdown
files stay at their current paths.

## Tests

```powershell
python -m pytest backend\tests -v
```
