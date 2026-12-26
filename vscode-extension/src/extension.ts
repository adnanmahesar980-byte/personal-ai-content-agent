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
  markdown_path: string;
  markdown_absolute_path: string;
}

let promptInProgress = false;

export function activate(context: vscode.ExtensionContext): void {
  const command = vscode.commands.registerCommand(
    "personalAiLinkedInAgent.analyzeWorkspace",
    analyzeCurrentWorkspace,
  );
  context.subscriptions.push(command);

  context.subscriptions.push(
    vscode.workspace.onDidChangeWorkspaceFolders((event) => {
      if (event.added.length > 0) {
        void promptForWorkspaceApproval();
      }
    }),
  );
  context.subscriptions.push(
    vscode.workspace.onDidGrantWorkspaceTrust(() => {
      void promptForWorkspaceApproval();
    }),
  );
  void promptForWorkspaceApproval();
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
  const configuration = vscode.workspace.getConfiguration(
    "personalAiLinkedInAgent",
  );
  const apiUrl = configuration.get<string>(
    "apiUrl",
    "http://127.0.0.1:8000",
  ).replace(/\/+$/, "");
  try {
    const localApiUrl = new URL(apiUrl);
    if (
      localApiUrl.protocol !== "http:" ||
      !["127.0.0.1", "localhost", "::1", "[::1]"].includes(localApiUrl.hostname) ||
      localApiUrl.username ||
      localApiUrl.password
    ) {
      throw new Error("The agent API must use a loopback HTTP address.");
    }
    const response = await fetch(`${localApiUrl.toString().replace(/\/+$/, "")}/api/workspaces/analyze`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ workspace_path: folder.uri.fsPath }),
    });
    const payload = (await response.json()) as
      | WorkspaceAnalysis
      | { error?: { message?: string } };
    if (!response.ok) {
      const message =
        "error" in payload ? payload.error?.message : undefined;
      throw new Error(message || `Local agent returned HTTP ${response.status}`);
    }
    if (!("analysis" in payload)) {
      throw new Error("The local agent returned an invalid workspace response");
    }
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
      error instanceof Error ? error.message : "Workspace analysis failed";
    void vscode.window.showErrorMessage(
      `Could not contact the local agent. Start its FastAPI server and try again. ${message}`,
    );
  }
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
      const response = await fetch(
        `${apiUrl.toString().replace(/\/+$/, "")}/api/linkedin-posts/generate`,
        {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            category: "feature",
            output_language: "english",
            project_id: workspaceProjectId,
            focus_commit_hash: selection.change.commit_hash,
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

async function promptForWorkspaceApproval(): Promise<void> {
  if (promptInProgress) {
    return;
  }
  const folders = vscode.workspace.workspaceFolders ?? [];
  if (!vscode.workspace.isTrusted || folders.length === 0) {
    return;
  }
  promptInProgress = true;
  try {
    let folder: vscode.WorkspaceFolder | undefined = folders[0];
    if (folders.length > 1) {
      const selection = await vscode.window.showQuickPick(
        folders.map((workspaceFolder) => ({
          label: workspaceFolder.name,
          description: workspaceFolder.uri.fsPath,
          folder: workspaceFolder,
        })),
        { placeHolder: "Choose which workspace to analyze" },
      );
      folder = selection?.folder;
    }
    if (!folder) {
      return;
    }
    const selection = await vscode.window.showInformationMessage(
      `Analyze bounded metadata and recent Git changes for "${folder.name}" locally? The extension only offers a draft for new meaningful progress, and asks for separate AI-provider consent before creating one.`,
      "Analyze Workspace",
    );
    if (selection === "Analyze Workspace") {
      await analyzeFolder(folder);
    }
  } finally {
    promptInProgress = false;
  }
}
