import hashlib
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from typing import Any, Optional


@dataclass(frozen=True)
class OrchestrationStage:
    id: str
    name: str
    objective: str
    dependencies: tuple[str, ...]
    parallel_group: str
    entry_gate: str
    exit_gate: str
    human_checkpoint: str
    max_retries: int
    fallback: str
    rollback: str
    safe_stop: str
    guardrails: tuple[str, ...]
    metrics: tuple[str, ...]


STAGES = (
    OrchestrationStage(
        id="requirements",
        name="Requirement Understanding",
        objective="Classify the prompt, normalize intent, identify ambiguity, and capture assumptions.",
        dependencies=(),
        parallel_group="sequential",
        entry_gate="Prompt is present and can be inspected without side effects.",
        exit_gate="Intent, target URL/code, risk level, and unknowns are explicit.",
        human_checkpoint="Human reviews ambiguity when the agent cannot safely infer intent.",
        max_retries=1,
        fallback="Return valid examples and do not call a tool.",
        rollback="No persistent state is changed in this stage.",
        safe_stop="Stop before execution when required inputs are missing.",
        guardrails=("input validation", "no side effects before classification"),
        metrics=("classification_success", "ambiguity_rate"),
    ),
    OrchestrationStage(
        id="architecture",
        name="Architecture and Design",
        objective="Choose the module boundary and data flow for the requested action.",
        dependencies=("requirements",),
        parallel_group="sequential",
        entry_gate="Requirement stage produced a supported URL-shortener intent.",
        exit_gate="The agent has selected a safe route through server, agent, MCP-style tool, and SQLite.",
        human_checkpoint="Human approval is required for destructive or high-impact actions.",
        max_retries=1,
        fallback="Route to lookup or validation-only response when mutation is not approved.",
        rollback="No durable state is changed before the implementation stage.",
        safe_stop="Stop if the action is destructive and approval is missing.",
        guardrails=("tool allowlist", "approval gate", "least-privilege API route"),
        metrics=("approval_required_count", "design_route_success"),
    ),
    OrchestrationStage(
        id="implementation",
        name="Implementation",
        objective="Execute the selected MCP-style tool against SQLite through parameterized operations.",
        dependencies=("architecture",),
        parallel_group="sequential",
        entry_gate="Tool name, inputs, and approval decision are known.",
        exit_gate="Tool execution returned a structured record or controlled error.",
        human_checkpoint="Human can inspect current execution trace before accepting output.",
        max_retries=2,
        fallback="Return the pre-execution history and an actionable error.",
        rollback="SQLite transaction aborts on tool failure.",
        safe_stop="Stop after bounded retries and preserve prior records.",
        guardrails=("parameterized SQL", "bounded click simulation", "sanitized aliases"),
        metrics=("tool_success_rate", "retry_count", "latency_ms"),
    ),
    OrchestrationStage(
        id="validation",
        name="Testing and Validation",
        objective="Validate the result shape, traceability data, redirect analytics, and failure behavior.",
        dependencies=("implementation",),
        parallel_group="post-implementation",
        entry_gate="Implementation produced a response object.",
        exit_gate="Response includes output, trace, history, and expected tool result fields.",
        human_checkpoint="Human reviews test results before resubmission.",
        max_retries=1,
        fallback="Mark the run as validation-failed and do not tag a release.",
        rollback="Do not mutate release markers when validation fails.",
        safe_stop="Stop before release readiness if tests fail.",
        guardrails=("automated unit tests", "integration smoke test", "manual UI review"),
        metrics=("validation_pass_rate", "failure_count"),
    ),
    OrchestrationStage(
        id="documentation",
        name="Documentation",
        objective="Preserve design rationale, scenarios, assumptions, limitations, and operating instructions.",
        dependencies=("implementation",),
        parallel_group="post-implementation",
        entry_gate="Implementation behavior and validation scope are known.",
        exit_gate="README and docs describe architecture, scenarios, testing, risks, and trade-offs.",
        human_checkpoint="Human reviews final engineering summary.",
        max_retries=1,
        fallback="Document the missing evidence as a known limitation.",
        rollback="Keep docs changes in Git until reviewed.",
        safe_stop="Stop before release readiness when required docs are missing.",
        guardrails=("audit trail", "decision lineage", "change control notes"),
        metrics=("doc_completeness", "known_limitations_count"),
    ),
    OrchestrationStage(
        id="release_readiness",
        name="Release Readiness",
        objective="Synchronize validation and documentation evidence before tagging a submitted version.",
        dependencies=("validation", "documentation"),
        parallel_group="synchronization",
        entry_gate="Validation and documentation stages both reached their exit gates.",
        exit_gate="Working tree is reviewed, tests pass, and the human approves resubmission.",
        human_checkpoint="Human owns final quality decision and version tagging.",
        max_retries=0,
        fallback="Do not push or tag; report blockers.",
        rollback="Create a new corrective commit instead of rewriting the submitted v1 tag.",
        safe_stop="Stop if Git status is dirty in an unexpected way or tests are failing.",
        guardrails=("clean git status review", "tagged release marker", "no force push by default"),
        metrics=("release_readiness_pass_rate", "max_latency_ms", "rollback_frequency"),
    ),
)


SCENARIOS: dict[str, dict[str, Any]] = {
    "greenfield": {
        "requirement": "Build a URL shortener from scratch with prompt-driven creation, redirect, analytics, and auditability.",
        "decomposition": (
            "Create Python HTTP server and static HTML UI.",
            "Split prompt reasoning from MCP-style persistence tools.",
            "Store URL mappings, creation logs, and click events in SQLite.",
            "Expose history, redirect, and traceability views.",
        ),
        "validation": (
            "Shorten a new URL with an alias.",
            "Resolve the alias through lookup and redirect.",
            "Verify creation log and click history are persisted.",
        ),
    },
    "brownfield": {
        "requirement": (
            "Brownfield enhancement, refactor, and bug-fix scenario: reason over the existing "
            "codebase, identify impacted modules, APIs, services, and data flows, then improve "
            "the prototype with safe change management."
        ),
        "decomposition": (
            "Establish the baseline from the submitted v1 tag and current working tree.",
            "Map impacted surfaces: public UI, server APIs, agent parser, orchestration metadata, MCP-style tools, SQLite data flow, docs, and tests.",
            "Fix the plural click simulation bug as a regression-safe brownfield change.",
            "Add orchestration evidence, documentation, and tests without unrelated rewrites or restoring the removed React stack.",
        ),
        "validation": (
            "Run regression tests for plural clicks, lookup, redirect client info, clear-history safe-stop, and docs behavior.",
            "Run Python compile checks, JavaScript syntax checks, and git diff checks.",
            "Review changed files before commit, push, and submission release tag.",
        ),
    },
    "ambiguous": {
        "requirement": (
            "Ambiguous requirement scenario: interpret vague or risky prompts, identify ambiguity, "
            "normalize the intent into a clear engineering action, and keep agent autonomy bounded "
            "by human oversight."
        ),
        "decomposition": (
            "Classify the prompt as create, lookup, analytics, simulation, clear-history, empty, or unsupported.",
            "Normalize URL, alias, code, risk level, assumptions, and missing inputs before tool execution.",
            "Allow low-risk actions to execute through the MCP-style tool boundary.",
            "Safe-stop destructive or unclear actions until the human uses an explicit approval path.",
            "Record decision lineage, active path, guardrails, and metrics in the orchestration payload.",
        ),
        "validation": (
            "Submit unsupported and missing-input prompts and verify no SQLite rows change.",
            "Ask to clear history by prompt and verify approval_required and safe_stop are true.",
            "Use the explicit Clear history UI confirmation for approved deletion.",
        ),
    },
}


POLICY_GUARDRAILS = (
    "Only http and https destination URLs are accepted.",
    "Aliases are normalized to lowercase alphanumeric dashes.",
    "SQLite writes use parameterized statements.",
    "Click simulation is bounded to prevent runaway local writes.",
    "Destructive history clearing requires explicit human approval through the UI control.",
    "The submitted v1 tag is preserved; later corrections should use a new commit and tag.",
)


RELIABILITY_METRICS = (
    "success_rate",
    "unsuccessful_run_count",
    "retry_count",
    "rollback_count",
    "safe_stop_count",
    "max_latency_ms",
    "end_to_end_latency_ms",
)


def _stage_dict(stage: OrchestrationStage) -> dict[str, Any]:
    data = asdict(stage)
    data["dependencies"] = list(stage.dependencies)
    data["guardrails"] = list(stage.guardrails)
    data["metrics"] = list(stage.metrics)
    return data


def get_dependency_graph() -> dict[str, Any]:
    edges = [
        {"from": dependency, "to": stage.id}
        for stage in STAGES
        for dependency in stage.dependencies
    ]
    return {
        "nodes": [stage.id for stage in STAGES],
        "edges": edges,
        "parallel_paths": [
            {
                "after": "implementation",
                "paths": ["validation", "documentation"],
                "synchronizes_at": "release_readiness",
            }
        ],
    }


def get_orchestration_overview() -> dict[str, Any]:
    return {
        "model": "Governed SDLC orchestration graph",
        "stages": [_stage_dict(stage) for stage in STAGES],
        "dependency_graph": get_dependency_graph(),
        "policy_guardrails": list(POLICY_GUARDRAILS),
        "reliability_metrics": list(RELIABILITY_METRICS),
        "scenarios": SCENARIOS,
    }


def build_prompt_orchestration(
    prompt: str,
    intent: str,
    tool_name: Optional[str],
    risk: str,
    approval_required: bool = False,
    success: bool = True,
    retry_count: int = 0,
    rollback_count: int = 0,
    end_to_end_latency_ms: float = 0,
) -> dict[str, Any]:
    timestamp = datetime.now(timezone.utc).isoformat()
    run_id = hashlib.sha1(f"{timestamp}:{prompt}:{intent}".encode("utf-8")).hexdigest()[:12]
    blocked_by_approval = approval_required and risk == "high"
    selected_tool = tool_name or "none"

    return {
        "run_id": f"orch-{run_id}",
        "created_at": timestamp,
        "intent": intent,
        "selected_tool": selected_tool,
        "risk": risk,
        "approval_required": approval_required,
        "safe_stop": blocked_by_approval,
        "dependency_graph": get_dependency_graph(),
        "active_path": [
            "requirements",
            "architecture",
            "implementation" if not blocked_by_approval else "safe_stop",
            "validation" if not blocked_by_approval else "approval_wait",
            "documentation",
            "release_readiness",
        ],
        "decision_lineage": [
            {
                "stage": "requirements",
                "decision": f"Classified prompt as {intent}.",
                "evidence": prompt[:180] or "Empty prompt.",
            },
            {
                "stage": "architecture",
                "decision": f"Selected tool route: {selected_tool}.",
                "evidence": "Allowed tool boundary is backend/agent.py -> backend/mcp_tools.py.",
            },
            {
                "stage": "governance",
                "decision": "Human approval required." if approval_required else "Autonomous execution allowed.",
                "evidence": f"Risk level is {risk}.",
            },
        ],
        "controls": {
            "bounded_retries": 2,
            "fallback": "Return examples or validation error without changing SQLite.",
            "rollback": "SQLite transaction rollback on failed write.",
            "safe_stop": "Do not execute destructive actions without explicit approval.",
            "dynamic_replan": "Unsupported or ambiguous prompts re-plan to guidance instead of tool execution.",
        },
        "policy_guardrails": list(POLICY_GUARDRAILS),
        "metrics": {
            "tracked": list(RELIABILITY_METRICS),
            "this_run": {
                "success": success,
                "retry_count": retry_count,
                "rollback_count": rollback_count,
                "safe_stop_count": 1 if blocked_by_approval else 0,
                "max_latency_ms": end_to_end_latency_ms,
                "end_to_end_latency_ms": end_to_end_latency_ms,
            },
        },
    }
