import * as vscode from "vscode";

interface WorkspaceAnalysis {
  project_name: string;
  project_id: number;
  analysis: {
    technologies: string[];
    files_analyzed: number;
  };
  pending_meaningful_changes?: MeaningfulChange[];
}

interface MeaningfulChange {
  commit_hash: string;
  subject: string;
  changed_files: string[];
}

interface GeneratedPost {
  title: string;
  markdown_absolute_path: string;
}

interface DailyDraftUsage {
  date: string;
  count: number;
}

const AUTOMATIC_DRAFT_LIMIT = 3;
const AUTOMATIC_DRAFT_USAGE_KEY = "automaticDraftUsage";
const AUTOMATIC_MONITOR_INTERVAL_MS = 60_000;
const AUTOMATIC_ERROR_NOTICE_INTERVAL_MS = 5 * 60_000;

let automaticMonitorInProgress = false;
let automaticOutput: vscode.OutputChannel | undefined;
const lastAutomaticErrorNotices = new Map<string, number>();

export function activate(context: vscode.ExtensionContext): void {
  automaticOutput = vscode.window.createOutputChannel(
    "Personal AI Content Agent",
  );
  context.subscriptions.push(automaticOutput);

  const command = vscode.commands.registerCommand(
    "personalAiLinkedInAgent.analyzeWorkspace",
    analyzeCurrentWorkspace,
  );
  context.subscriptions.push(command);

  context.subscriptions.push(
    vscode.workspace.onDidChangeWorkspaceFolders(() =>
      void runAutomaticMonitoring(context),
    ),
  );
  context.subscriptions.push(
    vscode.workspace.onDidGrantWorkspaceTrust(() =>
      void runAutomaticMonitoring(context),
    ),
  );
  const monitor = setInterval(
    () => void runAutomaticMonitoring(context),
    AUTOMATIC_MONITOR_INTERVAL_MS,
  );
  context.subscriptions.push({ dispose: () => clearInterval(monitor) });
  void runAutomaticMonitoring(context);
}

export function deactivate(): void {}

async function analyzeCurrentWorkspace(): Promise<void> {
  if (!vscode.workspace.isTrusted) {
    void vscode.window.showWarningMessage(
      "Trust this VS Code workspace before analyzing it.",
    );
    return;
  }

  const folders = vscode.workspace.workspaceFolders ?? [];
  if (folders.length === 0) {
    void vscode.window.showWarningMessage(
      "Open a project folder in VS Code before analyzing it.",
    );
    return;
  }

  const selectedFolder =
    folders.length === 1
      ? folders[0]
      : await vscode.window.showQuickPick(
          folders.map((folder) => ({
            label: folder.name,
            description: folder.uri.fsPath,
            folder,
          })),
          { placeHolder: "Select the workspace to analyze" },
        );
  if (!selectedFolder) {
    return;
  }
  const folder = "folder" in selectedFolder ? selectedFolder.folder : selectedFolder;
  const confirmation = await vscode.window.showWarningMessage(
    `Allow the local agent to analyze bounded project metadata and recent Git changes in "${folder.name}"? It will only offer a LinkedIn draft when a new meaningful commit is detected. No AI provider is contacted unless you separately approve a specific draft.`,
    { modal: true },
    "Analyze Workspace",
  );
  if (confirmation !== "Analyze Workspace") {
    return;
  }

  await analyzeFolder(folder);
}

async function analyzeFolder(folder: vscode.WorkspaceFolder): Promise<void> {
  try {
    const localApiUrl = getLocalApiUrl();
    const payload = await requestWorkspaceAnalysis(localApiUrl, folder);
    const technologyList =
      payload.analysis.technologies.join(", ") || "No technologies detected";
    void vscode.window.showInformationMessage(
      `Analyzed ${payload.project_name}: ${payload.analysis.files_analyzed} source files; ${technologyList}.`,
    );
    await offerMeaningfulChangeDrafts(
      localApiUrl,
      folder,
      payload.project_id,
      payload.pending_meaningful_changes ?? [],
    );
  } catch (error) {
    const message =
      error instanceof Error ? error.message : "Workspace analysis failed.";
    void vscode.window.showErrorMessage(
      `Could not contact the local agent. Start its FastAPI server and try again. ${message}`,
    );
  }
}

function getLocalApiUrl(): URL {
  const configuration = vscode.workspace.getConfiguration(
    "personalAiLinkedInAgent",
  );
  const apiUrl = configuration
    .get<string>("apiUrl", "http://127.0.0.1:8000")
    .replace(/\/+$/, "");
  const localApiUrl = new URL(apiUrl);
  if (
    localApiUrl.protocol !== "http:" ||
    !["127.0.0.1", "localhost", "::1", "[::1]"].includes(localApiUrl.hostname) ||
    localApiUrl.username ||
    localApiUrl.password
  ) {
    throw new Error("The agent API must use a loopback HTTP address.");
  }
  return localApiUrl;
}

async function requestWorkspaceAnalysis(
  apiUrl: URL,
  folder: vscode.WorkspaceFolder,
): Promise<WorkspaceAnalysis> {
  const response = await fetch(
    `${apiUrl.toString().replace(/\/+$/, "")}/api/workspaces/analyze`,
    {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ workspace_path: folder.uri.fsPath }),
    },
  );
  const payload = (await response.json()) as
    | WorkspaceAnalysis
    | { error?: { message?: string } };
  if (!response.ok) {
    const message = "error" in payload ? payload.error?.message : undefined;
    throw new Error(message || `Local agent returned HTTP ${response.status}`);
  }
  if (!("analysis" in payload)) {
    throw new Error("The local agent returned an invalid workspace response");
  }
  return payload;
}

async function offerMeaningfulChangeDrafts(
  apiUrl: URL,
  folder: vscode.WorkspaceFolder,
  workspaceProjectId: number,
  changes: MeaningfulChange[],
): Promise<void> {
  if (changes.length === 0) {
    return;
  }

  const selections = await vscode.window.showQuickPick(
    changes.map((change) => ({
      label: change.subject,
      description: change.changed_files.slice(0, 3).join(", "),
      detail:
        change.changed_files.length > 3
          ? `${change.changed_files.length - 3} more changed files`
          : undefined,
      change,
    })),
    {
      canPickMany: true,
      placeHolder: "New meaningful progress detected. Select the changes to draft, or dismiss to skip",
      ignoreFocusOut: true,
    },
  );
  if (!selections?.length) {
    return;
  }

  const approval = await vscode.window.showWarningMessage(
    `Create ${selections.length} separate English draft${selections.length === 1 ? "" : "s"} for the selected meaningful changes? With your approval, each AI request receives the project summary, detected technologies, architecture metadata, and only its selected redacted commit subject and changed relative paths. Source file contents and the absolute workspace path are not sent. Drafts are saved locally for you to review; nothing is published.`,
    { modal: true },
    "Approve and Generate Draft",
  );
  if (approval !== "Approve and Generate Draft") {
    return;
  }

  for (const selection of selections) {
    try {
      const payload = await generateDraftForChange(
        apiUrl,
        workspaceProjectId,
        selection.change,
      );
      const markdownPath = vscode.Uri.file(payload.markdown_absolute_path);
      void vscode.window.showInformationMessage(
        `Draft created. Review and edit it at ${markdownPath.fsPath}; it has not been published.`,
        "Open Draft",
      ).then((action) => {
        if (action === "Open Draft") {
          void vscode.workspace.openTextDocument(markdownPath).then(
            (document) => vscode.window.showTextDocument(document),
            (error: unknown) => {
              const message =
                error instanceof Error ? error.message : "The Markdown file could not be opened";
              void vscode.window.showErrorMessage(message);
            },
          );
        }
      });
    } catch (error) {
      const message =
        error instanceof Error ? error.message : "LinkedIn draft generation failed";
      void vscode.window.showErrorMessage(
        `Could not create a local LinkedIn draft for "${folder.name}". ${message}`,
      );
    }
  }
}

async function generateDraftForChange(
  apiUrl: URL,
  projectId: number,
  change: MeaningfulChange,
): Promise<GeneratedPost> {
  const response = await fetch(
    `${apiUrl.toString().replace(/\/+$/, "")}/api/linkedin-posts/generate`,
    {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        category: "feature",
        output_language: "english",
        project_id: projectId,
        focus_commit_hash: change.commit_hash,
        ai_consent: true,
        user_context: "",
      }),
    },
  );
  const payload = (await response.json()) as
    | GeneratedPost
    | { error?: { message?: string } };
  if (!response.ok) {
    const message = "error" in payload ? payload.error?.message : undefined;
    throw new Error(message || `Local agent returned HTTP ${response.status}`);
  }
  if (!("markdown_absolute_path" in payload)) {
    throw new Error("The local agent returned an invalid LinkedIn draft response");
  }
  return payload;
}

async function runAutomaticMonitoring(
  context: vscode.ExtensionContext,
): Promise<void> {
  if (automaticMonitorInProgress || !vscode.workspace.isTrusted) {
    return;
  }
  const configuration = vscode.workspace.getConfiguration(
    "personalAiLinkedInAgent",
  );
  if (!configuration.get<boolean>("autoDraftsEnabled", true)) {
    return;
  }
  const folders = vscode.workspace.workspaceFolders ?? [];
  if (folders.length === 0) {
    return;
  }

  automaticMonitorInProgress = true;
  try {
    const apiUrl = getLocalApiUrl();
    for (const folder of folders) {
      try {
        await analyzeAndDraftAutomatically(context, apiUrl, folder);
      } catch (error) {
        reportAutomaticFailure(folder.name, error);
      }
    }
  } catch (error) {
    reportAutomaticFailure("workspace monitor", error);
  } finally {
    automaticMonitorInProgress = false;
  }
}

async function analyzeAndDraftAutomatically(
  context: vscode.ExtensionContext,
  apiUrl: URL,
  folder: vscode.WorkspaceFolder,
): Promise<void> {
  const workspace = await requestWorkspaceAnalysis(apiUrl, folder);
  const changes = workspace.pending_meaningful_changes ?? [];
  if (changes.length === 0) {
    return;
  }

  for (const change of changes) {
    const reservedDate = await reserveAutomaticDraftSlot(context);
    if (!reservedDate) {
      automaticOutput?.appendLine(
        `Daily automatic draft limit reached; remaining changes for "${folder.name}" are queued.`,
      );
      return;
    }
    try {
      const post = await generateDraftForChange(
        apiUrl,
        workspace.project_id,
        change,
      );
      automaticOutput?.appendLine(
        `Saved automatic draft "${post.title}" for "${folder.name}".`,
      );
      void vscode.window.showInformationMessage(
        `LinkedIn draft saved automatically: ${post.title}`,
      );
    } catch (error) {
      await releaseAutomaticDraftSlot(context, reservedDate);
      throw error;
    }
  }
}

async function reserveAutomaticDraftSlot(
  context: vscode.ExtensionContext,
): Promise<string | undefined> {
  const today = localDateKey();
  const current = context.globalState.get<DailyDraftUsage>(
    AUTOMATIC_DRAFT_USAGE_KEY,
  );
  const count = current?.date === today ? current.count : 0;
  if (count >= AUTOMATIC_DRAFT_LIMIT) {
    return undefined;
  }
  await context.globalState.update(AUTOMATIC_DRAFT_USAGE_KEY, {
    date: today,
    count: count + 1,
  } satisfies DailyDraftUsage);
  return today;
}

async function releaseAutomaticDraftSlot(
  context: vscode.ExtensionContext,
  reservedDate: string,
): Promise<void> {
  const current = context.globalState.get<DailyDraftUsage>(
    AUTOMATIC_DRAFT_USAGE_KEY,
  );
  if (current?.date === reservedDate && current.count > 0) {
    await context.globalState.update(AUTOMATIC_DRAFT_USAGE_KEY, {
      date: reservedDate,
      count: current.count - 1,
    } satisfies DailyDraftUsage);
  }
}

function localDateKey(): string {
  const now = new Date();
  const month = String(now.getMonth() + 1).padStart(2, "0");
  const day = String(now.getDate()).padStart(2, "0");
  return `${now.getFullYear()}-${month}-${day}`;
}

function reportAutomaticFailure(target: string, error: unknown): void {
  const message =
    error instanceof Error ? error.message : "Unexpected automatic draft error.";
  const key = `${target}:${message}`;
  const now = Date.now();
  const lastNotice = lastAutomaticErrorNotices.get(key) ?? 0;
  if (now - lastNotice < AUTOMATIC_ERROR_NOTICE_INTERVAL_MS) {
    return;
  }
  lastAutomaticErrorNotices.set(key, now);
  automaticOutput?.appendLine(
    `Automatic draft generation failed for "${target}": ${message}`,
  );
  void vscode.window.showErrorMessage(
    `Automatic LinkedIn draft generation failed for "${target}". ${message}`,
  );
}
