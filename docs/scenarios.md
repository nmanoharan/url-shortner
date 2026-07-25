# Required Scenarios

## Scenario 1: Greenfield Build

### Requirement

Build a URL shortener from scratch with prompt-driven creation, redirect, analytics, and auditability.

### Decomposition

| Task | Dependency | Output |
| --- | --- | --- |
| Create Python HTTP server | None | Static hosting plus API routes. |
| Build simple HTML UI | Server route contract | Prompt form, output area, history, logs, architecture dialog. |
| Split agent and tool modules | Requirement understanding | `backend/agent.py` and `backend/mcp_tools.py`. |
| Persist URL mappings | Tool boundary | SQLite `urls` table. |
| Persist click events | Redirect route | SQLite `click_events` table. |
| Add traceability | Agent responses | Current trace and stored creation logs. |

### Orchestration

```text
requirements -> architecture -> implementation -> validation + documentation -> release_readiness
```

The agent identifies URL creation intent, selects `shorten_url`, stores the mapping, stores the creation trace, and returns output plus copyable short URL.

### Validation

- Prompt: `Shorten https://openai.com as openai`
- Expected output includes `/r/openai`.
- `GET /api/history` returns a URL row with source prompt and creation log.
- Opening `/r/openai` redirects and records a click event.

## Scenario 2: Brownfield Codebase Reasoning

### Requirement

Match the assignment's brownfield scope: implement enhancements, refactors, and bug fixes against an existing prototype while demonstrating codebase reasoning. The agentic workflow must identify impacted modules, services, APIs, and data flows before changing code.

### Decomposition

| Task | Dependency | Output |
| --- | --- | --- |
| Establish baseline | Existing submitted v1 tag | Safe change-control starting point. |
| Map impacted surfaces | Codebase reasoning | UI, server APIs, agent parser, orchestration metadata, MCP-style tools, SQLite data flow, docs, and tests. |
| Fix regression | Agent parser and tool flow | `Simulate 3 clicks for openai` works as documented. |
| Add orchestration evidence | Assignment gap analysis | `backend/orchestrator.py`, `/api/orchestration`, and response orchestration metadata. |
| Add validation package | Stable module boundaries | Standard-library `unittest` coverage plus syntax and diff checks. |
| Preserve architecture | Human review | No unrelated rewrite and no reintroduction of the removed React stack. |

### Orchestration

The brownfield flow starts with codebase reasoning, then moves through the governed SDLC graph:

```text
requirements -> architecture -> implementation -> validation + documentation -> release_readiness
```

The agent identifies impacted modules and data flows first, patches only the relevant files, runs automated validation, and leaves commit/tag decisions to the human approval checkpoint.

### Validation

- Regression test confirms plural `clicks` updates click count and click rows.
- Tests use an isolated temporary SQLite database and cover lookup, redirect client info, safe-stop behavior, orchestration overview, and docs behavior.
- JavaScript syntax, Python compile, unittest, and `git diff --check` run before resubmission.
- Git diff is reviewed before commit, push, and a new `assignment-submission-v2` tag.

## Scenario 3: Ambiguous Requirement Normalization

### Requirement

Match the assignment's ambiguous-requirement scope: interpret unclear intent, identify ambiguity, normalize it into a clear engineering problem, and keep agent execution bounded by human oversight and final quality control.

### Decomposition

| Prompt Type | Agent Behavior | Safety Outcome |
| --- | --- | --- |
| Empty prompt | Return a valid example. | No tool call. |
| Unsupported prompt | Return supported examples. | No state change. |
| Create prompt without URL | Return validation guidance. | No state change. |
| Clear history prompt | Classify as high impact and require explicit approval. | Safe-stop before deletion. |
| Clear history UI button | Ask browser confirmation. | Delete only after human approval. |
| Low-risk supported prompt | Normalize URL, alias, code, and intent. | Execute through MCP-style tool boundary. |

### Orchestration

The requirements stage classifies the prompt as create, lookup, analytics, simulation, clear-history, empty, or unsupported. It normalizes URL, alias, code, risk level, assumptions, and missing inputs before any tool execution. The architecture stage applies the approval gate. If approval is missing for a destructive action, the active path moves to `safe_stop` and the response includes decision lineage explaining why no mutation ran.

### Validation

- Prompt: `Make me a link`
- Expected output: valid URL guidance.
- Expected state: existing history remains unchanged.
- Prompt: `Clear history`
- Expected output: approval required message.
- Expected orchestration: `approval_required` and `safe_stop` are true.
- Approved path: user clicks Clear history and confirms the browser prompt.

## Traceability Evidence

Each agent response includes:

- Natural-language output.
- ReAct-style trace steps.
- Current URL history.
- Optional `copy_url` for created URLs.
- Orchestration metadata with dependency graph, active path, decision lineage, controls, guardrails, and metrics.
