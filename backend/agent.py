import re
from datetime import datetime
from typing import Any, Literal, Optional

from models import AgentResponse, TraceStep
from mcp_tools import (
    clear_history,
    get_url_analytics,
    list_urls,
    lookup_url,
    set_url_creation_log,
    shorten_url,
    simulate_redirect,
    sanitize_code,
)


VALID_EXAMPLES = [
    "Shorten https://openai.com as openai",
    "Shorten https://docs.langchain.com/oss/python/langchain/mcp as agent-docs",
    "Check analytics for openai",
    "Where does openai go?",
    "Simulate 3 clicks for openai",
]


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
    request = prompt.strip()
    history = list_urls()
    lower = request.lower()
    url = extract_url(request)
    code = extract_code(request, history)

    if not request:
        return AgentResponse(
            output="Enter a prompt first. Try: Shorten https://openai.com as openai",
            trace=[
                trace("Reason", "Validate prompt", "The prompt was empty."),
                trace("Observe", "No tool call", "The agent stopped before running a URL tool."),
            ],
            history=history,
        )

    if "clear" in lower and "history" in lower:
        clear_history()
        return AgentResponse(
            output="URL creation history cleared.",
            trace=[
                trace("Reason", "Classify intent", "The prompt asks to clear local URL history."),
                trace("Act", "clear_history", "clear_history()"),
                trace("Observe", "History removed", "No URL records remain in SQLite."),
            ],
            history=[],
        )

    if url or re.search(r"\b(shorten|create|make|generate)\b", lower):
        if not url:
            return AgentResponse(
                output="I found a create intent, but no valid destination URL. Include a URL such as https://openai.com.",
                trace=[
                    trace("Reason", "Parse create intent", "The prompt asks to create a short URL."),
                    trace("Observe", "Validation failed", "No valid URL was found in the prompt."),
                ],
                history=history,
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

        return AgentResponse(
            output=(
                f"{status}:\n{record['short_url']}\n\n"
                f"Destination: {record['long_url']}\n"
                f"Code: {record['code']}"
            ),
            trace=steps,
            history=list_urls(),
            copy_url=record["short_url"],
        )

    if re.search(r"\b(simulate|record|test)\b", lower) and re.search(r"\b(click|redirect|traffic)\b", lower):
        count = int(re.search(r"\b(\d{1,2})\s+click", lower).group(1)) if re.search(r"\b(\d{1,2})\s+click", lower) else 1
        if not code:
            return AgentResponse(
                output="Tell me which code to simulate. Example: Simulate 3 clicks for openai",
                trace=[
                    trace("Reason", "Parse redirect test intent", "The prompt asks to simulate click traffic."),
                    trace("Act", "simulate_redirect", f"simulate_redirect(short_code=missing, count={count})"),
                    trace("Observe", "No matching record", "No short code was provided."),
                ],
                history=history,
            )

        record = simulate_redirect(code, count)
        if not record:
            return AgentResponse(
                output=f'No URL history record found for code "{code}".',
                trace=[
                    trace("Reason", "Parse redirect test intent", "The prompt asks to simulate click traffic."),
                    trace("Act", "simulate_redirect", f"simulate_redirect(short_code={code}, count={count})"),
                    trace("Observe", "No matching record", "The requested code was not found in SQLite."),
                ],
                history=history,
            )

        return AgentResponse(
            output=f"Recorded {count} simulated click{'s' if count != 1 else ''} for {record['code']}.\nNew click total: {record['clicks']}",
            trace=[
                trace("Reason", "Parse redirect test intent", f"The prompt asks to simulate {count} click event{'s' if count != 1 else ''}."),
                trace("Act", "simulate_redirect", f"simulate_redirect(short_code={record['code']}, count={count})"),
                trace("Observe", "Update analytics", f"{record['code']} now has {record['clicks']} clicks."),
            ],
            history=list_urls(),
        )

    if re.search(r"\b(analytics|stats|metric|click|traffic)\b", lower):
        if not code:
            return AgentResponse(
                output="Tell me which code to inspect. Example: Check analytics for openai",
                trace=[
                    trace("Reason", "Parse analytics intent", "The prompt asks for URL analytics."),
                    trace("Act", "get_url_analytics", "get_url_analytics(short_code=missing)"),
                    trace("Observe", "No code supplied", "The agent needs a short code to query analytics."),
                ],
                history=history,
            )

        record = get_url_analytics(code)
        if not record:
            return AgentResponse(
                output=f'No URL history record found for code "{code}".',
                trace=[
                    trace("Reason", "Parse analytics intent", f"The prompt asks for metrics for {code}."),
                    trace("Act", "get_url_analytics", f"get_url_analytics(short_code={code})"),
                    trace("Observe", "No matching record", "The requested code was not found in SQLite."),
                ],
                history=history,
            )

        return AgentResponse(
            output=(
                f"Analytics for {record['code']}:\n"
                f"Clicks: {record['clicks']}\n"
                f"Destination: {record['long_url']}\n"
                f"Created: {format_created_at(record['created_at'])}"
            ),
            trace=[
                trace("Reason", "Parse analytics intent", f"The prompt asks for metrics for {record['code']}."),
                trace("Act", "get_url_analytics", f"get_url_analytics(short_code={record['code']})"),
                trace("Observe", "Return metrics", f"{record['clicks']} clicks recorded."),
            ],
            history=history,
        )

    if re.search(r"\b(where|resolve|lookup|expand|destination)\b", lower):
        if not code:
            return AgentResponse(
                output="Tell me which code to resolve. Example: Where does openai go?",
                trace=[
                    trace("Reason", "Parse lookup intent", "The prompt asks to resolve a short URL code."),
                    trace("Act", "lookup_url", "lookup_url(short_code=missing)"),
                    trace("Observe", "No code supplied", "The agent needs a short code to resolve."),
                ],
                history=history,
            )

        record = lookup_url(code)
        if not record:
            return AgentResponse(
                output=f'No destination found for code "{code}".',
                trace=[
                    trace("Reason", "Parse lookup intent", f"The prompt asks where {code} goes."),
                    trace("Act", "lookup_url", f"lookup_url(short_code={code})"),
                    trace("Observe", "No matching record", "The requested code was not found in SQLite."),
                ],
                history=history,
            )

        return AgentResponse(
            output=f"{record['code']} resolves to:\n{record['long_url']}",
            trace=[
                trace("Reason", "Parse lookup intent", f"The prompt asks where {record['code']} goes."),
                trace("Act", "lookup_url", f"lookup_url(short_code={record['code']})"),
                trace("Observe", "Return destination", record["long_url"]),
            ],
            history=history,
        )

    return AgentResponse(
        output=(
            "I could not map that prompt to a URL tool. Try:\n"
            + "\n".join(f"- {example}" for example in VALID_EXAMPLES)
        ),
        trace=[
            trace("Reason", "Classify intent", "The prompt did not match a supported URL-shortener action."),
            trace("Observe", "Return guidance", "Displayed valid examples instead of running a tool."),
        ],
        history=history,
    )
