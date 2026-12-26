# Manual Verification

Use these checks after applying database migrations and configuring the VS Code
extension. Run the app commands yourself in the integrated terminal.

## Start the backend

```powershell
$env:PYTHONPATH="backend"
python scripts\init_db.py
python scripts\run_dev.py
```

Open `http://127.0.0.1:8000`. Confirm the health indicator is online and the
AI provider configuration state is accurate. Do not paste `.env` contents into
issue reports or chat.

## Verify automatic monitoring

1. Install and compile the extension as shown in the README.
2. Start **Run LinkedIn Agent Extension** with `F5`.
3. In the Extension Development Host, open a trusted project.
4. Confirm the extension begins monitoring without an approval prompt. The
   first scan establishes a baseline and does not draft existing commits.
5. Confirm the dashboard shows the analyzed project, detected modules/routes,
   and Git commit subjects/changed paths.

Check that environment files, key files, dependency folders, and symlinks are
not listed. The source scanner does not retain source bodies.

## Verify automatic draft generation

1. Configure an OpenAI-compatible provider in `.env`.
2. Make a new Git commit whose subject and changed files describe a meaningful
   feature, integration, architecture, reliability, performance, documentation,
   or automation improvement.
3. Wait up to 60 seconds. Confirm one English draft is created without a
   prompt and saved as a Markdown file at
   `data\linkedin_posts\<project-name>\LinkedIn post\post_<date>_<feature>_<id>.md`.
4. Confirm a generic commit such as `updates` or `wip` does not create a draft.
5. Confirm no more than three automatic drafts are created per day; additional
   candidates remain queued for a later day.
6. Confirm provider requests contain no source bodies, `.env` contents, secrets,
   or absolute workspace paths. Drafts remain local and are never published.
7. In VS Code settings, turn off
   `personalAiLinkedInAgent.autoDraftsEnabled` and confirm automatic monitoring
   stops.
8. Run **Personal AI LinkedIn Agent: Analyze Current Workspace** to verify the
   manual scan still asks for approval. Review, edit, copy/open, regenerate,
   save-for-later, delete, and mark a post manually; confirm none is published
   automatically.

## Project report

1. Select **Generate report** for the active project.
2. Confirm the dashboard shows project purpose, scope/features, frontend,
   backend/API, technologies, setup/run instructions, tests, and source-file
   inventory.
3. Download the Markdown report and confirm it is saved as
   `data\project_report.md`. Generating a report for another project replaces
   this single report file.

## Focused tests

```powershell
python -m pytest backend\tests -v
```
