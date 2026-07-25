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


init_db()
