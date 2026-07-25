import re
from datetime import datetime
from time import perf_counter
from typing import Any, Literal, Optional

from models import AgentResponse, TraceStep
from mcp_tools import (
    get_url_analytics,
    list_urls,
    lookup_url,
    record_agent_metric,
    set_url_creation_log,
    shorten_url,
    simulate_redirect,
    sanitize_code,
)
from orchestrator import build_prompt_orchestration


VALID_EXAMPLES = [
    "Shorten https://openai.com as openai",
    "Shorten https://docs.langchain.com/oss/python/langchain/mcp as agent-docs",
    "Check analytics for openai",
    "Where does openai go?",
    "Simulate 3 clicks for openai",
]

CLICK_INTENT_PATTERN = r"\b(clicks?|redirects?|traffic)\b"
CLICK_COUNT_PATTERN = r"\b(\d{1,2})\s+clicks?\b"


def trace(step: Literal["Reason", "Act", "Observe"], title: str, detail: str) -> TraceStep:
    return TraceStep(step=step, title=title, detail=detail)


def extract_url(prompt: str) -> Optional[str]:
    match = re.search(r"https?://[^\s\"'<>]+", prompt, re.IGNORECASE)
    if not match:
        match = re.search(r"\b(?:[\w-]+\.)+[a-z]{2,}(?:/[^\s\"'<>]*)?", prompt, re.IGNORECASE)
    if not match:
        return None

    raw = re.sub(r"[),.;]+$", "", match.group(0))
    return raw if raw.startswith(("http://", "https://")) else f"https://{raw}"


def extract_alias(prompt: str) -> Optional[str]:
    patterns = [
        r"\bas\s+([a-z0-9][a-z0-9-]{2,30})\b",
        r"\balias\s+([a-z0-9][a-z0-9-]{2,30})\b",
        r"\bname(?:d| it)?\s+([a-z0-9][a-z0-9-]{2,30})\b",
        r"\bcode\s+([a-z0-9][a-z0-9-]{2,30})\b",
    ]
    for pattern in patterns:
        match = re.search(pattern, prompt, re.IGNORECASE)
        if match:
            return sanitize_code(match.group(1))
    return None


def extract_code(prompt: str, history: list[dict[str, Any]]) -> Optional[str]:
    lower_prompt = prompt.lower()
    known_codes = sorted((item["code"] for item in history), key=len, reverse=True)
    for code in known_codes:
        if code.lower() in lower_prompt:
            return code

    direct = re.search(r"\b(?:for|code|link|url)\s+([a-z0-9][a-z0-9-]{2,30})\b", prompt, re.IGNORECASE)
    if direct:
        return sanitize_code(direct.group(1))

    quoted = re.search(r"[\"']([a-z0-9][a-z0-9-]{2,30})[\"']", prompt, re.IGNORECASE)
    if quoted:
        return sanitize_code(quoted.group(1))

    return None


def format_created_at(value: str) -> str:
    return datetime.fromisoformat(value).strftime("%b %d, %I:%M %p")


def run_url_agent(prompt: str, base_url: str) -> AgentResponse:
    started_at = perf_counter()
    request = prompt.strip()
    history = list_urls()
    lower = request.lower()
    url = extract_url(request)
    code = extract_code(request, history)

    def response(
        output: str,
        trace_steps: list[TraceStep],
        history_payload: Optional[list[dict[str, Any]]] = None,
        copy_url: Optional[str] = None,
        intent: str = "unsupported",
        tool_name: Optional[str] = None,
        risk: str = "low",
        approval_required: bool = False,
        success: bool = True,
    ) -> AgentResponse:
        latency_ms = round((perf_counter() - started_at) * 1000, 2)
        orchestration = build_prompt_orchestration(
            request,
            intent,
            tool_name,
            risk,
            approval_required,
            success=success,
            end_to_end_latency_ms=latency_ms,
        )
        record_agent_metric(
            orchestration,
            prompt_text=request or "(empty prompt)",
            output_text=output,
            trace_log=[step.to_dict() for step in trace_steps],
        )
        return AgentResponse(
            output=output,
            trace=trace_steps,
            history=history if history_payload is None else history_payload,
            copy_url=copy_url,
            orchestration=orchestration,
        )

    if not request:
        return response(
            output="Enter a prompt first. Try: Shorten https://openai.com as openai",
            trace_steps=[
                trace("Reason", "Validate prompt", "The prompt was empty."),
                trace("Observe", "No tool call", "The agent stopped before running a URL tool."),
            ],
            intent="empty_prompt",
            success=False,
        )

    if "clear" in lower and "history" in lower:
        return response(
            output="Clear history is a high-impact action. Use the Clear history button and confirm the approval prompt.",
            trace_steps=[
                trace("Reason", "Classify intent", "The prompt asks to clear local URL history."),
                trace("Observe", "Approval required", "The agent safe-stopped before deleting SQLite rows."),
            ],
            intent="clear_history",
            tool_name="clear_history",
            risk="high",
            approval_required=True,
            success=False,
        )

    if url or re.search(r"\b(shorten|create|make|generate)\b", lower):
        if not url:
            return response(
                output="I found a create intent, but no valid destination URL. Include a URL such as https://openai.com.",
                trace_steps=[
                    trace("Reason", "Parse create intent", "The prompt asks to create a short URL."),
                    trace("Observe", "Validation failed", "No valid URL was found in the prompt."),
                ],
                intent="create_url",
                tool_name="shorten_url",
                risk="low",
                success=False,
            )

        alias = extract_alias(request)
        result = shorten_url(url, alias, request, base_url)
        record = result["record"]
        status = "Created" if result["created"] else "Existing short URL found"
        steps = [
            trace("Reason", "Parse create intent", f"Alias requested: {alias}" if alias else "No alias supplied; generated a code."),
            trace("Act", "shorten_url", f"shorten_url(long_url={url}, alias={alias})"),
            trace("Observe", "Store mapping", f"{record['code']} now maps to {record['long_url']}."),
        ]

        if result["created"] or not record.get("creation_log"):
            set_url_creation_log(
                record["code"],
                [step.to_dict() for step in steps],
            )

        return response(
            output=(
                f"{status}:\n{record['short_url']}\n\n"
                f"Destination: {record['long_url']}\n"
                f"Code: {record['code']}"
            ),
            trace_steps=steps,
            history_payload=list_urls(),
            copy_url=record["short_url"],
            intent="create_url",
            tool_name="shorten_url",
            risk="low",
        )

    if re.search(r"\b(simulate|record|test)\b", lower) and re.search(CLICK_INTENT_PATTERN, lower):
        count_match = re.search(CLICK_COUNT_PATTERN, lower)
        count = int(count_match.group(1)) if count_match else 1
        if not code:
            return response(
                output="Tell me which code to simulate. Example: Simulate 3 clicks for openai",
                trace_steps=[
                    trace("Reason", "Parse redirect test intent", "The prompt asks to simulate click traffic."),
                    trace("Act", "simulate_redirect", f"simulate_redirect(short_code=missing, count={count})"),
                    trace("Observe", "No matching record", "No short code was provided."),
                ],
                intent="simulate_clicks",
                tool_name="simulate_redirect",
                risk="low",
                success=False,
            )

        record = simulate_redirect(code, count)
        if not record:
            return response(
                output=f'No URL history record found for code "{code}".',
                trace_steps=[
                    trace("Reason", "Parse redirect test intent", "The prompt asks to simulate click traffic."),
                    trace("Act", "simulate_redirect", f"simulate_redirect(short_code={code}, count={count})"),
                    trace("Observe", "No matching record", "The requested code was not found in SQLite."),
                ],
                intent="simulate_clicks",
                tool_name="simulate_redirect",
                risk="low",
                success=False,
            )

        return response(
            output=f"Recorded {count} simulated click{'s' if count != 1 else ''} for {record['code']}.\nNew click total: {record['clicks']}",
            trace_steps=[
                trace("Reason", "Parse redirect test intent", f"The prompt asks to simulate {count} click event{'s' if count != 1 else ''}."),
                trace("Act", "simulate_redirect", f"simulate_redirect(short_code={record['code']}, count={count})"),
                trace("Observe", "Update analytics", f"{record['code']} now has {record['clicks']} clicks."),
            ],
            history_payload=list_urls(),
            intent="simulate_clicks",
            tool_name="simulate_redirect",
            risk="low",
        )

    if re.search(r"\b(analytics|stats|metric|click|traffic)\b", lower):
        if not code:
            return response(
                output="Tell me which code to inspect. Example: Check analytics for openai",
                trace_steps=[
                    trace("Reason", "Parse analytics intent", "The prompt asks for URL analytics."),
                    trace("Act", "get_url_analytics", "get_url_analytics(short_code=missing)"),
                    trace("Observe", "No code supplied", "The agent needs a short code to query analytics."),
                ],
                intent="analytics",
                tool_name="get_url_analytics",
                risk="low",
                success=False,
            )

        record = get_url_analytics(code)
        if not record:
            return response(
                output=f'No URL history record found for code "{code}".',
                trace_steps=[
                    trace("Reason", "Parse analytics intent", f"The prompt asks for metrics for {code}."),
                    trace("Act", "get_url_analytics", f"get_url_analytics(short_code={code})"),
                    trace("Observe", "No matching record", "The requested code was not found in SQLite."),
                ],
                intent="analytics",
                tool_name="get_url_analytics",
                risk="low",
                success=False,
            )

        return response(
            output=(
                f"Analytics for {record['code']}:\n"
                f"Clicks: {record['clicks']}\n"
                f"Destination: {record['long_url']}\n"
                f"Created: {format_created_at(record['created_at'])}"
            ),
            trace_steps=[
                trace("Reason", "Parse analytics intent", f"The prompt asks for metrics for {record['code']}."),
                trace("Act", "get_url_analytics", f"get_url_analytics(short_code={record['code']})"),
                trace("Observe", "Return metrics", f"{record['clicks']} clicks recorded."),
            ],
            intent="analytics",
            tool_name="get_url_analytics",
            risk="low",
        )

    if re.search(r"\b(where|resolve|lookup|expand|destination)\b", lower):
        if not code:
            return response(
                output="Tell me which code to resolve. Example: Where does openai go?",
                trace_steps=[
                    trace("Reason", "Parse lookup intent", "The prompt asks to resolve a short URL code."),
                    trace("Act", "lookup_url", "lookup_url(short_code=missing)"),
                    trace("Observe", "No code supplied", "The agent needs a short code to resolve."),
                ],
                intent="lookup",
                tool_name="lookup_url",
                risk="low",
                success=False,
            )

        record = lookup_url(code)
        if not record:
            return response(
                output=f'No destination found for code "{code}".',
                trace_steps=[
                    trace("Reason", "Parse lookup intent", f"The prompt asks where {code} goes."),
                    trace("Act", "lookup_url", f"lookup_url(short_code={code})"),
                    trace("Observe", "No matching record", "The requested code was not found in SQLite."),
                ],
                intent="lookup",
                tool_name="lookup_url",
                risk="low",
                success=False,
            )

        return response(
            output=f"{record['code']} resolves to:\n{record['long_url']}",
            trace_steps=[
                trace("Reason", "Parse lookup intent", f"The prompt asks where {record['code']} goes."),
                trace("Act", "lookup_url", f"lookup_url(short_code={record['code']})"),
                trace("Observe", "Return destination", record["long_url"]),
            ],
            intent="lookup",
            tool_name="lookup_url",
            risk="low",
        )

    return response(
        output=(
            "I could not map that prompt to a URL tool. Try:\n"
            + "\n".join(f"- {example}" for example in VALID_EXAMPLES)
        ),
        trace_steps=[
            trace("Reason", "Classify intent", "The prompt did not match a supported URL-shortener action."),
            trace("Observe", "Return guidance", "Displayed valid examples instead of running a tool."),
        ],
        intent="unsupported",
        risk="low",
        success=False,
    )
