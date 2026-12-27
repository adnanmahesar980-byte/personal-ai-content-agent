# Personal AI Content Agent: Workflow and Architecture Guide

**Prepared:** December 26, 2026
**Project repository:** <https://github.com/adnanmahesar980-byte/personal-ai-content-agent>

## 1. What the project does

The Personal AI Content Agent is a local application that turns meaningful,
evidence-backed software development progress into editable LinkedIn post
drafts. Its two main entry points are a VS Code extension, which monitors
trusted open workspaces, and a local web dashboard, which presents project
analysis and lets the user review and manage drafts.

The application does **not** publish to LinkedIn. The user reviews, edits,
copies, and publishes each post manually. It is intentionally focused on this
workflow; task management, daily planning, notifications, and other social
platforms are outside the current scope.

## 2. Architecture at a glance

```mermaid
flowchart LR
    Dev[User working in VS Code] --> Ext[VS Code extension]
    Ext -->|Loopback HTTP JSON| API[FastAPI on this computer]
    API --> Analyzer[Workspace analyzer]
    Analyzer -->|Bounded metadata and Git evidence| Service[Workspace service]
    Service --> DB[(SQLite)]
    Ext -->|Generation request for a selected meaningful commit| Posts[LinkedIn post service]
    Posts --> Generator[AI post generator]
    Generator -->|Compact project and commit metadata| Provider[Configured AI provider]
    Provider --> Generator
    Posts --> DB
    Posts --> Markdown[Local Markdown post files]
    API -->|Serves static files and JSON APIs| UI[Vanilla HTML, CSS, JavaScript dashboard]
    UI -->|Fetch requests| API
    UI -->|Review, edit, copy, update status| Posts
    UI -. User publishes manually .-> LinkedIn[LinkedIn]
```

The API and dashboard run locally. The configured AI provider is the only
external service used for AI generation. LinkedIn is opened by the user's
explicit dashboard action; the application does not send or publish posts
there.

## 3. Main components

| Component | Technology and location | Responsibility |
| --- | --- | --- |
| VS Code extension | TypeScript, `vscode-extension/src/extension.ts` | Detects trusted open workspaces, asks the local API to analyze them, and generates automatic drafts from newly detected meaningful commits. Also provides a separate manual analysis command. |
| Front end | Vanilla HTML, CSS, and JavaScript under `frontend/` | Displays workspace analysis, drafts, and provider status. Sends same-origin HTTP requests to the FastAPI application. |
| API/application | Python, FastAPI, `backend/app/` | Serves the dashboard and JSON endpoints; validates requests and connects routes to services. |
| Workspace analyzer | `backend/app/services/workspace_analyzer.py` | Inspects bounded project structure, dependency manifests, selected source metadata, and recent Git commit metadata locally. |
| Workspace service/repository | `workspace_service.py` and `database/repositories/workspace_analyses.py` | Applies first-scan baseline behavior, identifies pending meaningful changes, stores the analysis, and manages the selected project. |
| Draft service/repository | `linkedin_post_service.py` and `database/repositories/linkedin_posts.py` | Validates draft requests, prevents duplicate drafts for a commit, persists draft content and evidence, updates status, and maintains local Markdown files. |
| AI generator | `backend/app/services/ai_post_generator.py` | Builds the provider request from structured evidence, applies writing instructions, validates the response, and returns a title and post body. |
| Persistence | SQLite and SQL migrations | Stores project/workspace analysis, LinkedIn draft metadata, and the daily automatic-draft quota. Source file bodies are not stored as workspace-analysis records. |
| Markdown storage | `backend/app/services/markdown_post_store.py` | Writes each draft beneath `data\linkedin_posts\<project>\LinkedIn post\`. |
| Local report generation | `WorkspaceService` | Backend-only optional report API retained for future use; report controls are not shown in the dashboard. |

### Application startup and configuration

`backend/app/main.py` creates the FastAPI application, registers API routes and
standard error handlers, and serves the `frontend/` directory at the site root.
The default server address is `127.0.0.1:8000`. The app uses `backend/app/config.py`
to load local environment configuration, including the AI provider URL, key,
model, database location, and post directory. The API settings response exposes
whether the provider is configured and its provider/model names, not the key.

Run `python scripts\init_db.py` to apply versioned SQLite migrations. The
migrations are designed to add the active workspace-analysis and LinkedIn-draft
storage while retaining older tables for compatibility.

## 4. End-to-end workflow

### A. Automatic VS Code monitoring

1. The extension activates after VS Code startup. Automatic monitoring is
   enabled by default through `personalAiLinkedInAgent.autoDraftsEnabled`.
2. Monitoring runs on activation and responds to `.git/HEAD` or
   `.git/logs/HEAD` watcher events with a short debounce. It also reacts to
   workspace-folder changes and when workspace trust is granted; there is no
   periodic polling loop.
3. Monitoring proceeds only if the workspace is trusted, the setting is
   enabled, and at least one folder is open. The extension uses the configured
   loopback API URL; the default is `http://127.0.0.1:8000`.
4. For each open folder, the extension sends its absolute path to the local
   `POST /api/workspaces/analyze` endpoint. That path is needed for local
   analysis and is stored locally; it is not included in the AI request.

### B. Local project and Git analysis

1. `WorkspaceAnalyzer` verifies that the path is absolute, exists, and is a
   directory.
2. It scans within limits (up to 400 source files, 1,200 visited directories,
   depth 12, and 512 KB per file). It skips dependency/build/cache folders,
   `data`, symlinks, environment files, and common key/credential/secret paths.
3. It reads dependency manifests and extracts selected metadata: languages,
   Python imports and route declarations, JavaScript/TypeScript component names,
   imports and route declarations, and dependency names. It does not retain
   complete source bodies in the analysis result.
4. For a workspace that is itself a Git repository, it reads up to 30 recent
   commit subjects, changed paths, and lightweight insertion/deletion
   statistics. It redacts common secret patterns and excludes sensitive paths
   from the changed-file evidence.
5. On the first analysis of a workspace, the service saves a baseline but does
   not queue old commits for drafts. Later analyses compare commit hashes with
   the previous saved analysis. A new commit is eligible only when its subject
   matches the current meaningful-progress rules and it has changed-file
   evidence.
6. The workspace analysis and pending changes are saved in SQLite. The most
   recently saved workspace analysis becomes active; the dashboard lets the
   user select among analyzed projects.

The meaningful-commit check is a heuristic based on commit-subject keywords
and changed paths. It is not a full semantic review of every code change.

### C. Automatic draft generation

1. The extension receives pending meaningful changes from the analysis API.
2. The backend reserves the daily quota in SQLite using the local calendar
   date. One standard draft is allowed each day. A second draft requires
   explicit approval with a non-empty reason; a third is rejected. Pending
   changes remain queued when the quota is used.
3. For each eligible change, the extension calls
   `POST /api/linkedin-posts/generate`. Automatic mode does not prompt for each
   draft. The `autoDraftsEnabled` setting defaults to enabled; turn it off in
   VS Code settings to stop automatic analysis and draft requests.
4. The post service verifies that the project is still active, the change is
   pending and meaningful, and a draft does not already exist for that commit.
5. The AI generator sends a structured request to the configured
   OpenAI-compatible chat-completions endpoint. The payload contains the
   project summary, detected technologies and architecture metadata, plus the
   selected redacted commit subject and changed relative paths. It does not
   include source bodies, `.env` contents, secrets, or the absolute workspace
   path. Redacted diff statistics are included as compact evidence.
6. The generator validates the provider response and requires a non-empty
   English title and post body. It rejects invalid, empty, oversized, or
   wrong-script responses rather than saving them as successful drafts.
7. The post service stores draft metadata and evidence in SQLite, writes the
   Markdown file locally, and removes that commit from the pending queue.
   The extension reports successful local draft creation in VS Code.

An AI provider must be configured and reachable for generation. A meaningful
commit does not guarantee a draft: provider errors or insufficient evidence can
prevent draft creation and are surfaced by the application.

### D. Manual VS Code analysis

The **Personal AI LinkedIn Agent: Analyze Current Workspace** command is a
separate workflow. It asks the user to select a folder when more than one is
open, requests approval before scanning, displays detected changes, and asks
for explicit approval before sending evidence for draft generation. This manual
confirmation flow is distinct from the automatic mode.

### E. Dashboard review workflow

1. The dashboard requests the health status, analyzed workspaces, saved posts,
   and AI-provider configuration from the local API.
2. The user can choose an analyzed project and inspect its detected metadata.
3. For a pending meaningful change, **Generate Post** asks the backend to
   create an AI draft. **Write a Post Manually** opens a form where the user
   writes and saves their own draft without using AI.
4. The user can edit a saved draft, regenerate eligible AI drafts with
   confirmation, copy a post and open LinkedIn, save a post for later, mark it
   as manually posted, or delete it.
5. Marking a post as posted records the user's confirmation locally; the app
   does not verify publication with LinkedIn.

Project-report endpoints remain available in the backend, but the dashboard
does not link to or present them. They are separate from LinkedIn post
generation.

## 5. How the components communicate

The VS Code extension and browser dashboard both communicate with FastAPI over
HTTP on the local machine. The browser uses same-origin `fetch()` requests;
the extension sends JSON requests to the loopback API. FastAPI routes call
services, services call repositories/generators/file stores, and repositories
use SQLite transactions.

| Endpoint | Caller and purpose |
| --- | --- |
| `GET /api/health` | Dashboard checks whether the local backend is running. |
| `GET /api/settings/ai-provider` | Dashboard displays provider/model configuration state without exposing the API key. |
| `POST /api/workspaces/analyze` | Extension asks the backend to analyze a local workspace. |
| `GET /api/workspaces` and `GET /api/workspaces/active` | Dashboard loads analyzed projects and the selected project. |
| `PUT /api/workspaces/{project_id}/activate` | Dashboard changes the selected project. |
| `POST /api/workspaces/report` and `GET /api/workspaces/report/markdown` | Backend-only report endpoints retained for future use; not linked from the dashboard. |
| `GET /api/linkedin-posts` | Dashboard loads saved drafts. |
| `POST /api/linkedin-posts` | Dashboard saves a user-authored post from the manual-writing form. |
| `POST /api/linkedin-posts/generate` | Extension requests an evidence-based draft. |
| `PATCH /api/linkedin-posts/{post_id}` | Dashboard saves title/content edits. |
| `POST /api/linkedin-posts/{post_id}/regenerate` | Dashboard requests regeneration after user confirmation. |
| `PUT /api/linkedin-posts/{post_id}/status` | Dashboard changes draft/saved-for-later/posted status. |
| `GET /api/linkedin-posts/{post_id}/markdown` and `DELETE /api/linkedin-posts/{post_id}` | Dashboard opens or deletes the associated Markdown post. |

## 6. Front-end walkthrough

The frontend is a small, framework-free single-page dashboard. FastAPI serves
`frontend/index.html`, `frontend/css/styles.css`, and native JavaScript modules
under `frontend/js/` (`app.js` and the shared `api.js`). There is no independent
frontend development server or frontend framework.

| Dashboard area | Current purpose |
| --- | --- |
| Header and context bar | Shows the application name, backend availability, selected project, and workspace-analysis state. The context bar stays visible while navigating. |
| Section navigation | Switches between overview, project details, drafts, and settings views using the URL hash. |
| Project overview | Shows the selected project, saved-draft count, recent non-trivial commit milestone count, detected-technology count, a local-data note, and an incomplete-setup checklist. |
| Project details | Renders the project summary, warnings, technology chips, architecture counts, files/modules/components, API routes, and recent Git evidence. |
| LinkedIn drafts | Generates AI drafts from eligible project changes and lets users write manually; supports title/body editing, character count, a live LinkedIn preview, collapsible Git evidence, copy/open LinkedIn, Markdown access, status changes, and deletion. |
| Settings and privacy | Shows provider configuration state, where to configure VS Code monitoring, local Markdown paths, and the manual-publishing boundary. Provider settings are read-only in the dashboard. |

The JavaScript loads API data with `fetch`, updates the page using DOM APIs, and
uses `textContent` for dynamic content. It handles request errors in the
dashboard status area and shows confirmation prompts for actions that change or
regenerate posts. The CSS provides a restrained blue/neutral visual palette,
cards, badges, chips, visible keyboard focus, responsive layouts for narrow
screens, and reduced-motion handling.

### Why vanilla HTML, CSS, and JavaScript fit this project

- The interface is a local dashboard with a limited number of views and no
  complex client-side routing requirement.
- The browser can call the same-origin FastAPI API directly, so a separate
  frontend runtime/build system is unnecessary.
- The stack stays aligned with the project's stated no-framework requirement
  and is easier to run locally.
- Semantic HTML, CSS, and ordinary JavaScript keep the initial setup small and
  make the UI understandable without introducing a framework-specific layer.

The current frontend is intentionally compact. It is not a public multi-user
web application and does not include authentication or a cloud deployment
workflow.

## 7. Front-end improvement suggestions

These are recommendations for future work, not claims that the features
already exist. The existing framework-free approach can be retained.

### Remaining improvements

- Add a brief visual progression such as **Workspace analyzed → Evidence
  detected → Draft saved → Human review → Manual publishing**.

### Priority 1: Settings and demo readiness

- Add a safe provider connection test and an explicit settings-editing flow
  without returning API keys. Provider configuration currently remains in the
  local `.env`.
- Add a one-click sample workspace and editable sample drafts for demonstration.

### Priority 2: Accessibility and visual consistency

- Verify text/background contrast against WCAG 2.2, especially muted text,
  badges, and secondary buttons.
- Test the entire flow using only a keyboard and a screen reader; preserve
  visible focus, meaningful labels, heading order, and clear announcements for
  asynchronous updates.
- Keep motion subtle and honor the existing reduced-motion preference.
- Define a small documented set of spacing, typography, color, and status
  tokens before adding more visual variations.

### Priority 3: Keep frontend code maintainable

- Continue splitting the current API-helper and dashboard modules into
  focused view and draft-action modules while keeping the no-framework
  requirement.
- Add focused browser-level checks for the highest-risk user paths: API
  unavailable, no workspace selected, editing a draft, and confirming a
  manually posted status.
- Use screenshots in portfolio documentation only after removing private
  workspace paths, post text, and other personal data.

## 8. Suggested design and accessibility references

- [Material Design 3](https://m3.material.io/): visual-system guidance for
  hierarchy, color, components, and interaction patterns.
- [W3C Web Content Accessibility Guidelines (WCAG) 2.2](https://www.w3.org/TR/WCAG22/):
  accessibility criteria and testable requirements.
- [MDN: HTML accessibility](https://developer.mozilla.org/en-US/docs/Learn_web_development/Core/Accessibility/HTML):
  semantic structure, accessible controls, and browser fundamentals.
- [web.dev: Learn Responsive Design](https://web.dev/learn/design/):
  responsive-layout principles and practical guidance.
- [MDN: Fetch API](https://developer.mozilla.org/en-US/docs/Web/API/Fetch_API):
  browser-side HTTP request behavior used by the dashboard.

Use these as references, not as instructions to add a frontend framework or
copy another product's visual design.

## 9. Run the application locally

From the project root in PowerShell, install backend dependencies and configure
the local provider as described in `README.md`. Do not share `.env` contents.
Then run:

```powershell
$env:PYTHONPATH="backend"
python scripts\init_db.py
python scripts\run_dev.py
```

Open `http://127.0.0.1:8000` for the dashboard. In a separate terminal, compile
and run the VS Code extension:

```powershell
Set-Location "vscode-extension"
npm install
npm run compile
```

In VS Code, choose **Run LinkedIn Agent Extension** and press `F5`. In the
Extension Development Host, open a trusted workspace. The backend and AI
provider must be available for automatic drafts.

To run backend tests from the project root:

```powershell
.\venv\Scripts\python.exe -m pytest backend\tests -v
```

## 10. Verification and known limits

- The repository contains backend tests for API behavior, database migrations,
  health/static-file serving, workspace analysis, and LinkedIn draft handling.
- The project owner previously shared a run reporting **27 passed** with one
  Starlette/AnyIO deprecation warning. That run preceded the later automatic
  monitoring changes, so it does not verify the current extension workflow.
- No new test run, extension compilation, or Extension Development Host
  end-to-end test was performed while preparing this guide. Treat automatic
  draft generation as requiring verification on the current checkout.
- Before relying on automatic generation, verify the first-scan baseline, a
  new meaningful commit, the one-standard/one-reasoned-extra daily limit, the
  opt-out setting, and the manual command's confirmation flow using
  `docs\manual_verification.md`.

## 11. Project boundaries and data flow summary

- Workspace scanning and persistence occur locally.
- The local backend receives the absolute workspace path to inspect the folder;
  that path is not sent to the AI provider.
- Automatic AI requests contain compact structured project and commit metadata,
  not source-file bodies or `.env` contents.
- SQLite stores workspace-analysis metadata, pending changes, and post
  metadata/evidence. Markdown draft files are stored under the local `data\`
  folder. Backend-only report endpoints are retained but are not part of the
  dashboard workflow.
- The configured AI provider receives the evidence used to generate a draft.
  Automatic mode is enabled by default and does not show a prompt per draft;
  turn off its VS Code setting to stop automatic analysis and AI requests. The
  separate manual command uses explicit prompts.
- The user retains control of edits and final LinkedIn publication. No
  automatic LinkedIn posting, email, SMS, or background cloud synchronization
  is part of the current application.
