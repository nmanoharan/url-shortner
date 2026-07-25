# Architecture Overview

## System Purpose

Agentic URL Shortener is a runnable prototype that turns a natural-language prompt into a URL-shortener engineering action. It demonstrates controlled autonomy by separating prompt reasoning, SDLC orchestration, MCP-style tools, persistence, UI rendering, and audit logs.

## Components

| Component | File | Responsibility |
| --- | --- | --- |
| Browser UI | `public/index.html`, `public/app.js`, `public/styles.css` | Collect prompts, show output, display current trace, URL history, click history, system logs, and architecture. |
| Python HTTP server | `backend/server.py` | Serve static files and expose JSON API routes. |
| Agent layer | `backend/agent.py` | Parse prompt intent, resolve ambiguity, choose an MCP-style tool, produce ReAct trace, and apply autonomy boundaries. |
| Orchestration layer | `backend/orchestrator.py` | Define the SDLC dependency graph, gates, checkpoints, guardrails, scenarios, and reliability metrics. |
| MCP-style tool layer | `backend/mcp_tools.py` | Own URL creation, lookup, analytics, redirect recording, history, creation logs, and SQLite persistence. |
| Data model | `backend/models.py` | Define response and trace DTOs. |
| SQLite database | `backend/url_shortener.db` | Local runtime store for URL mappings, source prompts, creation logs, click counts, and per-click client info. |

## Control Flow

```text
Prompt flow:
Browser -> POST /api/agent -> Python server -> Agent -> Orchestrator context -> MCP tool -> SQLite
SQLite -> AgentResponse(output, trace, history, copy_url, orchestration) -> Browser

Redirect flow:
Browser -> GET /r/<code> -> Python server -> record_redirect MCP tool -> SQLite click event -> Destination URL

History flow:
Browser -> GET /api/history -> SQLite URL rows + recent click rows -> Browser

Orchestration overview:
Browser/API client -> GET /api/orchestration -> SDLC graph, gates, scenarios, guardrails, metrics
```

## Agentic SDLC Orchestration Model

The orchestration graph is explicit and stateful. It is represented in `backend/orchestrator.py` and exposed through `GET /api/orchestration`.

```text
requirements
  -> architecture
    -> implementation
      -> validation
      -> documentation
        -> release_readiness
```

Validation and documentation are parallel post-implementation paths that synchronize at release readiness. The agent response preserves decision lineage for the prompt run so the reviewer can see how intent, tool selection, risk, approval, and safe-stop decisions were made.

## Stages And Gates

| Stage | Entry Gate | Exit Gate | Governance |
| --- | --- | --- | --- |
| Requirement Understanding | Prompt can be inspected without side effects. | Intent, target URL/code, risk, and unknowns are explicit. | Unsupported prompts return guidance instead of executing tools. |
| Architecture and Design | Requirement stage produced a supported intent. | A safe route through server, agent, tool, and SQLite is selected. | Destructive actions require human approval. |
| Implementation | Tool name, inputs, and approval decision are known. | Tool returns a structured record or controlled error. | MCP-style functions enforce bounded writes and parameterized SQL. |
| Testing and Validation | Implementation produced a response. | Output, trace, history, and expected side effects are verified. | Unit and integration tests run before resubmission. |
| Documentation | Behavior and validation scope are known. | README and docs explain design, scenarios, testing, limitations, and trade-offs. | Decision lineage and known limitations are preserved. |
| Release Readiness | Validation and documentation both pass. | Working tree is reviewed and human approves resubmission. | New version tag is created only after validation. |

## Controlled Autonomy

The system allows autonomous execution for low-risk URL creation, lookup, analytics, and bounded click simulation. High-impact actions safe-stop unless the user performs explicit confirmation through the UI.

Current approval checkpoint:

- Prompting the agent to clear history does not delete records.
- The dedicated Clear history button asks for browser confirmation before calling `POST /api/history/clear`.

## Guardrails

- Only `http` and `https` destination URLs are accepted.
- Short-code aliases are sanitized to lowercase letters, digits, and dashes.
- SQLite operations use parameterized SQL.
- Click simulation is bounded to 25 events per request.
- Static file serving prevents path traversal outside `public/`.
- Runtime database and local caches are ignored by Git.
- Submitted versions are marked with Git tags instead of rewriting earlier submissions.

## Reliability Metrics

The orchestration layer tracks the metric names expected for production governance:

- `success_rate`
- `retry_count`
- `rollback_count`
- `safe_stop_count`
- `mttr_minutes`
- `end_to_end_latency_ms`

For this prototype, per-run `retry_count`, `rollback_count`, and `safe_stop_count` are included in the response orchestration payload. Aggregated metrics are documented as a next production increment.

## Key Design Decisions

- Use Python standard library only so the app runs on macOS, Linux, and Windows without dependency installation.
- Keep frontend as simple HTML/CSS/JS to match the requested implementation style.
- Keep agent logic separate from MCP-style tools so prompt reasoning and stateful side effects are independently reviewable.
- Use SQLite for deterministic local persistence and easy inspection.
- Preserve auditability by storing creation logs per URL and click events separately.

## Known Limits

- This is a local prototype, not a multi-user hosted service.
- No authentication or tenant isolation is implemented.
- Redirect destination safety uses URL scheme validation only; production would add domain reputation, allow/deny lists, and abuse controls.
- Reliability metrics are emitted as run metadata, but not yet aggregated into a durable operational metrics table.
