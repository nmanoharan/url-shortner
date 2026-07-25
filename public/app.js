const promptForm = document.querySelector("#prompt-form");
const promptInput = document.querySelector("#prompt");
const output = document.querySelector("#output");
const traceList = document.querySelector("#trace-list");
const toggleLog = document.querySelector("#toggle-log");
const historyList = document.querySelector("#history-list");
const urlCount = document.querySelector("#url-count");
const clickCount = document.querySelector("#click-count");
const latestLabel = document.querySelector("#latest-label");
const refreshStatsButton = document.querySelector("#refresh-stats");
const clearHistoryButton = document.querySelector("#clear-history");
const copyOutputUrlButton = document.querySelector("#copy-output-url");
const showArchitectureButton = document.querySelector("#show-architecture");
const showDocsButton = document.querySelector("#show-docs");
const architectureDialog = document.querySelector("#architecture-dialog");
const closeArchitectureButton = document.querySelector("#close-architecture");
const docsDialog = document.querySelector("#docs-dialog");
const closeDocsButton = document.querySelector("#close-docs");
const docButtons = document.querySelectorAll("[data-doc-panel]");
const docPanels = document.querySelectorAll(".doc-panel");
const historyDialog = document.querySelector("#history-dialog");
const closeHistoryDialogButton = document.querySelector("#close-history-dialog");
const historyDialogTitle = document.querySelector("#history-dialog-title");
const historyDialogMeta = document.querySelector("#history-dialog-meta");
const historyDialogClicks = document.querySelector("#history-dialog-clicks");
const systemLogDialog = document.querySelector("#system-log-dialog");
const closeSystemLogDialogButton = document.querySelector("#close-system-log-dialog");
const systemLogTitle = document.querySelector("#system-log-title");
const systemLogMeta = document.querySelector("#system-log-meta");
const systemLogPrompt = document.querySelector("#system-log-prompt");
const systemLogTrace = document.querySelector("#system-log-trace");

const AUTO_REFRESH_MS = 30000;

let currentTrace = [];
let currentCopyUrl = "";
let history = [];
let logVisible = false;

function setOutput(text) {
  output.textContent = text;
}

function renderOutputCopyButton() {
  copyOutputUrlButton.disabled = !currentCopyUrl;
  copyOutputUrlButton.textContent = "Copy URL";
}

async function copyText(value, button, resetLabel) {
  if (!value) return;

  try {
    if (navigator.clipboard?.writeText) {
      await navigator.clipboard.writeText(value);
    } else {
      const field = document.createElement("textarea");
      field.value = value;
      field.setAttribute("readonly", "");
      field.style.position = "fixed";
      field.style.left = "-9999px";
      document.body.append(field);
      field.select();
      document.execCommand("copy");
      field.remove();
    }
    button.textContent = "Copied";
  } catch {
    button.textContent = "Copy failed";
  }

  window.setTimeout(() => {
    button.textContent = resetLabel;
  }, 1200);
}

function formatDate(value) {
  return new Intl.DateTimeFormat("en", {
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  }).format(new Date(value));
}

function formatClickClientInfo(click) {
  const parts = [
    `IP: ${click.client_ip || "Unknown"}`,
    `Source: ${click.source || "redirect"}`,
  ];

  if (click.accept_language) {
    parts.push(`Language: ${click.accept_language}`);
  }

  return parts.join(" | ");
}

function appendTableCell(row, text) {
  const cell = document.createElement("td");
  cell.textContent = text;
  row.append(cell);
}

function createActionIcon(name) {
  const icons = {
    history: [
      "M8 6h13",
      "M8 12h13",
      "M8 18h13",
      "M3 6h.01",
      "M3 12h.01",
      "M3 18h.01",
    ],
    system: [
      "M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8",
      "M14 2v6h6",
      "M8 13h8",
      "M8 17h6",
    ],
  };

  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  svg.setAttribute("viewBox", "0 0 24 24");
  svg.setAttribute("aria-hidden", "true");
  icons[name].forEach((pathData) => {
    const path = document.createElementNS("http://www.w3.org/2000/svg", "path");
    path.setAttribute("d", pathData);
    svg.append(path);
  });
  return svg;
}

function setIconButton(button, iconName, label) {
  button.textContent = "";
  button.append(createActionIcon(iconName), document.createTextNode(label));
  button.setAttribute("aria-label", label);
}

function openDialog(dialog) {
  if (dialog.showModal) {
    dialog.showModal();
  } else {
    dialog.setAttribute("open", "");
  }
}

function closeDialog(dialog) {
  if (dialog.close) {
    dialog.close();
  } else {
    dialog.removeAttribute("open");
  }
}

function showDocPanel(panelId) {
  docPanels.forEach((panel) => {
    panel.classList.toggle("hidden", panel.id !== panelId);
  });

  docButtons.forEach((button) => {
    const selected = button.dataset.docPanel === panelId;
    button.classList.toggle("active", selected);
    button.setAttribute("aria-pressed", selected ? "true" : "false");
  });
}

function appendLogArticle(container, step, title, detail) {
  const logItem = document.createElement("article");
  const stepName = document.createElement("span");
  const titleNode = document.createElement("strong");
  const detailNode = document.createElement("p");
  stepName.textContent = step;
  titleNode.textContent = title;
  detailNode.textContent = detail;
  logItem.append(stepName, titleNode, detailNode);
  container.append(logItem);
}

function renderClickHistoryTable(container, record) {
  container.innerHTML = "";
  const clickRows = record.click_history || [];

  if (!clickRows.length) {
    const empty = document.createElement("p");
    empty.className = "empty";
    empty.textContent =
      record.clicks > 0
        ? "No per-click rows recorded yet. These clicks happened before click-history storage was enabled."
        : "No clicks have been recorded for this URL yet.";
    container.append(empty);
    return;
  }

  const table = document.createElement("table");
  const head = document.createElement("thead");
  const headRow = document.createElement("tr");
  ["Time", "Client", "User agent", "Referrer"].forEach((label) => {
    const cell = document.createElement("th");
    cell.textContent = label;
    headRow.append(cell);
  });
  head.append(headRow);
  table.append(head);

  const body = document.createElement("tbody");
  clickRows.forEach((click) => {
    const row = document.createElement("tr");
    appendTableCell(row, formatDate(click.clicked_at));
    appendTableCell(row, formatClickClientInfo(click));
    appendTableCell(row, click.user_agent || "Unknown");
    appendTableCell(row, click.referer || "None");
    body.append(row);
  });
  table.append(body);
  container.append(table);
}

function openHistoryDialog(record) {
  historyDialogTitle.textContent = `Click history: ${record.code}`;
  historyDialogMeta.textContent = `${record.short_url} -> ${record.long_url} | ${record.clicks} click${record.clicks === 1 ? "" : "s"}`;
  renderClickHistoryTable(historyDialogClicks, record);
  openDialog(historyDialog);
}

function openSystemLogDialog(record) {
  systemLogTitle.textContent = `System log: ${record.code}`;
  systemLogMeta.textContent = `${record.short_url} -> ${record.long_url}`;
  systemLogPrompt.textContent = `Source prompt: ${record.source_prompt || "No source prompt stored."}`;
  systemLogTrace.innerHTML = "";

  appendLogArticle(systemLogTrace, "Request", "POST /api/agent", "The browser submitted the prompt to the Python backend.");
  appendLogArticle(systemLogTrace, "Agent", "backend/agent.py", "The agent parsed the prompt, identified URL-shortening intent, and selected the MCP-style URL tool.");
  appendLogArticle(systemLogTrace, "Tool", "shorten_url", `The MCP tool persisted code "${record.code}" for destination ${record.long_url}.`);
  appendLogArticle(systemLogTrace, "Storage", "SQLite", "The URL row stores source prompt, created time, click count, creation log, and per-click events.");

  const logRows = record.creation_log || [];
  if (!logRows.length) {
    appendLogArticle(systemLogTrace, "Creation", "No creation trace", "No stored creation log is available for this URL.");
  }

  logRows.forEach((step) => {
    appendLogArticle(systemLogTrace, step.step, step.title, step.detail);
  });

  openDialog(systemLogDialog);
}

function renderStats() {
  const clicks = history.reduce((sum, item) => sum + item.clicks, 0);
  urlCount.textContent = `${history.length} URL${history.length === 1 ? "" : "s"}`;
  clickCount.textContent = `${clicks} click${clicks === 1 ? "" : "s"}`;
  latestLabel.textContent = history[0] ? `Latest: ${history[0].code}` : "No URLs yet";
  clearHistoryButton.disabled = history.length === 0;
}

function renderTrace() {
  traceList.innerHTML = "";
  traceList.classList.toggle("hidden", !logVisible);
  toggleLog.textContent = logVisible ? "Hide log" : "Show log";

  if (!currentTrace.length) {
    const empty = document.createElement("p");
    empty.className = "empty";
    empty.textContent = "Run a prompt to generate a traceability log.";
    traceList.append(empty);
    return;
  }

  currentTrace.forEach((step) => {
    const item = document.createElement("article");
    const label = document.createElement("span");
    const title = document.createElement("h3");
    const detail = document.createElement("p");

    label.textContent = step.step;
    title.textContent = step.title;
    detail.textContent = step.detail;

    item.append(label, title, detail);
    traceList.append(item);
  });
}

function renderHistory() {
  historyList.innerHTML = "";
  renderStats();

  if (!history.length) {
    const empty = document.createElement("p");
    empty.className = "empty";
    empty.textContent = "No URLs created yet. Start with: Shorten https://openai.com as openai";
    historyList.append(empty);
    return;
  }

  history.forEach((record) => {
    const item = document.createElement("article");
    item.className = "history-item";

    const main = document.createElement("div");
    const code = document.createElement("strong");
    const shortUrl = document.createElement("span");
    const longUrl = document.createElement("small");
    code.textContent = record.code;
    shortUrl.textContent = record.short_url;
    longUrl.textContent = record.long_url;
    main.append(code, shortUrl, longUrl);

    const meta = document.createElement("div");
    meta.className = "history-meta";
    const clicks = document.createElement("span");
    const created = document.createElement("span");
    clicks.textContent = `${record.clicks} click${record.clicks === 1 ? "" : "s"}`;
    created.textContent = formatDate(record.created_at);
    meta.append(clicks, created);

    const actions = document.createElement("div");
    actions.className = "history-actions";
    const historyButton = document.createElement("button");
    const systemLogButton = document.createElement("button");
    historyButton.type = "button";
    systemLogButton.type = "button";
    setIconButton(historyButton, "history", "History");
    setIconButton(systemLogButton, "system", "System Log");
    historyButton.addEventListener("click", () => {
      openHistoryDialog(record);
    });
    systemLogButton.addEventListener("click", () => {
      openSystemLogDialog(record);
    });
    actions.append(historyButton, systemLogButton);

    item.append(main, meta, actions);

    historyList.append(item);
  });
}

async function loadHistory({ showFeedback = false } = {}) {
  if (showFeedback) {
    refreshStatsButton.disabled = true;
    refreshStatsButton.textContent = "Refreshing";
  }

  try {
    const response = await fetch("/api/history");
    if (!response.ok) {
      throw new Error("History request failed.");
    }

    const data = await response.json();
    history = data.history || [];
    renderHistory();

    if (showFeedback) {
      refreshStatsButton.textContent = "Updated";
    }
  } catch (error) {
    if (showFeedback) {
      refreshStatsButton.textContent = "Failed";
    }
    throw error;
  } finally {
    if (showFeedback) {
      window.setTimeout(() => {
        refreshStatsButton.disabled = false;
        refreshStatsButton.textContent = "Refresh stats";
      }, 1100);
    }
  }
}

async function runPrompt(prompt) {
  const response = await fetch("/api/agent", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ prompt }),
  });
  const data = await response.json();
  history = data.history || [];
  currentTrace = data.trace || [];
  currentCopyUrl = data.copy_url || "";
  logVisible = false;
  setOutput(data.output || "No output returned.");
  renderOutputCopyButton();
  renderTrace();
  renderHistory();
}

promptForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  await runPrompt(promptInput.value);
});

document.querySelectorAll(".examples button").forEach((button) => {
  button.addEventListener("click", () => {
    promptInput.value = button.textContent;
    promptInput.focus();
  });
});

toggleLog.addEventListener("click", () => {
  logVisible = !logVisible;
  renderTrace();
});

copyOutputUrlButton.addEventListener("click", () => {
  copyText(currentCopyUrl, copyOutputUrlButton, "Copy URL");
});

refreshStatsButton.addEventListener("click", () => {
  loadHistory({ showFeedback: true }).catch(() => {
    setOutput("Could not refresh stats from the Python backend.");
  });
});

showArchitectureButton.addEventListener("click", () => {
  openDialog(architectureDialog);
});

closeArchitectureButton.addEventListener("click", () => {
  closeDialog(architectureDialog);
});

architectureDialog.addEventListener("click", (event) => {
  if (event.target === architectureDialog) {
    closeDialog(architectureDialog);
  }
});

showDocsButton.addEventListener("click", () => {
  showDocPanel("use-cases-doc");
  openDialog(docsDialog);
});

closeDocsButton.addEventListener("click", () => {
  closeDialog(docsDialog);
});

docsDialog.addEventListener("click", (event) => {
  if (event.target === docsDialog) {
    closeDialog(docsDialog);
  }
});

docButtons.forEach((button) => {
  button.addEventListener("click", () => {
    showDocPanel(button.dataset.docPanel);
  });
});

closeHistoryDialogButton.addEventListener("click", () => {
  closeDialog(historyDialog);
});

historyDialog.addEventListener("click", (event) => {
  if (event.target === historyDialog) {
    closeDialog(historyDialog);
  }
});

closeSystemLogDialogButton.addEventListener("click", () => {
  closeDialog(systemLogDialog);
});

systemLogDialog.addEventListener("click", (event) => {
  if (event.target === systemLogDialog) {
    closeDialog(systemLogDialog);
  }
});

clearHistoryButton.addEventListener("click", async () => {
  if (!window.confirm("Clear all URL history and click logs?")) {
    return;
  }

  await fetch("/api/history/clear", { method: "POST" });
  history = [];
  currentTrace = [
    { step: "Reason", title: "User requested reset", detail: "Clear all URL records." },
    { step: "Act", title: "clear_history", detail: "SQLite rows were deleted." },
    { step: "Observe", title: "History empty", detail: "No URL records remain." },
  ];
  currentCopyUrl = "";
  logVisible = true;
  setOutput("URL creation history cleared.");
  renderOutputCopyButton();
  renderTrace();
  renderHistory();
});

renderOutputCopyButton();
renderTrace();
loadHistory().catch(() => {
  setOutput("Could not load URL history from the Python backend.");
});

window.setInterval(() => {
  loadHistory().catch(() => {});
}, AUTO_REFRESH_MS);
