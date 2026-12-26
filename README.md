# Personal AI LinkedIn Content Agent

A local FastAPI dashboard and VS Code extension that analyze a selected software
workspace and turn evidenced engineering progress into editable LinkedIn drafts.
Publishing remains manual.

## Scope

- Automatically analyze currently open trusted VS Code workspaces while the
  extension host is running. The extension checks for new progress immediately
  and then every 60 seconds.
- Inspect bounded project file structure, dependency manifests, Python imports
  and route declarations, frontend component names, and recent Git subjects and
  changed paths.
- Exclude environment files, credentials, key material, secret-named paths,
  dependency folders, generated outputs, symlinks, and oversized files.
- Establish a Git baseline on the first scan, then automatically create up to
  three drafts per day for new meaningful commits, such as features,
  integrations, architecture, reliability, performance, documentation, or
  automation improvements.
- Send only compact project and selected-commit metadata to the configured AI
  provider for automatic drafts. No per-draft approval prompt is shown.
  Drafts are concise, professional, and written in English; unsupported
  challenges and next steps are omitted.
- Save each post as a Markdown file under
  `data\linkedin_posts\<project-name>\LinkedIn post\post_<YYYY-MM-DD>_<feature>_<id>.md`.
- Generate a detailed local project report in the dashboard and save it as
  `data\project_report.md`. The report includes the root README when available,
  detected features, frontend, backend/API, technologies, setup, and tests.
- Let you inspect, edit, regenerate, copy, download, and manually mark posts.
- Never publish or upload posts automatically; you review and publish them.
- Disable automatic drafts with the VS Code setting
  `personalAiLinkedInAgent.autoDraftsEnabled` if you want to pause monitoring.

There is no task management, daily planning, achievement tracking, daily
reporting, notification, scheduling, employee monitoring, or automatic LinkedIn
publishing.

## Setup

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

Open `http://127.0.0.1:8000`. The database initialization command applies
versioned migrations. The new migration adds the focused workspace-analysis
and post metadata; it does not delete existing database tables, records, or
backups.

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
extension begins local monitoring automatically; no scan or draft approval
prompts are shown in automatic mode. The first scan establishes the Git
baseline and does not draft older commits. Each later meaningful commit can
produce one draft, up to three per day; remaining candidates stay queued.
The backend and AI provider must be running/configured. The
**Personal AI LinkedIn Agent: Analyze Current Workspace** command remains
available for a manual scan, with its confirmation and per-draft consent flow.

## Privacy and AI use

Workspace scanning is local. The agent reads selected source files only to
extract Python imports/routes and JavaScript/TypeScript component names; it
keeps structured names and metadata, not source bodies. Git subjects are
redacted for common credentials, and sensitive changed paths are excluded.

Automatic mode sends the project summary, detected technologies, architecture
metadata, and the selected redacted commit subject and changed relative paths
to the configured provider without a per-draft prompt. It does not send source
file bodies, `.env` contents, secrets, or absolute workspace paths. Turn off
`personalAiLinkedInAgent.autoDraftsEnabled` to stop automatic scans and AI
requests. Manual scans retain their explicit approval flow.
Posts are never sent to LinkedIn by the app.

## Local reports and Markdown posts

Each post is saved in its own file beneath
`data\linkedin_posts\<project-name>\LinkedIn post`. Filenames include the date,
feature-specific title, and unique post ID. Files are excluded from Git by
default because they may contain personal content. Editing a post updates its
Markdown file; deleting a post removes that post's file. Existing Markdown
files stay at their current paths.

The project report is regenerated for the selected workspace when you select
**Generate report**. It replaces the single local file `data\project_report.md`.
The report can include the project's root `README.md`; it is not sent to the AI
provider.

## Tests

```powershell
python -m pytest backend\tests -v
```
