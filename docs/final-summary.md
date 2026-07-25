# Final Engineering Summary

## Plan And Rationale

The implementation is intentionally small but reviewable. It uses a Python standard-library backend and plain HTML/CSS/JS frontend so the app can run locally on macOS, Linux, and Windows without dependency installation.

The design separates concerns:

- `backend/server.py` handles HTTP.
- `backend/agent.py` handles prompt interpretation and tool selection.
- `backend/orchestrator.py` documents and exposes the governed SDLC orchestration model.
- `backend/mcp_tools.py` owns all stateful URL-shortener operations.
- `backend/models.py` defines response DTOs.
- `public/` contains the UI.
- `tests/` validates agent and tool behavior with an isolated temporary database.

## Artifacts

- Working URL shortener prototype.
- Architecture dialog in the UI.
- `/api/orchestration` endpoint for the dependency graph and governance model.
- URL creation history with stored creation logs.
- Click history with timestamp and basic client info.
- SQLite-backed agent metrics with UI summary, grouped unsuccessful prompt history, and `/api/metrics`.
- Clear controls for URL history, Agent metrics, and unsuccessful prompt history.
- In-app testing suite validation panel backed by `/api/validation/run`.
- Automated tests covering normal flows, safe stops, unsuccessful prompts, retry accounting, and rollback accounting.
- Documentation package under `docs/`.

## Risks And Trade-offs

| Area | Decision | Trade-off |
| --- | --- | --- |
| Runtime | Python standard library | Portable, but less framework support than FastAPI. |
| Frontend | Plain HTML/CSS/JS | Easy to run, but no component framework. |
| Storage | SQLite | Great for local prototype, not a distributed production store. |
| Redirect safety | Scheme validation | Production needs richer abuse controls. |
| Metrics | SQLite-backed local table | Production needs external monitoring, retention, and alerting. |
| Approval | UI confirmation for delete | Simple human gate, not full role-based approval. |

## Validation

Validation includes:

- Python compile checks.
- JavaScript syntax check.
- Automated unit/integration tests with temporary SQLite.
- Metrics persistence and aggregation tests.
- Manual UI smoke test.
- Git status review before tagging a resubmission.

## Assumptions

- The assignment is evaluated as a local prototype rather than an internet-hosted service.
- Standard-library Python is preferred over external dependencies for portability.
- MCP-style tool separation is acceptable for demonstrating tool boundaries without running a separate MCP server process.
- Human approval can be represented by explicit UI confirmation for high-impact local actions.

## Limitations

- No authentication or multi-user authorization.
- No production deployment configuration.
- No background worker for asynchronous workflows.
- No external domain reputation or phishing prevention.
- No external operational metrics dashboard or alerting.
- No browser automation test; UI is manually smoke tested.

## Resubmission Readiness

Before resubmission:

1. Run automated validation.
2. Review `git diff`.
3. Commit changes.
4. Push to GitHub.
5. Tag the new version, for example the next `assignment-submission-v*` release tag.
