import os
import re
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from time import perf_counter
from typing import Optional


ROOT_DIR = Path(__file__).resolve().parents[1]
VALIDATION_TIMEOUT_SECONDS = 90
PYTHON_FILES = (
    "backend/server.py",
    "backend/agent.py",
    "backend/mcp_tools.py",
    "backend/models.py",
    "backend/orchestrator.py",
    "backend/validation.py",
    "tests/test_agent.py",
)


def parse_unittest_count(output: str) -> int:
    match = re.search(r"\bRan\s+(\d+)\s+tests?\b", output)
    return int(match.group(1)) if match else 0


def output_tail(value: str, limit: int = 4000) -> str:
    if len(value) <= limit:
        return value
    return value[-limit:]


def command_display(command: list[str]) -> str:
    return " ".join(command)


def run_command(
    check_id: str,
    name: str,
    command: list[str],
    description: str,
    root_dir: Path,
    executable_required: Optional[str] = None,
) -> dict:
    if executable_required and not shutil.which(executable_required):
        return {
            "id": check_id,
            "name": name,
            "description": description,
            "command": command_display(command),
            "status": "skipped",
            "duration_ms": 0,
            "summary": f"{executable_required} was not found on PATH.",
            "output": "",
        }

    started = perf_counter()
    env = os.environ.copy()
    env["PYTHONPYCACHEPREFIX"] = str(Path(tempfile.gettempdir()) / "url_shortener_pycache")

    try:
        completed = subprocess.run(
            command,
            cwd=root_dir,
            env=env,
            text=True,
            capture_output=True,
            timeout=VALIDATION_TIMEOUT_SECONDS,
            check=False,
        )
        combined_output = "\n".join(
            part for part in (completed.stdout.strip(), completed.stderr.strip()) if part
        )
        status = "passed" if completed.returncode == 0 else "failed"
        summary = "Completed successfully." if status == "passed" else f"Exited with code {completed.returncode}."
        return {
            "id": check_id,
            "name": name,
            "description": description,
            "command": command_display(command),
            "status": status,
            "duration_ms": round((perf_counter() - started) * 1000, 2),
            "summary": summary,
            "output": output_tail(combined_output),
        }
    except subprocess.TimeoutExpired as exc:
        combined_output = "\n".join(
            part for part in ((exc.stdout or "").strip(), (exc.stderr or "").strip()) if part
        )
        return {
            "id": check_id,
            "name": name,
            "description": description,
            "command": command_display(command),
            "status": "failed",
            "duration_ms": round((perf_counter() - started) * 1000, 2),
            "summary": f"Timed out after {VALIDATION_TIMEOUT_SECONDS} seconds.",
            "output": output_tail(combined_output),
        }
    except OSError as exc:
        return {
            "id": check_id,
            "name": name,
            "description": description,
            "command": command_display(command),
            "status": "failed",
            "duration_ms": round((perf_counter() - started) * 1000, 2),
            "summary": str(exc),
            "output": "",
        }


def run_validation_suite(root_dir: Path = ROOT_DIR) -> dict:
    started_at = datetime.now(timezone.utc).isoformat()
    started = perf_counter()
    python_compile_command = [sys.executable, "-m", "py_compile", *PYTHON_FILES]
    unit_test_command = [sys.executable, "-m", "unittest", "discover", "-s", "tests"]

    checks = [
        run_command(
            "python_compile",
            "Python compile",
            python_compile_command,
            "Compile backend and test files.",
            root_dir,
        ),
        run_command(
            "unit_tests",
            "Unit tests",
            unit_test_command,
            "Run the full Python unittest suite.",
            root_dir,
        ),
        run_command(
            "javascript_syntax",
            "JavaScript syntax",
            ["node", "--check", "public/app.js"],
            "Check browser JavaScript syntax.",
            root_dir,
            executable_required="node",
        ),
        run_command(
            "git_diff_check",
            "Git diff whitespace",
            ["git", "diff", "--check"],
            "Detect whitespace errors before commit.",
            root_dir,
            executable_required="git",
        ),
    ]

    passed_checks = sum(1 for check in checks if check["status"] == "passed")
    failed_checks = sum(1 for check in checks if check["status"] == "failed")
    skipped_checks = sum(1 for check in checks if check["status"] == "skipped")
    runnable_checks = passed_checks + failed_checks

    unit_check = next((check for check in checks if check["id"] == "unit_tests"), None)
    total_tests = parse_unittest_count(unit_check["output"]) if unit_check else 0
    passed_tests = total_tests if unit_check and unit_check["status"] == "passed" else 0

    return {
        "started_at": started_at,
        "finished_at": datetime.now(timezone.utc).isoformat(),
        "duration_ms": round((perf_counter() - started) * 1000, 2),
        "summary": {
            "status": "passed" if failed_checks == 0 else "failed",
            "production_ready": failed_checks == 0 and skipped_checks == 0,
            "passed_checks": passed_checks,
            "failed_checks": failed_checks,
            "skipped_checks": skipped_checks,
            "total_checks": len(checks),
            "runnable_checks": runnable_checks,
            "passed_tests": passed_tests,
            "total_tests": total_tests,
        },
        "checks": checks,
    }
