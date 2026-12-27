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

## Verify the dashboard

1. Use each sidebar link and confirm it switches the visible view and updates
   the URL hash. Confirm the selected-project and local API context bar stays
   available while navigating.
   The dashboard should have Overview, Project details, LinkedIn drafts, and
   Settings only; project-report controls are not shown.
2. With setup incomplete, confirm the Overview checklist identifies the
   missing backend, provider, or analyzed-workspace step. Confirm it disappears
   when all three are ready.
3. Open LinkedIn Drafts, select **Write a Post Manually**, and confirm the
   post is saved locally without calling the AI provider.
4. Confirm a pending meaningful change has a **Generate Post** action and that
   using it creates a local AI draft for review, not a LinkedIn publication.
5. Edit an existing draft and confirm the preview and `X / 3,000` counter
   update while typing. Confirm longer content shows a `…see more` fold and
   the collapsible Git evidence contains only the relevant commit metadata.
6. Confirm the AI settings response and dashboard never display the raw API
   key.

## Verify automatic monitoring

1. Install and compile the extension as shown in the README.
2. Start **Run LinkedIn Agent Extension** with `F5`.
3. In the Extension Development Host, open a trusted project.
4. Confirm the status bar reports backend availability and today's draft
   count.
5. Confirm the first scan establishes a baseline and does not draft existing
   commits. Confirm no periodic 60-second polling is used.
6. Confirm the dashboard shows the analyzed project, detected modules/routes,
   Git commit subjects, changed paths, and diff statistics.

Check that environment files, key files, dependency folders, and symlinks are
not listed. The source scanner does not retain source bodies.

## Verify automatic draft generation

1. Configure an OpenAI-compatible provider in `.env`.
2. Make a new Git commit whose subject and changed files describe a meaningful
   feature, integration, architecture, reliability, performance, documentation,
   or automation improvement.
3. Confirm a Git watcher event triggers one English draft without a per-draft
   prompt and saves it as a Markdown file at
   `data\linkedin_posts\<project-name>\LinkedIn post\post_<date>_<feature>_<id>.md`.
4. Confirm a generic commit such as `updates` or `wip` does not create a draft.
5. Confirm one standard draft is allowed per local calendar day; remaining
   candidates stay pending.
6. Confirm a second draft is rejected without a reason, accepted with explicit
   approval and a reason, and a third draft is rejected.
7. Confirm provider requests contain no source bodies, `.env` contents, secrets,
   or absolute workspace paths. Drafts remain local and are never published.
8. In VS Code settings, turn off
   `personalAiLinkedInAgent.autoDraftsEnabled` and confirm automatic monitoring
   stops.
9. Run **Personal AI LinkedIn Agent: Analyze Current Workspace** to verify the
   manual scan still asks for approval and asks for a reason before a second
   daily draft. Review, edit, copy/open, regenerate, save-for-later, delete,
   and mark a post manually; confirm none is published automatically.

## Focused tests

```powershell
python -m pytest backend\tests -v
```
