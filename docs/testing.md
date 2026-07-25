# Testing And Validation

## Test Strategy

The prototype uses Python standard-library tests so it can run on a clean Windows, macOS, or Linux machine without installing packages.

Test levels:

- Unit-style tests for parser and agent decisions.
- Integration-style tests across agent plus MCP-style tools using a temporary SQLite database.
- Syntax checks for Python backend and browser JavaScript.
- Manual UI smoke test through `http://127.0.0.1:8000`.

## Automated Tests

Run from the repository root:

```bash
python3 -m unittest discover -s tests
```

Windows PowerShell:

```powershell
py -3 -m unittest discover -s tests
```

## Syntax Checks

macOS or Linux:

```bash
PYTHONPYCACHEPREFIX=/tmp/url_shortener_pycache python3 -m py_compile backend/server.py backend/agent.py backend/mcp_tools.py backend/models.py backend/orchestrator.py tests/test_agent.py
node --check public/app.js
```

Windows PowerShell:

```powershell
$env:PYTHONPYCACHEPREFIX="$env:TEMP\url_shortener_pycache"
py -3 -m py_compile backend\server.py backend\agent.py backend\mcp_tools.py backend\models.py backend\orchestrator.py tests\test_agent.py
node --check public\app.js
```

The JavaScript syntax check requires Node.js. The app itself does not require Node.js.

## Validation Matrix

| Requirement | Validation |
| --- | --- |
| Working prototype | Start `backend/server.py` and open `http://127.0.0.1:8000`. |
| URL creation | Test creates `https://openai.com` as `openai`. |
| Lookup | Test resolves `openai` to the original destination. |
| Analytics | Test simulates plural `clicks` and verifies count plus click rows. |
| Click history client info | Test records redirect with IP, user agent, referrer, and accepted language. |
| Auditability | Test verifies creation log and orchestration payload are returned. |
| Approval checkpoint | Test verifies prompt-based clear history safe-stops without deleting data. |
| Documentation | README plus `docs/` cover architecture, scenarios, API, testing, and final summary. |

## Manual Smoke Test

1. Start the backend:

   ```bash
   python3 backend/server.py
   ```

2. Open `http://127.0.0.1:8000`.
3. Run `Shorten https://openai.com as openai`.
4. Confirm the output shows `http://127.0.0.1:8000/r/openai`.
5. Run `Simulate 3 clicks for openai`.
6. Confirm the click count becomes 3.
7. Click History for `openai` and confirm click rows are visible.
8. Click System Log and confirm creation trace is visible.
9. Click Architecture and confirm the orchestration layer is listed.

## Risks And Trade-offs

- The standard-library approach improves portability but avoids richer frameworks such as FastAPI and pytest.
- SQLite is good for local persistence but not sufficient for distributed production traffic.
- The prototype records client headers for auditability; production would need retention, masking, and privacy review.
- Short URLs can redirect to arbitrary destinations after scheme validation; production needs abuse prevention.
- Reliability metrics are included as response metadata but not yet persisted into an operations dashboard.
