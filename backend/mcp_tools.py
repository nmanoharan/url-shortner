import json
import hashlib
import re
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional


DB_PATH = Path(__file__).with_name("url_shortener.db")
CLICK_HISTORY_LIMIT = 25
CLIENT_VALUE_LIMIT = 240
PROMPT_VALUE_LIMIT = 1000
OUTPUT_VALUE_LIMIT = 1200
TRACE_VALUE_LIMIT = 6000


def init_db() -> None:
    with connect() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS urls (
                code TEXT PRIMARY KEY,
                long_url TEXT UNIQUE NOT NULL,
                short_url TEXT NOT NULL,
                source_prompt TEXT NOT NULL,
                created_at TEXT NOT NULL,
                clicks INTEGER NOT NULL DEFAULT 0,
                creation_log TEXT NOT NULL DEFAULT '[]'
            )
            """
        )
        columns = {
            row["name"]
            for row in conn.execute("PRAGMA table_info(urls)").fetchall()
        }
        if "creation_log" not in columns:
            conn.execute("ALTER TABLE urls ADD COLUMN creation_log TEXT NOT NULL DEFAULT '[]'")
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS click_events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                short_code TEXT NOT NULL,
                clicked_at TEXT NOT NULL,
                client_ip TEXT NOT NULL DEFAULT '',
                user_agent TEXT NOT NULL DEFAULT '',
                referer TEXT NOT NULL DEFAULT '',
                accept_language TEXT NOT NULL DEFAULT '',
                source TEXT NOT NULL DEFAULT 'redirect',
                FOREIGN KEY (short_code) REFERENCES urls(code) ON DELETE CASCADE
            )
            """
        )
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_click_events_code_time ON click_events(short_code, clicked_at DESC)"
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS agent_metrics (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                run_id TEXT UNIQUE NOT NULL,
                created_at TEXT NOT NULL,
                intent TEXT NOT NULL,
                selected_tool TEXT NOT NULL,
                risk TEXT NOT NULL,
                success INTEGER NOT NULL,
                approval_required INTEGER NOT NULL,
                retry_count INTEGER NOT NULL DEFAULT 0,
                rollback_count INTEGER NOT NULL DEFAULT 0,
                safe_stop_count INTEGER NOT NULL DEFAULT 0,
                end_to_end_latency_ms REAL NOT NULL DEFAULT 0
            )
            """
        )
        metric_columns = {
            row["name"]
            for row in conn.execute("PRAGMA table_info(agent_metrics)").fetchall()
        }
        if "prompt_text" not in metric_columns:
            conn.execute("ALTER TABLE agent_metrics ADD COLUMN prompt_text TEXT NOT NULL DEFAULT ''")
        if "output_text" not in metric_columns:
            conn.execute("ALTER TABLE agent_metrics ADD COLUMN output_text TEXT NOT NULL DEFAULT ''")
        if "trace_log" not in metric_columns:
            conn.execute("ALTER TABLE agent_metrics ADD COLUMN trace_log TEXT NOT NULL DEFAULT '[]'")
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_agent_metrics_created_at ON agent_metrics(created_at DESC)"
        )


def connect() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def clean_client_value(value: Optional[str], limit: int = CLIENT_VALUE_LIMIT) -> str:
    cleaned = re.sub(r"\s+", " ", value or "").strip()
    return cleaned[:limit]


def normalize_client_info(client_info: Optional[dict[str, str]]) -> dict[str, str]:
    info = client_info or {}
    return {
        "client_ip": clean_client_value(info.get("client_ip")),
        "user_agent": clean_client_value(info.get("user_agent")),
        "referer": clean_client_value(info.get("referer")),
        "accept_language": clean_client_value(info.get("accept_language")),
    }


def click_row_to_dict(row: sqlite3.Row) -> dict[str, Any]:
    return {
        "id": row["id"],
        "short_code": row["short_code"],
        "clicked_at": row["clicked_at"],
        "client_ip": row["client_ip"],
        "user_agent": row["user_agent"],
        "referer": row["referer"],
        "accept_language": row["accept_language"],
        "source": row["source"],
    }


def list_click_events(conn: sqlite3.Connection, short_code: str, limit: int = CLICK_HISTORY_LIMIT) -> list[dict[str, Any]]:
    rows = conn.execute(
        """
        SELECT id, short_code, clicked_at, client_ip, user_agent, referer, accept_language, source
        FROM click_events
        WHERE short_code = ?
        ORDER BY clicked_at DESC, id DESC
        LIMIT ?
        """,
        (short_code, limit),
    ).fetchall()
    return [click_row_to_dict(row) for row in rows]


def row_to_dict(row: sqlite3.Row, click_history: Optional[list[dict[str, Any]]] = None) -> dict[str, Any]:
    try:
        creation_log = json.loads(row["creation_log"] or "[]")
    except json.JSONDecodeError:
        creation_log = []

    return {
        "code": row["code"],
        "long_url": row["long_url"],
        "short_url": row["short_url"],
        "source_prompt": row["source_prompt"],
        "created_at": row["created_at"],
        "clicks": row["clicks"],
        "creation_log": creation_log,
        "click_history": click_history or [],
    }


def metric_row_to_dict(row: sqlite3.Row) -> dict[str, Any]:
    keys = set(row.keys())
    try:
        trace_log = json.loads(row["trace_log"] or "[]") if "trace_log" in keys else []
    except json.JSONDecodeError:
        trace_log = []

    return {
        "id": row["id"],
        "run_id": row["run_id"],
        "created_at": row["created_at"],
        "prompt": row["prompt_text"] if "prompt_text" in keys else "",
        "output": row["output_text"] if "output_text" in keys else "",
        "trace": trace_log,
        "intent": row["intent"],
        "selected_tool": row["selected_tool"],
        "risk": row["risk"],
        "success": bool(row["success"]) and row["safe_stop_count"] == 0,
        "approval_required": bool(row["approval_required"]),
        "retry_count": row["retry_count"],
        "rollback_count": row["rollback_count"],
        "safe_stop_count": row["safe_stop_count"],
        "end_to_end_latency_ms": row["end_to_end_latency_ms"],
    }


def list_urls() -> list[dict[str, Any]]:
    init_db()
    with connect() as conn:
        rows = conn.execute(
            "SELECT code, long_url, short_url, source_prompt, created_at, clicks, creation_log FROM urls ORDER BY created_at DESC"
        ).fetchall()
        records = [
            row_to_dict(row, list_click_events(conn, row["code"]))
            for row in rows
        ]
    return records


def record_agent_metric(
    orchestration: dict[str, Any],
    prompt_text: str = "",
    output_text: str = "",
    trace_log: Optional[list[dict[str, str]]] = None,
) -> None:
    """MCP-style audit tool: persist one reliability metrics row for an agent run."""
    init_db()
    metrics = orchestration.get("metrics", {}).get("this_run", {})
    trace_json = json.dumps(trace_log or [], indent=2)[:TRACE_VALUE_LIMIT]
    with connect() as conn:
        conn.execute(
            """
            INSERT OR IGNORE INTO agent_metrics (
                run_id, created_at, prompt_text, output_text, trace_log,
                intent, selected_tool, risk, success, approval_required,
                retry_count, rollback_count, safe_stop_count, end_to_end_latency_ms
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                orchestration.get("run_id", ""),
                orchestration.get("created_at", datetime.now(timezone.utc).isoformat()),
                clean_client_value(prompt_text, PROMPT_VALUE_LIMIT),
                clean_client_value(output_text, OUTPUT_VALUE_LIMIT),
                trace_json,
                clean_client_value(orchestration.get("intent"), 80),
                clean_client_value(orchestration.get("selected_tool"), 80),
                clean_client_value(orchestration.get("risk"), 40),
                1 if metrics.get("success", True) else 0,
                1 if orchestration.get("approval_required") else 0,
                int(metrics.get("retry_count", 0)),
                int(metrics.get("rollback_count", 0)),
                int(metrics.get("safe_stop_count", 0)),
                float(metrics.get("end_to_end_latency_ms", 0)),
            ),
        )


def list_agent_metrics(limit: int = 25) -> list[dict[str, Any]]:
    init_db()
    bounded_limit = max(1, min(limit, 100))
    with connect() as conn:
        rows = conn.execute(
            """
            SELECT id, run_id, created_at, prompt_text, output_text, trace_log,
                   intent, selected_tool, risk, success, approval_required,
                   retry_count, rollback_count, safe_stop_count, end_to_end_latency_ms
            FROM agent_metrics
            ORDER BY created_at DESC, id DESC
            LIMIT ?
            """,
            (bounded_limit,),
        ).fetchall()
    return [metric_row_to_dict(row) for row in rows]


def get_agent_metrics_summary() -> dict[str, Any]:
    init_db()
    with connect() as conn:
        row = conn.execute(
            """
            SELECT
                COUNT(*) AS total_runs,
                COALESCE(SUM(CASE WHEN success = 1 AND safe_stop_count = 0 THEN 1 ELSE 0 END), 0) AS successful_runs,
                COALESCE(SUM(retry_count), 0) AS retry_count,
                COALESCE(SUM(rollback_count), 0) AS rollback_count,
                COALESCE(SUM(safe_stop_count), 0) AS safe_stop_count,
                COALESCE(AVG(end_to_end_latency_ms), 0) AS avg_latency_ms,
                COALESCE(MAX(end_to_end_latency_ms), 0) AS max_latency_ms
            FROM agent_metrics
            """
        ).fetchone()
        recent = conn.execute(
            """
            SELECT id, run_id, created_at, prompt_text, output_text, trace_log,
                   intent, selected_tool, risk, success, approval_required,
                   retry_count, rollback_count, safe_stop_count, end_to_end_latency_ms
            FROM agent_metrics
            ORDER BY created_at DESC, id DESC
            LIMIT 10
            """
        ).fetchall()

    total_runs = row["total_runs"]
    successful_runs = row["successful_runs"]
    unsuccessful_runs = total_runs - successful_runs
    success_rate = (successful_runs / total_runs * 100) if total_runs else 0
    return {
        "tracked": [
            "success_rate",
            "unsuccessful_run_count",
            "retry_count",
            "rollback_count",
            "safe_stop_count",
            "max_latency_ms",
            "end_to_end_latency_ms",
        ],
        "summary": {
            "total_runs": total_runs,
            "successful_runs": successful_runs,
            "unsuccessful_runs": unsuccessful_runs,
            "success_rate": round(success_rate, 1),
            "retry_count": row["retry_count"],
            "rollback_count": row["rollback_count"],
            "safe_stop_count": row["safe_stop_count"],
            "avg_latency_ms": round(row["avg_latency_ms"], 2),
            "max_latency_ms": round(row["max_latency_ms"], 2),
        },
        "recent_runs": [metric_row_to_dict(metric_row) for metric_row in recent],
    }


def list_unsuccessful_prompt_groups(limit: int = 20, events_per_group: int = 5) -> list[dict[str, Any]]:
    init_db()
    bounded_limit = max(1, min(limit, 50))
    bounded_events = max(1, min(events_per_group, 10))
    with connect() as conn:
        group_rows = conn.execute(
            """
            SELECT prompt_text, intent, selected_tool, risk,
                   COUNT(*) AS attempts,
                   MIN(created_at) AS first_seen,
                   MAX(created_at) AS last_seen
            FROM agent_metrics
            WHERE success = 0 OR safe_stop_count > 0
            GROUP BY prompt_text, intent, selected_tool, risk
            ORDER BY last_seen DESC
            LIMIT ?
            """,
            (bounded_limit,),
        ).fetchall()

        groups = []
        for group_row in group_rows:
            event_rows = conn.execute(
                """
                SELECT id, run_id, created_at, prompt_text, output_text, trace_log,
                       intent, selected_tool, risk, success, approval_required,
                       retry_count, rollback_count, safe_stop_count, end_to_end_latency_ms
                FROM agent_metrics
                WHERE (success = 0 OR safe_stop_count > 0)
                  AND prompt_text = ?
                  AND intent = ?
                  AND selected_tool = ?
                  AND risk = ?
                ORDER BY created_at DESC, id DESC
                LIMIT ?
                """,
                (
                    group_row["prompt_text"],
                    group_row["intent"],
                    group_row["selected_tool"],
                    group_row["risk"],
                    bounded_events,
                ),
            ).fetchall()
            events = [metric_row_to_dict(event_row) for event_row in event_rows]
            prompt = group_row["prompt_text"] or "(prompt not captured for older run)"
            group_key = hashlib.sha1(
                f"{prompt}:{group_row['intent']}:{group_row['selected_tool']}:{group_row['risk']}".encode("utf-8")
            ).hexdigest()[:12]
            groups.append(
                {
                    "group_key": f"fail-{group_key}",
                    "prompt": prompt,
                    "intent": group_row["intent"],
                    "selected_tool": group_row["selected_tool"],
                    "risk": group_row["risk"],
                    "attempts": group_row["attempts"],
                    "first_seen": group_row["first_seen"],
                    "last_seen": group_row["last_seen"],
                    "latest_output": events[0]["output"] if events else "",
                    "events": events,
                }
            )
    return groups


def sanitize_code(value: str) -> str:
    code = re.sub(r"[^a-z0-9-]", "-", value.lower())
    code = re.sub(r"-+", "-", code).strip("-")
    return code[:32]


def generate_short_code(long_url: str, alias: Optional[str] = None) -> str:
    init_db()
    base = sanitize_code(alias or "")
    if not base:
        digest = hashlib.sha256(long_url.encode("utf-8")).hexdigest()[:7]
        base = f"url-{digest}"

    candidate = base
    suffix = 2
    with connect() as conn:
        while conn.execute("SELECT 1 FROM urls WHERE code = ?", (candidate,)).fetchone():
            candidate = f"{base[:24]}-{suffix}"
            suffix += 1

    return candidate


def shorten_url(long_url: str, alias: Optional[str], source_prompt: str, base_url: str) -> dict[str, Any]:
    """MCP-style tool: generate a short URL and persist the mapping."""
    init_db()
    with connect() as conn:
        existing = conn.execute(
            "SELECT code, long_url, short_url, source_prompt, created_at, clicks, creation_log FROM urls WHERE long_url = ?",
            (long_url,),
        ).fetchone()
        if existing:
            return {"created": False, "record": row_to_dict(existing, list_click_events(conn, existing["code"]))}

        code = generate_short_code(long_url, alias)
        short_url = f"{base_url}/r/{code}"
        created_at = datetime.now(timezone.utc).isoformat()
        conn.execute(
            """
            INSERT INTO urls (code, long_url, short_url, source_prompt, created_at, clicks)
            VALUES (?, ?, ?, ?, ?, 0)
            """,
            (code, long_url, short_url, source_prompt, created_at),
        )
        row = conn.execute(
            "SELECT code, long_url, short_url, source_prompt, created_at, clicks, creation_log FROM urls WHERE code = ?",
            (code,),
        ).fetchone()

    with connect() as conn:
        click_history = list_click_events(conn, row["code"])
    return {"created": True, "record": row_to_dict(row, click_history)}


def lookup_url(short_code: str) -> Optional[dict[str, Any]]:
    """MCP-style tool: resolve a short code to its destination."""
    init_db()
    with connect() as conn:
        row = conn.execute(
            "SELECT code, long_url, short_url, source_prompt, created_at, clicks, creation_log FROM urls WHERE code = ?",
            (short_code,),
        ).fetchone()
        if not row:
            return None
        click_history = list_click_events(conn, row["code"])
        return row_to_dict(row, click_history)


def get_url_analytics(short_code: str) -> Optional[dict[str, Any]]:
    """MCP-style tool: return click analytics for a short code."""
    return lookup_url(short_code)


def record_clicks(
    short_code: str,
    count: int = 1,
    client_info: Optional[dict[str, str]] = None,
    source: str = "redirect",
) -> Optional[dict[str, Any]]:
    """MCP-style helper: increment analytics and append click history rows."""
    init_db()
    bounded_count = max(1, min(count, 25))
    info = normalize_client_info(client_info)
    with connect() as conn:
        row = conn.execute("SELECT clicks FROM urls WHERE code = ?", (short_code,)).fetchone()
        if not row:
            return None
        for _ in range(bounded_count):
            conn.execute(
                """
                INSERT INTO click_events (
                    short_code, clicked_at, client_ip, user_agent, referer, accept_language, source
                )
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    short_code,
                    datetime.now(timezone.utc).isoformat(),
                    info["client_ip"],
                    info["user_agent"],
                    info["referer"],
                    info["accept_language"],
                    clean_client_value(source, 40),
                ),
            )
        conn.execute(
            "UPDATE urls SET clicks = clicks + ? WHERE code = ?",
            (bounded_count, short_code),
        )
    return lookup_url(short_code)


def simulate_redirect(short_code: str, count: int = 1) -> Optional[dict[str, Any]]:
    """MCP-style tool: increment click analytics without leaving the app."""
    return record_clicks(
        short_code,
        count,
        {
            "client_ip": "local",
            "user_agent": "Agent simulator",
            "referer": "prompt",
            "accept_language": "",
        },
        "simulation",
    )


def record_redirect(short_code: str, client_info: Optional[dict[str, str]] = None) -> Optional[dict[str, Any]]:
    """MCP-style tool used by the /r/{code} route."""
    return record_clicks(short_code, 1, client_info, "redirect")


def set_url_creation_log(short_code: str, creation_log: list[dict[str, str]]) -> None:
    """MCP-style audit tool: attach the creation trace to a URL record."""
    init_db()
    with connect() as conn:
        conn.execute(
            "UPDATE urls SET creation_log = ? WHERE code = ?",
            (json.dumps(creation_log, indent=2), short_code),
        )


def clear_history() -> None:
    init_db()
    with connect() as conn:
        conn.execute("DELETE FROM click_events")
        conn.execute("DELETE FROM urls")


def clear_agent_metrics() -> None:
    init_db()
    with connect() as conn:
        conn.execute("DELETE FROM agent_metrics")


def clear_unsuccessful_prompt_history() -> None:
    init_db()
    with connect() as conn:
        conn.execute("DELETE FROM agent_metrics WHERE success = 0 OR safe_stop_count > 0")


init_db()
