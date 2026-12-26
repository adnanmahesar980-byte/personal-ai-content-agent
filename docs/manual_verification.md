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

## Connect a workspace

1. Install and compile the extension as shown in the README.
2. Start **Run LinkedIn Agent Extension** with `F5`.
3. In the Extension Development Host, open a trusted project.
4. Run **Personal AI LinkedIn Agent: Analyze Current Workspace**.
5. Review the confirmation prompt and approve the local scan.
6. Confirm the dashboard shows the selected project, languages, detected
   modules/routes, and Git commit subjects/changed paths.

Check that environment files, key files, dependency folders, and symlinks are
not listed. The source scanner does not retain source bodies.

## Generate and review a post

1. Configure an OpenAI-compatible provider in `.env`.
2. Confirm the first approved scan establishes a Git baseline and does not
   offer old commits for drafts.
3. Add a new Git commit whose subject and changed files describe a meaningful
   feature, integration, architecture, reliability, performance, documentation,
   or automation improvement. Rescan from VS Code.
4. Confirm the extension offers a draft only for that new meaningful work.
   Dismiss the prompt and confirm no post is created.
5. Select one or more changes, review the AI-sharing disclosure, and approve.
   Confirm each selection produces its own English draft. Confirm no draft is
   created if consent is declined.
6. Leave one candidate unselected, rescan, and confirm it remains available.
   Confirm a generic commit such as `updates` or `wip` does not offer a draft.
7. Confirm the Markdown file is saved separately at
   `data\linkedin_posts\<project-name>\LinkedIn post\post_<date>_<feature>_<id>.md`.
8. Open the draft, edit and save it, and confirm the Markdown file updates.
9. Test copy/open, regenerate, save-for-later, delete, and manual posted
    status. Confirm nothing is automatically published or uploaded to LinkedIn.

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
