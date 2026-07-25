const promptForm = document.querySelector("#prompt-form");
const promptInput = document.querySelector("#prompt");
const output = document.querySelector("#output");
const traceList = document.querySelector("#trace-list");
const toggleLog = document.querySelector("#toggle-log");
const historyList = document.querySelector("#history-list");
const unsuccessfulHistoryList = document.querySelector("#unsuccessful-history-list");
const toggleUnsuccessfulHistoryButton = document.querySelector("#toggle-unsuccessful-history");
const urlCount = document.querySelector("#url-count");
const clickCount = document.querySelector("#click-count");
const latestLabel = document.querySelector("#latest-label");
const metricsUpdated = document.querySelector("#metrics-updated");
const metricTotalRuns = document.querySelector("#metric-total-runs");
const metricSuccessRate = document.querySelector("#metric-success-rate");
const metricUnsuccessful = document.querySelector("#metric-unsuccessful");
const metricRetries = document.querySelector("#metric-retries");
const metricRollbacks = document.querySelector("#metric-rollbacks");
const metricSafeStops = document.querySelector("#metric-safe-stops");
const metricLatency = document.querySelector("#metric-latency");
const metricMaxLatency = document.querySelector("#metric-max-latency");
const clearMetricsButton = document.querySelector("#clear-metrics");
const runValidationButton = document.querySelector("#run-validation");
const toggleValidationButton = document.querySelector("#toggle-validation");
const validationPanel = document.querySelector("#validation-panel");
const validationStatus = document.querySelector("#validation-status");
const validationChecks = document.querySelector("#validation-checks");
const validationTests = document.querySelector("#validation-tests");
const validationDuration = document.querySelector("#validation-duration");
const validationResults = document.querySelector("#validation-results");
const refreshStatsButton = document.querySelector("#refresh-stats");
const clearHistoryButton = document.querySelector("#clear-history");
const clearUnsuccessfulHistoryButton = document.querySelector("#clear-unsuccessful-history");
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
let unsuccessfulHistory = [];
let metrics = null;
let validation = null;
let logVisible = false;
let validationVisible = false;
let unsuccessfulHistoryVisible = false;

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
  if (!value) {
    return "Unknown";
  }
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

function renderMetrics(statusText = "") {
  const summary = metrics?.summary || {};
  const latestRun = metrics?.recent_runs?.[0];
  metricTotalRuns.textContent = `${summary.total_runs || 0}`;
  metricSuccessRate.textContent = `${summary.success_rate || 0}%`;
  metricUnsuccessful.textContent = `${summary.unsuccessful_runs || 0}`;
  metricRetries.textContent = `${summary.retry_count || 0}`;
  metricRollbacks.textContent = `${summary.rollback_count || 0}`;
  metricSafeStops.textContent = `${summary.safe_stop_count || 0}`;
  metricLatency.textContent = `${summary.avg_latency_ms || 0} ms`;
  metricMaxLatency.textContent = `${summary.max_latency_ms || 0} ms`;
  clearMetricsButton.disabled = !summary.total_runs;

  if (statusText) {
    metricsUpdated.textContent = statusText;
  } else if (latestRun) {
    const latestStatus = latestRun.success === false ? "unsuccessful" : "successful";
    metricsUpdated.textContent = `Latest run: ${latestRun.intent} (${latestStatus})`;
  } else {
    metricsUpdated.textContent = "No runs yet";
  }
}

function renderValidation(statusText = "") {
  const summary = validation?.summary || {};
  validationPanel.classList.toggle("hidden", !validationVisible);
  toggleValidationButton.textContent = validationVisible ? "Hide validation" : "Show validation";
  validationStatus.textContent = statusText || summary.status || "Not run";
  validationStatus.className = summary.status === "passed" ? "passed" : summary.status === "failed" ? "failed" : "";
  validationChecks.textContent = `${summary.passed_checks || 0} / ${summary.total_checks || 0}`;
  validationTests.textContent = `${summary.passed_tests || 0} / ${summary.total_tests || 0}`;
  validationDuration.textContent = `${validation?.duration_ms || 0} ms`;
  validationResults.innerHTML = "";

  if (!validation?.checks?.length) {
    const empty = document.createElement("p");
    empty.className = "empty";
    empty.textContent = "Validation has not been run yet.";
    validationResults.append(empty);
    return;
  }

  validation.checks.forEach((check) => {
    const item = document.createElement("article");
    item.className = `validation-item ${check.status}`;

    const main = document.createElement("div");
    const title = document.createElement("strong");
    const command = document.createElement("small");
    const summaryText = document.createElement("span");
    title.textContent = check.name;
    command.textContent = check.command;
    summaryText.textContent = check.summary;
    main.append(title, summaryText, command);

    const meta = document.createElement("div");
    meta.className = "history-meta";
    const status = document.createElement("span");
    const duration = document.createElement("span");
    status.textContent = check.status;
    duration.textContent = `${check.duration_ms || 0} ms`;
    meta.append(status, duration);

    const outputBlock = document.createElement("details");
    outputBlock.className = "validation-output";
    const outputSummary = document.createElement("summary");
    const output = document.createElement("pre");
    outputSummary.textContent = "Output";
    output.textContent = check.output || "No output.";
    outputBlock.append(outputSummary, output);

    item.append(main, meta, outputBlock);
    validationResults.append(item);
  });

  if (validation.metric_evidence?.length) {
    const item = document.createElement("article");
    item.className = "validation-item passed";

    const main = document.createElement("div");
    const title = document.createElement("strong");
    const summaryText = document.createElement("span");
    const command = document.createElement("small");
    title.textContent = "Metric evidence";
    summaryText.textContent = "Retry and rollback probes were recorded into live Agent metrics for the assignment demo.";
    command.textContent = "SQLite agent_metrics";
    main.append(title, summaryText, command);

    const meta = document.createElement("div");
    meta.className = "history-meta";
    const status = document.createElement("span");
    const count = document.createElement("span");
    status.textContent = "recorded";
    count.textContent = `${validation.metric_evidence.length} rows`;
    meta.append(status, count);

    const outputBlock = document.createElement("details");
    outputBlock.className = "validation-output";
    const outputSummary = document.createElement("summary");
    const output = document.createElement("pre");
    outputSummary.textContent = "Details";
    output.textContent = validation.metric_evidence
      .map((item) => `${item.intent}: retries +${item.retry_count}, rollbacks +${item.rollback_count}`)
      .join("\n");
    outputBlock.append(outputSummary, output);

    item.append(main, meta, outputBlock);
    validationResults.append(item);
  }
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
  unsuccessfulHistoryList.innerHTML = "";
  renderStats();

  if (!history.length) {
    const empty = document.createElement("p");
    empty.className = "empty";
    empty.textContent = "No URLs created yet. Start with: Shorten https://openai.com as openai";
    historyList.append(empty);
  } else {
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

  renderUnsuccessfulHistory();
}

function renderUnsuccessfulHistory() {
  unsuccessfulHistoryList.classList.toggle("hidden", !unsuccessfulHistoryVisible);
  toggleUnsuccessfulHistoryButton.textContent = unsuccessfulHistoryVisible ? "Hide history" : "Show history";
  clearUnsuccessfulHistoryButton.disabled = !unsuccessfulHistory.length;

  if (!unsuccessfulHistory.length) {
    const empty = document.createElement("p");
    empty.className = "empty";
    empty.textContent = "No unsuccessful prompts recorded.";
    unsuccessfulHistoryList.append(empty);
    return;
  }

  unsuccessfulHistory.forEach((group) => {
    const item = document.createElement("article");
    item.className = "history-item unsuccessful-item";

    const main = document.createElement("div");
    const prompt = document.createElement("strong");
    const outputText = document.createElement("span");
    const route = document.createElement("small");
    prompt.textContent = group.prompt || "(empty prompt)";
    outputText.textContent = group.latest_output || "No output captured.";
    route.textContent = `${group.intent || "unsupported"} -> ${group.selected_tool || "none"}`;
    main.append(prompt, outputText, route);

    const meta = document.createElement("div");
    meta.className = "history-meta";
    const attempts = document.createElement("span");
    const lastSeen = document.createElement("span");
    attempts.textContent = `${group.attempts || 0} attempt${group.attempts === 1 ? "" : "s"}`;
    lastSeen.textContent = `Last: ${formatDate(group.last_seen)}`;
    meta.append(attempts, lastSeen);

    const details = document.createElement("details");
    details.className = "attempt-log";
    const summary = document.createElement("summary");
    summary.textContent = "Recent attempts";
    details.append(summary);

    const table = document.createElement("table");
    const thead = document.createElement("thead");
    const header = document.createElement("tr");
    ["Time", "Run", "Latency", "Result"].forEach((heading) => {
      const th = document.createElement("th");
      th.textContent = heading;
      header.append(th);
    });
    thead.append(header);
    table.append(thead);

    const tbody = document.createElement("tbody");
    (group.events || []).forEach((event) => {
      const row = document.createElement("tr");
      appendTableCell(row, formatDate(event.created_at));
      appendTableCell(row, event.run_id || "Unknown");
      appendTableCell(row, `${event.end_to_end_latency_ms || 0} ms`);
      appendTableCell(row, event.output || "Validation failed");
      tbody.append(row);
    });
    table.append(tbody);
    details.append(table);

    item.append(main, meta, details);
    unsuccessfulHistoryList.append(item);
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
    unsuccessfulHistory = data.unsuccessful_history || [];
    renderHistory();
    loadMetrics().catch(() => {});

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

async function loadMetrics() {
  try {
    const response = await fetch("/api/metrics");
    if (!response.ok) {
      throw new Error("Metrics request failed.");
    }

    const data = await response.json();
    metrics = data.metrics || null;
    renderMetrics();
  } catch (error) {
    metrics = null;
    renderMetrics("Metrics unavailable");
    throw error;
  }
}

async function clearAgentMetrics() {
  if (!window.confirm("Clear all Agent metrics and unsuccessful prompt history?")) {
    return;
  }

  clearMetricsButton.disabled = true;
  clearMetricsButton.textContent = "Clearing";

  try {
    const response = await fetch("/api/metrics/clear", { method: "POST" });
    if (!response.ok) {
      throw new Error("Metrics clear request failed.");
    }
    const data = await response.json();
    metrics = data.metrics || null;
    unsuccessfulHistory = data.unsuccessful_history || [];
    renderMetrics("Metrics cleared");
    renderHistory();
    setOutput("Agent metrics cleared.");
  } catch (error) {
    setOutput("Could not clear Agent metrics.");
    clearMetricsButton.disabled = false;
    loadMetrics().catch(() => {});
  } finally {
    clearMetricsButton.textContent = "Clear metrics";
  }
}

async function clearUnsuccessfulPromptHistory() {
  if (!window.confirm("Clear unsuccessful prompt history?")) {
    return;
  }

  clearUnsuccessfulHistoryButton.disabled = true;
  clearUnsuccessfulHistoryButton.textContent = "Clearing";

  try {
    const response = await fetch("/api/unsuccessful-history/clear", { method: "POST" });
    if (!response.ok) {
      throw new Error("Unsuccessful history clear request failed.");
    }
    const data = await response.json();
    metrics = data.metrics || null;
    unsuccessfulHistory = data.unsuccessful_history || [];
    renderMetrics("Unsuccessful history cleared");
    renderHistory();
    setOutput("Unsuccessful prompt history cleared.");
  } catch (error) {
    setOutput("Could not clear unsuccessful prompt history.");
    clearUnsuccessfulHistoryButton.disabled = false;
    loadHistory().catch(() => {});
  } finally {
    clearUnsuccessfulHistoryButton.textContent = "Clear unsuccessful";
  }
}

async function runValidationSuite() {
  validationVisible = true;
  runValidationButton.disabled = true;
  runValidationButton.textContent = "Running";
  validation = null;
  renderValidation("Running");

  try {
    const response = await fetch("/api/validation/run", { method: "POST" });
    if (!response.ok) {
      throw new Error("Validation request failed.");
    }
    const data = await response.json();
    validation = data.validation || null;
    metrics = data.metrics || metrics;
    unsuccessfulHistory = data.unsuccessful_history || unsuccessfulHistory;
    renderValidation();
    renderMetrics(validation?.metric_evidence?.length ? "Validation metrics recorded" : "");
    renderHistory();
    const summary = validation?.summary || {};
    const evidenceText = validation?.metric_evidence?.length
      ? " Retry and rollback metric evidence was recorded."
      : "";
    setOutput(
      `Validation ${summary.status || "complete"}: ${summary.passed_checks || 0}/${summary.total_checks || 0} checks passed, ${summary.passed_tests || 0}/${summary.total_tests || 0} unit tests passed.${evidenceText}`
    );
  } catch (error) {
    validation = null;
    renderValidation("Failed");
    setOutput("Could not run the validation suite from the Python backend.");
  } finally {
    runValidationButton.disabled = false;
    runValidationButton.textContent = "Run validation";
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
  unsuccessfulHistory = data.unsuccessful_history || unsuccessfulHistory;
  currentTrace = data.trace || [];
  currentCopyUrl = data.copy_url || "";
  logVisible = false;
  setOutput(data.output || "No output returned.");
  renderOutputCopyButton();
  renderTrace();
  renderHistory();
  loadMetrics().catch(() => {});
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

toggleUnsuccessfulHistoryButton.addEventListener("click", () => {
  unsuccessfulHistoryVisible = !unsuccessfulHistoryVisible;
  renderHistory();
});

toggleValidationButton.addEventListener("click", () => {
  validationVisible = !validationVisible;
  renderValidation();
});

runValidationButton.addEventListener("click", () => {
  runValidationSuite();
});

clearMetricsButton.addEventListener("click", () => {
  clearAgentMetrics();
});

clearUnsuccessfulHistoryButton.addEventListener("click", () => {
  clearUnsuccessfulPromptHistory();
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
  loadMetrics().catch(() => {});
});

renderOutputCopyButton();
renderTrace();
renderMetrics();
renderValidation();
loadHistory().catch(() => {
  setOutput("Could not load URL history from the Python backend.");
});

window.setInterval(() => {
  loadHistory().catch(() => {});
}, AUTO_REFRESH_MS);
