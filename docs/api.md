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

Returns all URL creation records with creation logs and recent click events.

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
  ]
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
