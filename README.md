# Agentic URL Shortener

Python backend with a simple HTML frontend.

## Requirements

- Python 3.9 or newer
- No package install required

## Run Locally

macOS or Linux:

```bash
python3 backend/server.py
```

Windows PowerShell:

```powershell
py -3 .\backend\server.py
```

If the Python launcher is not installed on Windows, use:

```powershell
python .\backend\server.py
```

Open:

```text
http://127.0.0.1:8000
```

The backend uses only Python standard library modules and persists URL history
to SQLite.

## Architecture

```text
public/index.html       Plain HTML UI
public/styles.css       Plain CSS
public/app.js           Browser fetch calls + rendering

backend/server.py       Python HTTP server and API routes
backend/agent.py        Agent intent parsing + ReAct trace orchestration
backend/orchestrator.py SDLC dependency graph, gates, scenarios, guardrails
backend/mcp_tools.py    MCP-style URL tools backed by SQLite
backend/models.py       Shared response and trace models
```

Each URL history row stores its creation trace in SQLite as `creation_log`, so
the UI can show the audit trail later even after another prompt has run. Redirect
clicks are stored separately as click-event rows with `clicked_at`, source,
client IP, user agent, referrer, and accepted language.

Each prompt execution also writes a row to SQLite `agent_metrics`, which backs
the in-app Agent metrics section and `/api/metrics`. Invalid prompts, including
create requests without a valid URL address, and safe-stopped prompts, such as
prompt-based clear-history requests, are audited as unsuccessful runs and
grouped in the History view when they repeat.

The orchestration layer exposes the assignment-oriented lifecycle model:

```text
requirements -> architecture -> implementation -> validation + documentation -> release_readiness
```

Validation and documentation run as parallel post-implementation paths that
synchronize at release readiness. Destructive history clearing is treated as a
high-impact action and requires explicit UI confirmation.

## Assignment Evidence

- [Architecture overview](docs/architecture.md)
- [Required scenarios](docs/scenarios.md)
- [Testing and validation](docs/testing.md)
- [API contract](docs/api.md)
- [Final engineering summary](docs/final-summary.md)

## API

- `POST /api/agent` with `{ "prompt": "Shorten https://openai.com as openai" }`
  returns `output`, `trace`, `history`, grouped `unsuccessful_history`,
  optional `copy_url`, and orchestration metadata for the prompt run.
- `GET /api/history` returns URL rows with creation logs, recent click history,
  and grouped unsuccessful prompt history.
- `GET /api/metrics` returns SQLite-backed reliability metric aggregates,
  unsuccessful run counts, and recent agent-run rows.
- `POST /api/metrics/clear` deletes all persisted Agent metrics rows.
- `POST /api/unsuccessful-history/clear` deletes unsuccessful prompt audit rows
  while preserving successful Agent metrics.
- `POST /api/validation/run` runs the local pre-checkin validation suite,
  records retry/rollback metric evidence for the assignment demo, and returns
  pass/fail counts.
- `GET /api/orchestration` returns the SDLC dependency graph, gates, guardrails,
  scenarios, and metrics.
- `GET /api/docs` returns assignment document link metadata.
- `GET /docs/<slug>` serves allowlisted Markdown documentation.
- `POST /api/history/clear` deletes URL and click history.
- `GET /r/<code>` redirects and records a click

## Test

macOS or Linux:

```bash
python3 -m unittest discover -s tests
```

Windows PowerShell:

```powershell
py -3 -m unittest discover -s tests
```

## Publish to GitHub

Authenticate GitHub CLI:

```bash
gh auth login -h github.com
```

Create a branch and commit the Python/HTML app:

```bash
git switch -c agent/python-url-shortener
git add -A
git commit -m "Build Python agentic URL shortener"
```

Add your GitHub repository as a remote and push:

```bash
git remote add github https://github.com/<owner>/<repo>.git
git push -u github agent/python-url-shortener
```

Open a draft pull request:

```bash
gh pr create --repo <owner>/<repo> --base main --head agent/python-url-shortener --draft --title "Build Python agentic URL shortener"
```

## Valid Prompts

- `Shorten https://openai.com as openai`
- `Check analytics for openai`
- `Where does openai go?`
- `Simulate 3 clicks for openai`
