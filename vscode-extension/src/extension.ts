import * as vscode from "vscode";
import * as path from "path";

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
  diff_stats?: {
    files_changed: number;
    insertions: number;
    deletions: number;
  };
}

interface GeneratedPost {
  title: string;
  markdown_absolute_path: string;
}

interface AutomaticDraftUsage {
  local_date: string;
  drafts_used: number;
  standard_draft_used: boolean;
  extra_draft_used: boolean;
  extra_approval_available: boolean;
  standard_daily_limit: number;
  daily_maximum_with_approval: number;
}

const AUTOMATIC_ERROR_NOTICE_INTERVAL_MS = 5 * 60_000;
const AUTOMATIC_MONITOR_DEBOUNCE_MS = 500;

let automaticMonitorInProgress = false;
let automaticOutput: vscode.OutputChannel | undefined;
let statusBarItem: vscode.StatusBarItem | undefined;
let automaticMonitorTimer: ReturnType<typeof setTimeout> | undefined;
let gitWatcherDisposables: vscode.Disposable | undefined;
const lastAutomaticErrorNotices = new Map<string, number>();

export function activate(context: vscode.ExtensionContext): void {
  automaticOutput = vscode.window.createOutputChannel(
    "Personal AI Content Agent",
  );
  context.subscriptions.push(automaticOutput);
  statusBarItem = vscode.window.createStatusBarItem(
    vscode.StatusBarAlignment.Left,
    100,
  );
  statusBarItem.text = "$(sync~spin) LinkedIn Agent";
  statusBarItem.tooltip = "Checking the local Personal AI Content Agent API";
  statusBarItem.command = "personalAiLinkedInAgent.refreshStatus";
  statusBarItem.show();
  context.subscriptions.push(statusBarItem);

  const command = vscode.commands.registerCommand(
    "personalAiLinkedInAgent.analyzeWorkspace",
    analyzeCurrentWorkspace,
  );
  context.subscriptions.push(command);
  const refreshStatus = vscode.commands.registerCommand(
    "personalAiLinkedInAgent.refreshStatus",
    () => refreshStatusBar(),
  );
  context.subscriptions.push(refreshStatus);

  context.subscriptions.push(
    vscode.workspace.onDidChangeWorkspaceFolders(() => {
      updateGitWatchers(context);
      scheduleAutomaticMonitoring(context);
    }),
  );
  context.subscriptions.push(
    vscode.workspace.onDidGrantWorkspaceTrust(() => {
      updateGitWatchers(context);
      scheduleAutomaticMonitoring(context);
    }),
  );
  context.subscriptions.push({
    dispose: () => {
      if (automaticMonitorTimer) {
        clearTimeout(automaticMonitorTimer);
      }
      gitWatcherDisposables?.dispose();
    },
  });
  updateGitWatchers(context);
  void refreshStatusBar();
  void runAutomaticMonitoring(context);
}

export function deactivate(): void {}

class LocalAPIError extends Error {
  constructor(
    message: string,
    readonly code?: string,
  ) {
    super(message);
  }
}

function asRecord(value: unknown): Record<string, unknown> | undefined {
  return value && typeof value === "object" && !Array.isArray(value)
    ? (value as Record<string, unknown>)
    : undefined;
}

async function requestLocalApi<T>(
  apiUrl: URL,
  route: string,
  options?: RequestInit,
): Promise<T> {
  const response = await fetch(
    `${apiUrl.toString().replace(/\/+$/, "")}${route}`,
    options,
  );
  let payload: unknown;
  try {
    payload = await response.json();
  } catch {
    if (!response.ok) {
      throw new LocalAPIError(`Local agent returned HTTP ${response.status}`);
    }
    throw new LocalAPIError("The local agent returned invalid JSON");
  }

  if (!response.ok) {
    const error = asRecord(asRecord(payload)?.error);
    throw new LocalAPIError(
      typeof error?.message === "string"
        ? error.message
        : `Local agent returned HTTP ${response.status}`,
      typeof error?.code === "string" ? error.code : undefined,
    );
  }
  if (!asRecord(payload)) {
    throw new LocalAPIError("The local agent returned an invalid response");
  }
  return payload as T;
}

async function refreshStatusBar(): Promise<void> {
  if (!statusBarItem) {
    return;
  }
  try {
    const apiUrl = getLocalApiUrl();
    const health = await requestLocalApi<{ status: string }>(
      apiUrl,
      "/api/health",
    );
    try {
      const usage = await getAutomaticDraftUsage(apiUrl);
      const autoDraftsEnabled = vscode.workspace
        .getConfiguration("personalAiLinkedInAgent")
        .get<boolean>("autoDraftsEnabled", true);
      statusBarItem.text = autoDraftsEnabled
        ? `$(check) LinkedIn Agent ${usage.drafts_used}/${usage.daily_maximum_with_approval}`
        : `$(circle-slash) LinkedIn Agent ${usage.drafts_used}/${usage.daily_maximum_with_approval}`;
      statusBarItem.tooltip =
        `${health.status}: local API online. ` +
        `${usage.drafts_used} draft(s) used today; the second requires a reason. ` +
        (autoDraftsEnabled
          ? "Automatic monitoring is enabled. Click to refresh."
          : "Automatic monitoring is disabled. Click to refresh.");
    } catch (error) {
      statusBarItem.text = "$(check) LinkedIn Agent · quota unavailable";
      statusBarItem.tooltip =
        `Local API is online, but draft usage could not be loaded: ${describeError(error)}`;
    }
  } catch {
    statusBarItem.text = "$(error) LinkedIn Agent · offline";
    statusBarItem.tooltip =
      "The local FastAPI service is unavailable. Click to retry.";
  }
}

function describeError(error: unknown): string {
  return error instanceof Error ? error.message : "Unexpected local agent error";
}

function updateGitWatchers(
  context: vscode.ExtensionContext,
): void {
  if (gitWatcherDisposables) {
    gitWatcherDisposables.dispose();
    const previousIndex = context.subscriptions.indexOf(gitWatcherDisposables);
    if (previousIndex >= 0) {
      context.subscriptions.splice(previousIndex, 1);
    }
  }
  gitWatcherDisposables = undefined;
  if (!vscode.workspace.isTrusted) {
    return;
  }

  const disposables: vscode.Disposable[] = [];
  for (const folder of vscode.workspace.workspaceFolders ?? []) {
    for (const pattern of [".git/HEAD", ".git/logs/HEAD"]) {
      const watcher = vscode.workspace.createFileSystemWatcher(
        new vscode.RelativePattern(folder, pattern),
      );
      disposables.push(
        watcher,
        watcher.onDidCreate(() => scheduleAutomaticMonitoring(context)),
        watcher.onDidChange(() => scheduleAutomaticMonitoring(context)),
        watcher.onDidDelete(() => scheduleAutomaticMonitoring(context)),
      );
    }
  }
  gitWatcherDisposables = vscode.Disposable.from(...disposables);
  context.subscriptions.push(gitWatcherDisposables);
}

function scheduleAutomaticMonitoring(
  context: vscode.ExtensionContext,
): void {
  if (automaticMonitorTimer) {
    clearTimeout(automaticMonitorTimer);
  }
  automaticMonitorTimer = setTimeout(() => {
    automaticMonitorTimer = undefined;
    void runAutomaticMonitoring(context);
  }, AUTOMATIC_MONITOR_DEBOUNCE_MS);
}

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
  const payload = await requestLocalApi<WorkspaceAnalysis>(
    apiUrl,
    "/api/workspaces/analyze",
    {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ workspace_path: folder.uri.fsPath }),
    },
  );
  if (
    !payload.analysis ||
    !Array.isArray(payload.analysis.technologies) ||
    !Array.isArray(payload.pending_meaningful_changes)
  ) {
    throw new Error("The local agent returned an invalid workspace response");
  }
  return payload;
}

async function getAutomaticDraftUsage(apiUrl: URL): Promise<AutomaticDraftUsage> {
  const usage = await requestLocalApi<AutomaticDraftUsage>(
    apiUrl,
    "/api/linkedin-posts/automatic-usage",
  );
  if (
    typeof usage.local_date !== "string" ||
    typeof usage.drafts_used !== "number" ||
    typeof usage.extra_approval_available !== "boolean"
  ) {
    throw new Error("The local agent returned invalid daily draft usage");
  }
  return usage;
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

  for (const selection of selections) {
    try {
      const usage = await getAutomaticDraftUsage(apiUrl);
      if (usage.drafts_used >= usage.daily_maximum_with_approval) {
        void vscode.window.showWarningMessage(
          "Today's two-draft maximum has been reached. The remaining commit stays pending.",
        );
        return;
      }
      const forceApprove = usage.drafts_used >= usage.standard_daily_limit;
      let approvalReason = "";
      if (forceApprove) {
        const reason = await vscode.window.showInputBox({
          prompt: "Give a reason to approve today's second AI-generated draft",
          placeHolder: "For example, a time-sensitive release milestone",
          ignoreFocusOut: true,
          validateInput: (value) =>
            value.trim() ? undefined : "A reason is required for a second draft.",
        });
        if (!reason?.trim()) {
          return;
        }
        approvalReason = reason.trim();
      }
      const approval = await vscode.window.showWarningMessage(
        `Send the selected redacted commit metadata to your configured AI provider and save a local English draft? Source file contents and the absolute workspace path are not sent. ${
          forceApprove
            ? `This is today's second draft. Approval reason: ${approvalReason}`
            : "This uses today's standard draft allowance."
        } Nothing will be published.`,
        { modal: true },
        forceApprove ? "Approve Second Draft" : "Approve and Generate Draft",
      );
      if (
        approval !==
        (forceApprove ? "Approve Second Draft" : "Approve and Generate Draft")
      ) {
        continue;
      }
      const payload = await generateDraftForChange(
        apiUrl,
        workspaceProjectId,
        selection.change,
        forceApprove,
        approvalReason,
      );
      await refreshStatusBar();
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
  forceApprove = false,
  approvalReason = "",
): Promise<GeneratedPost> {
  const payload = await requestLocalApi<GeneratedPost>(
    apiUrl,
    "/api/linkedin-posts/generate",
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
        force_approve: forceApprove,
        approval_reason: approvalReason,
      }),
    },
  );
  if (typeof payload.markdown_absolute_path !== "string") {
    throw new Error("The local agent returned an invalid LinkedIn draft response");
  }
  return payload;
}

async function runAutomaticMonitoring(
  context: vscode.ExtensionContext,
): Promise<void> {
  if (automaticMonitorInProgress) {
    return;
  }
  if (!vscode.workspace.isTrusted) {
    if (statusBarItem) {
      statusBarItem.text = "$(shield) LinkedIn Agent · trust workspace";
      statusBarItem.tooltip =
        "Trust this workspace to enable local metadata analysis.";
    }
    return;
  }

  automaticMonitorInProgress = true;
  try {
    const apiUrl = getLocalApiUrl();
    await refreshStatusBar();
    const configuration = vscode.workspace.getConfiguration(
      "personalAiLinkedInAgent",
    );
    if (!configuration.get<boolean>("autoDraftsEnabled", true)) {
      return;
    }
    const folders = vscode.workspace.workspaceFolders ?? [];
    for (const folder of folders) {
      try {
        await analyzeAndDraftAutomatically(apiUrl, folder);
      } catch (error) {
        await refreshStatusBar();
        reportAutomaticFailure(folder.name, error);
      }
    }
  } catch (error) {
    await refreshStatusBar();
    reportAutomaticFailure("workspace monitor", error);
  } finally {
    automaticMonitorInProgress = false;
  }
}

async function analyzeAndDraftAutomatically(
  apiUrl: URL,
  folder: vscode.WorkspaceFolder,
): Promise<void> {
  const workspace = await requestWorkspaceAnalysis(apiUrl, folder);
  const changes = workspace.pending_meaningful_changes ?? [];
  if (changes.length === 0) {
    return;
  }

  for (const change of changes) {
    const usage = await getAutomaticDraftUsage(apiUrl);
    if (usage.drafts_used >= usage.standard_daily_limit) {
      automaticOutput?.appendLine(
        `Today's standard draft allowance is used; remaining changes for "${folder.name}" are queued for explicit approval or a later day.`,
      );
      return;
    }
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
    await refreshStatusBar();
    return;
  }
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
