const healthStatus = document.querySelector("#health-status");
const appStatus = document.querySelector("#app-status");
const workspaceSelect = document.querySelector("#workspace-select");
const workspacePath = document.querySelector("#workspace-path");
const workspaceConnection = document.querySelector("#workspace-connection");
const postList = document.querySelector("#post-list");
const reportContent = document.querySelector("#project-report");
const generateReportButton = document.querySelector("#generate-report");
const downloadReportLink = document.querySelector("#download-report");
const outputLanguages = [
  ["english", "English"],
  ["hindi", "Hindi (Devanagari)"],
  ["urdu", "Urdu (Urdu script)"],
  ["roman_urdu", "Roman Urdu"],
];

class RequestError extends Error {
  constructor(message, status, code) {
    super(message);
    this.status = status;
    this.code = code;
  }
}

async function request(path, options = {}) {
  const headers = { ...options.headers };
  if (options.body) {
    headers["Content-Type"] = "application/json";
  }
  const response = await fetch(path, { ...options, headers });
  if (response.status === 204) {
    return null;
  }
  const payload = await response.json();
  if (!response.ok) {
    throw new RequestError(
      payload.error?.message || `Request failed (${response.status})`,
      response.status,
      payload.error?.code,
    );
  }
  return payload;
}

function showStatus(message) {
  appStatus.textContent = message;
}

function makeButton(text, className = "") {
  const button = document.createElement("button");
  button.type = "button";
  button.textContent = text;
  button.className = className;
  return button;
}

function makeEmpty(message) {
  const empty = document.createElement("p");
  empty.className = "muted";
  empty.textContent = message;
  return empty;
}

function renderWorkspaces(workspaces, activeWorkspace) {
  workspaceSelect.replaceChildren();
  generateReportButton.disabled = !activeWorkspace;
  if (workspaces.length === 0) {
    const option = document.createElement("option");
    option.value = "";
    option.textContent = "No analyzed projects";
    workspaceSelect.append(option);
    workspaceSelect.disabled = true;
    workspacePath.textContent =
      "Open a project in VS Code and run the agent extension's Analyze Current Workspace command.";
    workspaceConnection.textContent = "Waiting for VS Code";
    workspaceConnection.classList.remove("connected");
    return;
  }

  workspaceSelect.disabled = false;
  for (const workspace of workspaces) {
    const option = document.createElement("option");
    option.value = String(workspace.project_id);
    option.textContent = workspace.project_name;
    option.selected = activeWorkspace?.project_id === workspace.project_id;
    workspaceSelect.append(option);
  }
  if (activeWorkspace) {
    workspacePath.textContent = activeWorkspace.workspace_path;
    workspaceConnection.textContent = "Workspace analyzed";
    workspaceConnection.classList.add("connected");
  }
}

function renderAnalysis(workspace) {
  const summary = document.querySelector("#analysis-summary");
  const analysisWarnings = document.querySelector("#analysis-warnings");
  const technologyList = document.querySelector("#technology-list");
  const architectureSummary = document.querySelector("#architecture-summary");
  const moduleList = document.querySelector("#module-list");
  const routeList = document.querySelector("#api-route-list");
  const milestoneList = document.querySelector("#milestone-list");
  const analysisDate = document.querySelector("#analysis-date");
  const milestoneCount = document.querySelector("#milestone-count");
  const technologyCount = document.querySelector("#technology-count");

  technologyList.replaceChildren();
  architectureSummary.replaceChildren();
  moduleList.replaceChildren();
  routeList.replaceChildren();
  milestoneList.replaceChildren();

  if (!workspace) {
    summary.textContent =
      "Analyze a workspace from VS Code to see project structure and development evidence here.";
    analysisWarnings.hidden = true;
    analysisDate.textContent = "";
    milestoneCount.textContent = "0";
    technologyCount.textContent = "0";
    return;
  }

  const analysis = workspace.analysis;
  summary.textContent = analysis.summary;
  analysisWarnings.hidden = analysis.analysis_warnings.length === 0;
  analysisWarnings.textContent = analysis.analysis_warnings.join(" ");
  analysisDate.textContent =
    `Last analyzed ${new Date(workspace.analyzed_at).toLocaleString()}`;
  milestoneCount.textContent = String(analysis.milestones.length);
  technologyCount.textContent = String(analysis.technologies.length);

  for (const technology of analysis.technologies) {
    const chip = document.createElement("span");
    chip.className = "chip";
    chip.textContent = technology;
    technologyList.append(chip);
  }
  if (analysis.technologies.length === 0) {
    technologyList.append(makeEmpty("No technologies could be identified from safe project metadata."));
  }

  const architectureItems = [
    ["Source files analyzed", analysis.files_analyzed],
    ["Languages", Object.keys(analysis.architecture.languages).length],
    ["Python modules", analysis.architecture.python_modules.length],
    ["API route declarations", analysis.architecture.api_routes.length],
  ];
  for (const [label, value] of architectureItems) {
    const item = document.createElement("div");
    item.className = "architecture-item";
    const number = document.createElement("span");
    number.className = "architecture-value";
    number.textContent = String(value);
    const caption = document.createElement("span");
    caption.className = "architecture-label";
    caption.textContent = label;
    item.append(number, caption);
    architectureSummary.append(item);
  }

  const details = [
    ...analysis.architecture.top_level_folders.map((folder) => `Folder · ${folder}`),
    ...analysis.architecture.python_modules.map((module) => `Module · ${module}`),
    ...analysis.architecture.frontend_components.map(
      (component) => `Component · ${component}`,
    ),
    ...analysis.architecture.module_dependencies.map(
      (dependency) => `Imports · ${dependency}`,
    ),
    ...(analysis.source_files || []).map((path) => `File · ${path}`),
  ];
  appendList(moduleList, details, "No structure or components detected.");
  appendList(
    routeList,
    analysis.architecture.api_routes,
    "No API routes detected.",
  );
  appendList(
    milestoneList,
    analysis.recent_changes.map((change) => {
      const changedFiles = change.changed_files.length
        ? ` (${change.changed_files.join(", ")})`
        : "";
      return `${change.subject}${changedFiles}`;
    }),
    analysis.git_history_available
      ? "No meaningful Git commit subjects were detected."
      : "Git history is not available for this workspace yet.",
  );
}

function renderReport(report) {
  reportContent.replaceChildren();
  if (!report) {
    const empty = document.createElement("p");
    empty.className = "empty-state";
    empty.textContent = "Analyze a workspace, then generate its report.";
    reportContent.append(empty);
    downloadReportLink.hidden = true;
    return;
  }

  for (const section of report.sections) {
    const content = document.createElement("pre");
    content.className = "report-section-content";
    content.textContent = section.content || "No details detected.";
    if (section.title === "README.md (full text)") {
      const details = document.createElement("details");
      details.className = "report-section readme-section";
      const summary = document.createElement("summary");
      summary.className = "report-readme-summary";
      summary.textContent = section.title;
      details.append(summary, content);
      reportContent.append(details);
      continue;
    }

    const card = document.createElement("article");
    card.className = "report-section";
    const heading = document.createElement("h3");
    heading.textContent = section.title;
    card.append(heading, content);
    reportContent.append(card);
  }

  downloadReportLink.href = report.markdown_url;
  downloadReportLink.hidden = false;
  showStatus(`Report saved to ${report.report_path}.`);
}

function appendList(list, values, emptyMessage) {
  list.replaceChildren();
  if (values.length === 0) {
    const item = document.createElement("li");
    item.textContent = emptyMessage;
    item.className = "muted";
    list.append(item);
    return;
  }
  for (const value of values.slice(0, 80)) {
    const item = document.createElement("li");
    item.textContent = value;
    list.append(item);
  }
}

function makeField(labelText, control) {
  const label = document.createElement("label");
  label.textContent = labelText;
  label.append(control);
  return label;
}

function renderPosts(posts) {
  postList.replaceChildren();
  document.querySelector("#post-count").textContent = String(posts.length);
  if (posts.length === 0) {
    postList.append(makeEmpty("No posts yet. Analyze a project and generate a draft from its evidence."));
    return;
  }

  for (const post of posts) {
    const card = document.createElement("article");
    card.className = "post-card";
    const heading = document.createElement("h3");
    heading.textContent = post.title;
    const metadata = document.createElement("p");
    metadata.className = "post-meta";
    const language = outputLanguages.find(
      ([value]) => value === post.output_language,
    )?.[1];
    metadata.textContent =
      `${post.project_name} · ${post.category}${language ? ` · ${language}` : ""} · ${new Date(post.created_at).toLocaleDateString()} · ${post.status}`;
    const fileLocation = document.createElement("p");
    fileLocation.className = "file-location";
    fileLocation.textContent = `Markdown file: data\\${post.markdown_path.replace(/\//g, "\\")}`;

    const titleInput = document.createElement("input");
    titleInput.value = post.title;
    titleInput.maxLength = 160;
    titleInput.required = true;
    titleInput.dir = "auto";
    titleInput.setAttribute("aria-label", "Post title");
    const contentInput = document.createElement("textarea");
    contentInput.className = "post-content";
    contentInput.value = post.content;
    contentInput.maxLength = 3000;
    contentInput.required = true;
    contentInput.dir = "auto";
    contentInput.setAttribute("aria-label", "LinkedIn post content");
    const locked = post.status === "posted";
    titleInput.readOnly = locked;
    contentInput.readOnly = locked;

    const actions = document.createElement("div");
    actions.className = "record-actions";
    if (!locked) {
      const save = makeButton("Save changes");
      save.addEventListener("click", async () => {
        try {
          await request(`/api/linkedin-posts/${post.id}`, {
            method: "PATCH",
            body: JSON.stringify({
              title: titleInput.value,
              content: contentInput.value,
            }),
          });
          showStatus("Post and Markdown file saved.");
          await refreshData();
        } catch (error) {
          showStatus(error.message);
        }
      });
      actions.append(save);
      if (post.can_regenerate) {
        const regenerate = makeButton("Regenerate");
        regenerate.addEventListener("click", async () => {
          if (
            !window.confirm(
              "Regeneration sends this post's saved project evidence to your configured AI provider. Continue?",
            )
          ) {
            return;
          }
          try {
            await request(`/api/linkedin-posts/${post.id}/regenerate`, {
              method: "POST",
              body: JSON.stringify({
                ai_consent: true,
                output_language: "english",
                focus_commit_hash: post.focus_commit_hash,
              }),
            });
            showStatus("Post regenerated in the selected language and saved.");
            await refreshData();
          } catch (error) {
            showStatus(error.message);
          }
        });
        actions.append(regenerate);
      }
    }

    const copyAndOpen = makeButton("Copy and open LinkedIn", "secondary");
    copyAndOpen.addEventListener("click", async () => {
      const linkedinTab = window.open("https://www.linkedin.com/feed/", "_blank");
      if (linkedinTab) {
        linkedinTab.opener = null;
      }
      try {
        await navigator.clipboard.writeText(contentInput.value);
        showStatus("Post copied. Review it and publish manually on LinkedIn.");
      } catch (error) {
        showStatus("LinkedIn opened, but clipboard access failed. Copy the post text manually.");
      }
    });
    actions.append(copyAndOpen);

    const markdownLink = document.createElement("a");
    markdownLink.href = post.markdown_url;
    markdownLink.target = "_blank";
    markdownLink.rel = "noopener";
    markdownLink.textContent = "Open Markdown file";
    actions.append(markdownLink);

    if (!locked) {
      const saveLater = makeButton(
        post.status === "saved_for_later" ? "Return to draft" : "Save for later",
        "secondary",
      );
      saveLater.addEventListener("click", async () => {
        const status =
          post.status === "saved_for_later" ? "draft" : "saved_for_later";
        try {
          await request(`/api/linkedin-posts/${post.id}/status`, {
            method: "PUT",
            body: JSON.stringify({ status }),
          });
          await refreshData();
          showStatus("Post status and Markdown file updated.");
        } catch (error) {
          showStatus(error.message);
        }
      });
      const markPosted = makeButton("I posted this", "secondary");
      markPosted.addEventListener("click", async () => {
        if (!window.confirm("Confirm that you manually published this post on LinkedIn?")) {
          return;
        }
        try {
          await request(`/api/linkedin-posts/${post.id}/status`, {
            method: "PUT",
            body: JSON.stringify({ status: "posted" }),
          });
          showStatus("Marked as posted locally. LinkedIn publication was not verified.");
          await refreshData();
        } catch (error) {
          showStatus(error.message);
        }
      });
      actions.append(saveLater, markPosted);
    }

    const remove = makeButton("Delete", "danger");
    remove.addEventListener("click", async () => {
      if (!window.confirm("Delete this post and its Markdown file?")) {
        return;
      }
      try {
        await request(`/api/linkedin-posts/${post.id}`, { method: "DELETE" });
        showStatus("Post and Markdown file deleted.");
        await refreshData();
      } catch (error) {
        showStatus(error.message);
      }
    });
    actions.append(remove);
    card.append(
      heading,
      metadata,
      fileLocation,
      makeField("Title", titleInput),
      makeField("Post", contentInput),
      actions,
    );
    postList.append(card);
  }
}

async function refreshHealth() {
  try {
    const health = await request("/api/health");
    healthStatus.textContent = `Online · ${health.environment}`;
    healthStatus.classList.add("online");
    healthStatus.classList.remove("offline");
  } catch (error) {
    healthStatus.textContent = "Offline · Start the backend";
    healthStatus.classList.add("offline");
    healthStatus.classList.remove("online");
  }
}

async function refreshData() {
  try {
    const [workspaces, posts, settings] = await Promise.all([
      request("/api/workspaces"),
      request("/api/linkedin-posts"),
      request("/api/settings/ai-provider"),
    ]);
    let activeWorkspace = null;
    try {
      activeWorkspace = await request("/api/workspaces/active");
    } catch (error) {
      if (error.code !== "workspace_not_analyzed") {
        throw error;
      }
    }
    renderWorkspaces(workspaces, activeWorkspace);
    renderAnalysis(activeWorkspace);
    renderPosts(posts);
    document.querySelector("#ai-provider-status").textContent = settings.configured
      ? `${settings.provider} · ${settings.model} · Configured`
      : `${settings.provider} · Not configured. Set the provider URL, key, and model in .env.`;
  } catch (error) {
    showStatus(error.message);
  }
}

workspaceSelect.addEventListener("change", async () => {
  if (!workspaceSelect.value) {
    return;
  }
  try {
    await request(`/api/workspaces/${workspaceSelect.value}/activate`, {
      method: "PUT",
    });
    showStatus("Selected project activated.");
    await refreshData();
  } catch (error) {
    showStatus(error.message);
  }
});

generateReportButton.addEventListener("click", async () => {
  generateReportButton.disabled = true;
  generateReportButton.textContent = "Building report...";
  try {
    const report = await request("/api/workspaces/report", { method: "POST" });
    renderReport(report);
  } catch (error) {
    showStatus(error.message);
  } finally {
    generateReportButton.disabled = false;
    generateReportButton.textContent = "Generate report";
  }
});

workspaceSelect.addEventListener("change", () => renderReport(null));

refreshHealth();
refreshData();
