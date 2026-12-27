import { request, RequestError } from "./api.js";

const healthStatus = document.querySelector("#health-status");
const appStatus = document.querySelector("#app-status");
const workspaceSelect = document.querySelector("#workspace-select");
const workspacePath = document.querySelector("#workspace-path");
const workspaceConnection = document.querySelector("#workspace-connection");
const postList = document.querySelector("#post-list");
const pendingChangeList = document.querySelector("#pending-change-list");
const draftUsageStatus = document.querySelector("#draft-usage-status");
const setupChecklist = document.querySelector("#setup-checklist");
const setupChecklistItems = document.querySelector("#setup-checklist-items");
const newManualDraftButton = document.querySelector("#new-manual-draft");
const manualDraftDialog = document.querySelector("#manual-draft-dialog");
const manualDraftForm = document.querySelector("#manual-draft-form");
const manualDraftTitle = document.querySelector("#manual-draft-title");
const manualDraftContent = document.querySelector("#manual-draft-content");
const manualDraftCount = document.querySelector("#manual-draft-count");
let backendOnline = false;
let providerConfigured = false;
let workspaceAnalyzed = false;
const viewIds = ["overview", "analysis", "posts", "settings"];
const outputLanguages = [
  ["english", "English"],
  ["hindi", "Hindi (Devanagari)"],
  ["urdu", "Urdu (Urdu script)"],
  ["roman_urdu", "Roman Urdu"],
];

function showStatus(message) {
  if (appStatus) {
    appStatus.textContent = message || "";
  }
}

function describeError(error, fallback) {
  return error instanceof Error ? error.message : fallback;
}

function activateView() {
  const requestedView = window.location.hash.slice(1);
  const activeView = viewIds.includes(requestedView) ? requestedView : "overview";
  for (const viewId of viewIds) {
    const view = document.getElementById(viewId);
    if (view) {
      view.hidden = viewId !== activeView;
    }
  }
  for (const link of document.querySelectorAll(".section-nav a")) {
    if (link.hash === `#${activeView}`) {
      link.setAttribute("aria-current", "page");
    } else {
      link.removeAttribute("aria-current");
    }
  }
}

function renderSetupChecklist() {
  if (!setupChecklist || !setupChecklistItems) {
    return;
  }
  const steps = [
    ["Local API online", backendOnline],
    ["AI provider configured", providerConfigured],
    ["Workspace analyzed", workspaceAnalyzed],
  ];
  setupChecklist.hidden = steps.every(([, complete]) => complete);
  setupChecklistItems.replaceChildren();
  for (const [label, complete] of steps) {
    const item = document.createElement("li");
    item.textContent = label;
    if (complete) {
      item.className = "complete";
    }
    setupChecklistItems.append(item);
  }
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
  newManualDraftButton.disabled = !activeWorkspace;
  newManualDraftButton.title = activeWorkspace
    ? "Write and save your own post for the selected project."
    : "Analyze and select a workspace before writing a post.";
  if (workspaces.length === 0) {
    workspaceAnalyzed = false;
    const option = document.createElement("option");
    option.value = "";
    option.textContent = "No analyzed projects";
    workspaceSelect.append(option);
    workspaceSelect.disabled = true;
    workspacePath.textContent =
      "Open a project in VS Code and run the agent extension's Analyze Current Workspace command.";
    workspaceConnection.textContent = "Waiting for VS Code";
    workspaceConnection.classList.remove("connected");
    renderSetupChecklist();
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
    workspaceAnalyzed = true;
    workspacePath.textContent = activeWorkspace.workspace_path;
    workspaceConnection.textContent = "Workspace analyzed";
    workspaceConnection.classList.add("connected");
  } else {
    workspaceAnalyzed = false;
    workspacePath.textContent =
      "Select an analyzed project to review its details and drafts.";
    workspaceConnection.textContent = "No project selected";
    workspaceConnection.classList.remove("connected");
  }
  renderSetupChecklist();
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
    appendList(
      moduleList,
      [],
      "Analyze a workspace to see files, modules, and components.",
    );
    appendList(routeList, [], "Analyze a workspace to see detected API routes.");
    appendList(milestoneList, [], "Analyze a workspace to see recent development evidence.");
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

function renderDailyUsage(usage) {
  if (!draftUsageStatus) {
    return;
  }
  const approval = usage.extra_approval_available
    ? " A second draft can be approved with a reason."
    : usage.extra_draft_used
      ? " Today's second draft has been used."
      : usage.drafts_used >= usage.standard_daily_limit
        ? " A second draft requires your approval and a reason."
        : "";
  draftUsageStatus.textContent =
    `Today's generated drafts: ${usage.drafts_used} of ${usage.daily_maximum_with_approval}.${approval}`;
}

function renderPendingChanges(workspace, usage) {
  pendingChangeList.replaceChildren();
  const changes = workspace?.pending_meaningful_changes || [];
  if (changes.length === 0) {
    pendingChangeList.append(
      makeEmpty("No new meaningful commits are waiting for a draft."),
    );
    return;
  }

  for (const change of changes) {
    const card = document.createElement("article");
    card.className = "pending-change-card";
    const heading = document.createElement("h3");
    heading.textContent = change.subject;
    const evidence = document.createElement("p");
    evidence.className = "pending-change-meta";
    evidence.textContent = [
      change.commit_hash,
      ...(change.changed_files || []),
    ].join(" · ");
    const stats = change.diff_stats;
    if (stats) {
      const diffSummary = document.createElement("p");
      diffSummary.className = "pending-change-meta";
      diffSummary.textContent =
        `${stats.files_changed} file(s), +${stats.insertions}/-${stats.deletions} lines`;
      card.append(heading, evidence, diffSummary);
    } else {
      card.append(heading, evidence);
    }

    const generate = makeButton(
      usage.drafts_used >= usage.standard_daily_limit
        ? "Approve & Generate Post"
        : "Generate Post",
    );
    generate.disabled =
      usage.drafts_used >= usage.daily_maximum_with_approval;
    generate.title = generate.disabled
      ? "Today's two-draft maximum has been reached."
      : usage.drafts_used >= usage.standard_daily_limit
        ? "Requires a reason and your explicit approval."
        : "Send compact project and commit metadata to the configured AI provider.";
    generate.addEventListener("click", async () => {
      let forceApprove = false;
      let approvalReason = "";
      if (usage.drafts_used >= usage.standard_daily_limit) {
        approvalReason = window.prompt(
          "Give a reason to approve today's second AI-generated draft:",
        )?.trim() || "";
        if (!approvalReason) {
          showStatus("A reason is required to approve a second draft.");
          return;
        }
        forceApprove = true;
      }
      const confirmation = window.confirm(
        `Send the selected redacted commit metadata to your configured AI provider and save a local draft? ${
          forceApprove
            ? `This is today's second draft. Reason: ${approvalReason}`
            : "This uses today's standard draft allowance."
        } Source files and absolute workspace paths are not sent. Nothing will be published.`,
      );
      if (!confirmation) {
        return;
      }
      generate.disabled = true;
      try {
        await request("/api/linkedin-posts/generate", {
          method: "POST",
          body: JSON.stringify({
            category: "feature",
            output_language: "english",
            project_id: workspace.project_id,
            focus_commit_hash: change.commit_hash,
            ai_consent: true,
            user_context: "",
            force_approve: forceApprove,
            approval_reason: approvalReason,
          }),
        });
        showStatus("Local LinkedIn draft saved for your review.");
        await refreshData();
      } catch (error) {
        showStatus(describeError(error, "Could not generate the draft."));
        generate.disabled = false;
      }
    });
    const actions = document.createElement("div");
    actions.className = "record-actions";
    actions.append(generate);
    card.append(actions);
    pendingChangeList.append(card);
  }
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

    const editorLayout = document.createElement("div");
    editorLayout.className = "draft-editor-layout";
    const editor = document.createElement("div");
    editor.className = "draft-editor";
    const characterCount = document.createElement("p");
    characterCount.className = "muted character-count";
    characterCount.setAttribute("aria-live", "polite");
    const preview = document.createElement("aside");
    preview.className = "linkedin-preview";
    const previewLabel = document.createElement("p");
    previewLabel.className = "eyebrow";
    previewLabel.textContent = "LinkedIn preview";
    const previewTitle = document.createElement("h4");
    const previewBody = document.createElement("p");
    previewBody.className = "linkedin-preview-body";
    function updateDraftPreview() {
      previewTitle.textContent = titleInput.value || "Post title";
      const body = contentInput.value;
      const truncated = body.length > 210;
      previewBody.textContent = truncated
        ? `${body.slice(0, 210).trimEnd()}…see more`
        : body || "Your post preview will appear here.";
      characterCount.textContent = `${body.length.toLocaleString()} / 3,000 characters`;
    }
    titleInput.addEventListener("input", updateDraftPreview);
    contentInput.addEventListener("input", updateDraftPreview);
    updateDraftPreview();
    editor.append(
      makeField("Title", titleInput),
      makeField("Post", contentInput),
      characterCount,
    );
    preview.append(previewLabel, previewTitle, previewBody);
    editorLayout.append(editor, preview);

    let evidenceDrawer;
    if (post.focus_commit_hash) {
      evidenceDrawer = document.createElement("details");
      evidenceDrawer.className = "draft-evidence";
      const summary = document.createElement("summary");
      summary.textContent = "Git evidence";
      const evidenceContent = document.createElement("div");
      const commit = document.createElement("p");
      commit.textContent = `Commit ${post.focus_commit_hash}`;
      const subject = document.createElement("p");
      subject.textContent = post.focus_subject || "Commit subject unavailable";
      const paths = document.createElement("ul");
      for (const changedPath of post.focus_changed_files || []) {
        const pathItem = document.createElement("li");
        pathItem.textContent = changedPath;
        paths.append(pathItem);
      }
      evidenceContent.append(commit, subject, paths);
      evidenceDrawer.append(summary, evidenceContent);
    }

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
          showStatus(describeError(error, "Could not save the post."));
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
            showStatus("Post regenerated and saved.");
            await refreshData();
          } catch (error) {
            showStatus(describeError(error, "Could not regenerate the post."));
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
          showStatus(describeError(error, "Could not update the post status."));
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
          showStatus(describeError(error, "Could not update the post status."));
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
        showStatus(describeError(error, "Could not delete the post."));
      }
    });
    actions.append(remove);
    card.append(
      heading,
      metadata,
      fileLocation,
    );
    if (evidenceDrawer) {
      card.append(evidenceDrawer);
    }
    card.append(editorLayout, actions);
    postList.append(card);
  }
}

async function refreshHealth() {
  if (!healthStatus) {
    return;
  }
  try {
    const health = await request("/api/health");
    backendOnline = true;
    healthStatus.textContent = `Online · ${health.environment}`;
    healthStatus.classList.add("online");
    healthStatus.classList.remove("offline");
  } catch (error) {
    backendOnline = false;
    healthStatus.textContent = "Offline · Start the backend";
    healthStatus.classList.add("offline");
    healthStatus.classList.remove("online");
  }
  renderSetupChecklist();
}

async function refreshData() {
  try {
    const [workspaces, posts, settings, usage] = await Promise.all([
      request("/api/workspaces"),
      request("/api/linkedin-posts"),
      request("/api/settings/ai-provider"),
      request("/api/linkedin-posts/automatic-usage"),
    ]);
    if (
      !Array.isArray(workspaces) ||
      !Array.isArray(posts) ||
      !settings ||
      typeof settings !== "object" ||
      Array.isArray(settings) ||
      !usage ||
      typeof usage !== "object" ||
      Array.isArray(usage)
    ) {
      throw new RequestError(
        "The server returned invalid dashboard data.",
        200,
      );
    }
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
    renderDailyUsage(usage);
    renderPendingChanges(activeWorkspace, usage);
    renderPosts(posts);
    providerConfigured = settings.configured === true;
    document.querySelector("#ai-provider-status").textContent = settings.configured
      ? `${settings.provider} · ${settings.model} · Configured`
      : `${settings.provider} · Not configured. Set the provider URL, key, and model in .env.`;
    renderSetupChecklist();
  } catch (error) {
    showStatus(describeError(error, "Could not load dashboard data."));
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
    showStatus(describeError(error, "Could not select that project."));
  }
});

newManualDraftButton.addEventListener("click", () => {
  if (!newManualDraftButton.disabled) {
    manualDraftDialog.showModal();
    manualDraftTitle.focus();
  }
});

for (const closeButton of [
  document.querySelector("#close-manual-draft"),
  document.querySelector("#cancel-manual-draft"),
]) {
  closeButton.addEventListener("click", () => manualDraftDialog.close());
}

manualDraftContent.addEventListener("input", () => {
  manualDraftCount.textContent =
    `${manualDraftContent.value.length.toLocaleString()} / 3,000 characters`;
});

manualDraftForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  const submitButton = manualDraftForm.querySelector('button[type="submit"]');
  submitButton.disabled = true;
  try {
    await request("/api/linkedin-posts", {
      method: "POST",
      body: JSON.stringify({
        title: manualDraftTitle.value,
        category: document.querySelector("#manual-draft-category").value,
        content: manualDraftContent.value,
      }),
    });
    manualDraftDialog.close();
    manualDraftForm.reset();
    manualDraftCount.textContent = "0 / 3,000 characters";
    showStatus("Manual draft saved locally.");
    await refreshData();
  } catch (error) {
    showStatus(describeError(error, "Could not save the manual draft."));
  } finally {
    submitButton.disabled = false;
  }
});

refreshHealth();
refreshData();
window.addEventListener("hashchange", activateView);
activateView();
