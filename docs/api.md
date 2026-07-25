# API Contract

Base URL for local development:

```text
http://127.0.0.1:8000
```

## POST /api/agent

Runs the prompt through the agent and orchestration layer.

Request:

```json
{
  "prompt": "Shorten https://openai.com as openai"
}
```

Response:

```json
{
  "output": "Created:\nhttp://127.0.0.1:8000/r/openai\n\nDestination: https://openai.com\nCode: openai",
  "trace": [
    {
      "step": "Reason",
      "title": "Parse create intent",
      "detail": "Alias requested: openai"
    }
  ],
  "history": [
    {
      "code": "openai",
      "long_url": "https://openai.com",
      "short_url": "http://127.0.0.1:8000/r/openai",
      "source_prompt": "Shorten https://openai.com as openai",
      "created_at": "2026-07-24T20:00:00+00:00",
      "clicks": 0,
      "creation_log": [],
      "click_history": []
    }
  ],
  "unsuccessful_history": [],
  "copy_url": "http://127.0.0.1:8000/r/openai",
  "orchestration": {
    "run_id": "orch-example",
    "intent": "create_url",
    "selected_tool": "shorten_url",
    "risk": "low",
    "approval_required": false,
    "safe_stop": false
  }
}
```

## GET /api/history

Returns all URL creation records with creation logs, recent click events, and
grouped unsuccessful prompt history.

Response:

```json
{
  "history": [
    {
      "code": "openai",
      "long_url": "https://openai.com",
      "short_url": "http://127.0.0.1:8000/r/openai",
      "source_prompt": "Shorten https://openai.com as openai",
      "created_at": "2026-07-24T20:00:00+00:00",
      "clicks": 1,
      "creation_log": [
        {
          "step": "Reason",
          "title": "Parse create intent",
          "detail": "Alias requested: openai"
        }
      ],
      "click_history": [
        {
          "id": 1,
          "short_code": "openai",
          "clicked_at": "2026-07-24T20:01:00+00:00",
          "client_ip": "127.0.0.1",
          "user_agent": "Mozilla/5.0",
          "referer": "",
          "accept_language": "en-US",
          "source": "redirect"
        }
      ]
    }
  ],
  "unsuccessful_history": [
    {
      "group_key": "fail-example",
      "prompt": "Shorten banana as lunch",
      "intent": "create_url",
      "selected_tool": "shorten_url",
      "risk": "low",
      "attempts": 2,
      "first_seen": "2026-07-24T20:02:00+00:00",
      "last_seen": "2026-07-24T20:03:00+00:00",
      "latest_output": "I found a create intent, but no valid destination URL.",
      "events": [
        {
          "run_id": "orch-failed",
          "created_at": "2026-07-24T20:03:00+00:00",
          "prompt": "Shorten banana as lunch",
          "output": "I found a create intent, but no valid destination URL.",
          "intent": "create_url",
          "success": false,
          "trace": []
        }
      ]
    }
  ]
}
```

## GET /api/metrics

Returns persisted reliability metric aggregates and recent agent-run rows from SQLite.

Response:

```json
{
  "metrics": {
    "tracked": [
      "success_rate",
      "unsuccessful_run_count",
      "retry_count",
      "rollback_count",
      "safe_stop_count",
      "max_latency_ms",
      "end_to_end_latency_ms"
    ],
    "summary": {
      "total_runs": 2,
      "successful_runs": 1,
      "unsuccessful_runs": 1,
      "success_rate": 50.0,
      "retry_count": 0,
      "rollback_count": 0,
      "safe_stop_count": 1,
      "avg_latency_ms": 2.4,
      "max_latency_ms": 3.1
    },
    "recent_runs": [
      {
        "run_id": "orch-example",
        "created_at": "2026-07-24T20:00:00+00:00",
        "prompt": "Clear history",
        "output": "Clear history is a high-impact action.",
        "intent": "clear_history",
        "selected_tool": "clear_history",
        "risk": "high",
        "success": false,
        "approval_required": true,
        "retry_count": 0,
        "rollback_count": 0,
        "safe_stop_count": 1,
        "end_to_end_latency_ms": 3.1,
        "trace": []
      }
    ]
  }
}
```

Prompts that cannot complete, such as `Shorten banana as lunch`, and prompts
that safe-stop for approval, such as `Clear history`, are still audited in
`agent_metrics` with `success: false` and contribute to `unsuccessful_runs`.

## POST /api/metrics/clear

Deletes all persisted Agent metrics rows. URL creation history and click rows
are not deleted.

Response:

```json
{
  "metrics": {
    "summary": {
      "total_runs": 0,
      "successful_runs": 0,
      "unsuccessful_runs": 0
    },
    "recent_runs": []
  },
  "unsuccessful_history": []
}
```

## POST /api/unsuccessful-history/clear

Deletes only unsuccessful prompt audit rows from `agent_metrics`. Successful
Agent metrics rows remain.

Response:

```json
{
  "metrics": {
    "summary": {
      "total_runs": 1,
      "successful_runs": 1,
      "unsuccessful_runs": 0
    }
  },
  "unsuccessful_history": []
}
```

## POST /api/validation/run

Runs the local pre-checkin validation suite. When the suite passes, the endpoint
also records assignment-demo evidence rows into SQLite `agent_metrics` so the
Agent metrics section visibly reflects retry and rollback probe coverage.

Checks:

- Python compile
- Python unittest suite
- JavaScript syntax through `node --check`
- Git whitespace check through `git diff --check`

Response:

```json
{
  "validation": {
    "summary": {
      "status": "passed",
      "production_ready": true,
      "passed_checks": 4,
      "failed_checks": 0,
      "skipped_checks": 0,
      "total_checks": 4,
      "passed_tests": 14,
      "total_tests": 14
    },
    "metric_evidence": [
      {
        "intent": "validation_retry_probe",
        "retry_count": 1,
        "rollback_count": 0,
        "status": "recorded"
      },
      {
        "intent": "validation_rollback_probe",
        "retry_count": 0,
        "rollback_count": 1,
        "status": "recorded"
      }
    ],
    "checks": [
      {
        "id": "unit_tests",
        "name": "Unit tests",
        "status": "passed",
        "duration_ms": 52.0,
        "summary": "Completed successfully.",
        "output": "Ran 14 tests in 0.052s\n\nOK"
      }
    ]
  },
  "metrics": {
    "summary": {
      "retry_count": 1,
      "rollback_count": 1
    }
  },
  "unsuccessful_history": []
}
```

## POST /api/history/clear

Deletes URL and click history after explicit UI confirmation.

Response:

```json
{
  "history": []
}
```

## GET /api/orchestration

Returns the SDLC orchestration model.

Response fields:

- `model`
- `stages`
- `dependency_graph`
- `policy_guardrails`
- `reliability_metrics`
- `scenarios`

## GET /api/docs

Returns the assignment document link metadata used by the UI.

Response:

```json
{
  "docs": [
    {
      "slug": "api.md",
      "title": "API Docs",
      "description": "Request and response contract for agent, history, orchestration, clear, and redirect endpoints."
    }
  ]
}
```

## GET /docs/<slug>

Serves an allowlisted Markdown document for reviewer access through the UI.

Allowed slugs:

- `architecture.md`
- `scenarios.md`
- `testing.md`
- `api.md`
- `final-summary.md`

## GET /r/<code>

Records a redirect click and returns an HTTP `302 Found` response with `Location` set to the long URL.

Error response for missing code:

```json
{
  "error": "Short code \"missing\" was not found."
}
```
