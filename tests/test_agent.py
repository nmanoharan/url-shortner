import io
import sqlite3
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from http import HTTPStatus
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
BACKEND_DIR = PROJECT_ROOT / "backend"
sys.path.insert(0, str(BACKEND_DIR))

import agent  # noqa: E402
import mcp_tools  # noqa: E402
from server import DOC_LINKS, UrlShortenerHandler, record_validation_metric_evidence  # noqa: E402
from orchestrator import build_prompt_orchestration, get_orchestration_overview  # noqa: E402
from validation import parse_unittest_count  # noqa: E402


BASE_URL = "http://127.0.0.1:8000"


class AgentToolFlowTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.original_db_path = mcp_tools.DB_PATH
        mcp_tools.DB_PATH = Path(self.temp_dir.name) / "url_shortener_test.db"
        mcp_tools.init_db()

    def tearDown(self) -> None:
        mcp_tools.DB_PATH = self.original_db_path
        self.temp_dir.cleanup()

    def test_create_lookup_and_creation_log(self) -> None:
        created = agent.run_url_agent("Shorten https://openai.com as openai", BASE_URL)

        self.assertIn("/r/openai", created.output)
        self.assertEqual(created.copy_url, f"{BASE_URL}/r/openai")
        self.assertEqual(created.orchestration["intent"], "create_url")
        self.assertEqual(created.orchestration["selected_tool"], "shorten_url")

        history = mcp_tools.list_urls()
        self.assertEqual(len(history), 1)
        self.assertEqual(history[0]["code"], "openai")
        self.assertEqual(history[0]["long_url"], "https://openai.com")
        self.assertEqual(history[0]["creation_log"][0]["step"], "Reason")

        lookup = agent.run_url_agent("Where does openai go?", BASE_URL)
        self.assertIn("https://openai.com", lookup.output)
        self.assertEqual(lookup.orchestration["intent"], "lookup")

    def test_plural_click_simulation_records_click_rows(self) -> None:
        agent.run_url_agent("Shorten https://openai.com as openai", BASE_URL)

        simulated = agent.run_url_agent("Simulate 3 clicks for openai", BASE_URL)

        self.assertIn("Recorded 3 simulated clicks", simulated.output)
        self.assertEqual(simulated.orchestration["intent"], "simulate_clicks")
        self.assertEqual(simulated.history[0]["clicks"], 3)
        self.assertEqual(len(simulated.history[0]["click_history"]), 3)
        self.assertEqual(simulated.history[0]["click_history"][0]["source"], "simulation")

    def test_redirect_records_basic_client_info(self) -> None:
        agent.run_url_agent("Shorten https://openai.com as openai", BASE_URL)

        record = mcp_tools.record_redirect(
            "openai",
            {
                "client_ip": "127.0.0.1",
                "user_agent": "SmokeTest/1.0",
                "referer": "local",
                "accept_language": "en-US",
            },
        )

        self.assertIsNotNone(record)
        self.assertEqual(record["clicks"], 1)
        click = record["click_history"][0]
        self.assertEqual(click["client_ip"], "127.0.0.1")
        self.assertEqual(click["user_agent"], "SmokeTest/1.0")
        self.assertEqual(click["referer"], "local")
        self.assertEqual(click["accept_language"], "en-US")
        self.assertEqual(click["source"], "redirect")

    def test_clear_history_prompt_safe_stops_without_deleting(self) -> None:
        agent.run_url_agent("Shorten https://openai.com as openai", BASE_URL)

        blocked = agent.run_url_agent("Clear history", BASE_URL)

        self.assertIn("approval", blocked.output.lower())
        self.assertTrue(blocked.orchestration["approval_required"])
        self.assertTrue(blocked.orchestration["safe_stop"])
        self.assertFalse(blocked.orchestration["metrics"]["this_run"]["success"])
        self.assertEqual(len(mcp_tools.list_urls()), 1)

        groups = mcp_tools.list_unsuccessful_prompt_groups()
        self.assertEqual(len(groups), 1)
        self.assertEqual(groups[0]["intent"], "clear_history")
        self.assertEqual(groups[0]["events"][0]["safe_stop_count"], 1)

    def test_agent_metrics_are_persisted_and_summarized(self) -> None:
        agent.run_url_agent("Shorten https://openai.com as openai", BASE_URL)
        agent.run_url_agent("Clear history", BASE_URL)

        metrics = mcp_tools.get_agent_metrics_summary()

        self.assertEqual(metrics["summary"]["total_runs"], 2)
        self.assertEqual(metrics["summary"]["successful_runs"], 1)
        self.assertEqual(metrics["summary"]["unsuccessful_runs"], 1)
        self.assertEqual(metrics["summary"]["success_rate"], 50.0)
        self.assertEqual(metrics["summary"]["safe_stop_count"], 1)
        self.assertEqual(metrics["summary"]["retry_count"], 0)
        self.assertEqual(metrics["summary"]["rollback_count"], 0)
        self.assertGreaterEqual(metrics["summary"]["avg_latency_ms"], 0)
        self.assertIn("max_latency_ms", metrics["tracked"])
        self.assertNotIn("mttr_minutes", metrics["tracked"])
        self.assertEqual(metrics["recent_runs"][0]["intent"], "clear_history")
        self.assertFalse(metrics["recent_runs"][0]["success"])
        self.assertTrue(metrics["recent_runs"][0]["approval_required"])

    def test_invalid_create_prompt_is_tracked_as_unsuccessful(self) -> None:
        invalid = agent.run_url_agent("Shorten banana as lunch", BASE_URL)
        agent.run_url_agent("Shorten banana as lunch", BASE_URL)

        self.assertIn("no valid destination url", invalid.output.lower())
        self.assertFalse(invalid.orchestration["metrics"]["this_run"]["success"])
        self.assertEqual(len(mcp_tools.list_urls()), 0)

        metrics = mcp_tools.get_agent_metrics_summary()

        self.assertEqual(metrics["summary"]["total_runs"], 2)
        self.assertEqual(metrics["summary"]["successful_runs"], 0)
        self.assertEqual(metrics["summary"]["unsuccessful_runs"], 2)
        self.assertEqual(metrics["summary"]["success_rate"], 0)
        self.assertFalse(metrics["recent_runs"][0]["success"])
        self.assertEqual(metrics["recent_runs"][0]["intent"], "create_url")

        groups = mcp_tools.list_unsuccessful_prompt_groups()

        self.assertEqual(len(groups), 1)
        self.assertEqual(groups[0]["prompt"], "Shorten banana as lunch")
        self.assertEqual(groups[0]["attempts"], 2)
        self.assertIn("no valid destination url", groups[0]["latest_output"].lower())
        self.assertEqual(len(groups[0]["events"]), 2)
        self.assertEqual(groups[0]["events"][0]["intent"], "create_url")
        self.assertEqual(groups[0]["events"][0]["trace"][0]["step"], "Reason")

    def test_metrics_and_unsuccessful_history_can_be_cleared_separately(self) -> None:
        agent.run_url_agent("Shorten https://openai.com as openai", BASE_URL)
        agent.run_url_agent("Shorten banana as lunch", BASE_URL)

        metrics = mcp_tools.get_agent_metrics_summary()

        self.assertEqual(metrics["summary"]["total_runs"], 2)
        self.assertEqual(metrics["summary"]["successful_runs"], 1)
        self.assertEqual(metrics["summary"]["unsuccessful_runs"], 1)
        self.assertEqual(len(mcp_tools.list_urls()), 1)

        mcp_tools.clear_unsuccessful_prompt_history()
        metrics = mcp_tools.get_agent_metrics_summary()

        self.assertEqual(metrics["summary"]["total_runs"], 1)
        self.assertEqual(metrics["summary"]["successful_runs"], 1)
        self.assertEqual(metrics["summary"]["unsuccessful_runs"], 0)
        self.assertEqual(mcp_tools.list_unsuccessful_prompt_groups(), [])
        self.assertEqual(len(mcp_tools.list_urls()), 1)

        mcp_tools.clear_agent_metrics()
        metrics = mcp_tools.get_agent_metrics_summary()

        self.assertEqual(metrics["summary"]["total_runs"], 0)
        self.assertEqual(metrics["summary"]["successful_runs"], 0)
        self.assertEqual(metrics["summary"]["unsuccessful_runs"], 0)
        self.assertEqual(len(mcp_tools.list_urls()), 1)

    def test_retry_metric_can_be_audited_from_transient_system_failure(self) -> None:
        attempts = 0
        retry_count = 0
        result = None

        def flaky_create() -> dict:
            nonlocal attempts
            attempts += 1
            if attempts == 1:
                raise sqlite3.OperationalError("simulated transient SQLite lock")
            return mcp_tools.shorten_url(
                "https://retry.example",
                "retry-demo",
                "System retry probe",
                BASE_URL,
            )

        for _ in range(3):
            try:
                result = flaky_create()
                break
            except sqlite3.OperationalError:
                retry_count += 1

        self.assertIsNotNone(result)
        self.assertEqual(result["record"]["code"], "retry-demo")
        self.assertEqual(retry_count, 1)

        orchestration = build_prompt_orchestration(
            "System retry probe",
            "system_retry_probe",
            "shorten_url",
            "medium",
            retry_count=retry_count,
        )
        mcp_tools.record_agent_metric(
            orchestration,
            prompt_text="System retry probe",
            output_text="Transient SQLite lock recovered after one retry.",
            trace_log=[
                {"step": "Act", "title": "shorten_url", "detail": "First attempt raised sqlite3.OperationalError."},
                {"step": "Observe", "title": "Retry succeeded", "detail": "Second attempt created retry-demo."},
            ],
        )

        metrics = mcp_tools.get_agent_metrics_summary()

        self.assertEqual(metrics["summary"]["total_runs"], 1)
        self.assertEqual(metrics["summary"]["successful_runs"], 1)
        self.assertEqual(metrics["summary"]["retry_count"], 1)
        self.assertEqual(metrics["summary"]["rollback_count"], 0)
        self.assertEqual(metrics["recent_runs"][0]["intent"], "system_retry_probe")

    def test_rollback_metric_can_be_audited_after_failed_sqlite_transaction(self) -> None:
        created_at = datetime.now(timezone.utc).isoformat()

        with self.assertRaises(sqlite3.IntegrityError):
            with mcp_tools.connect() as conn:
                conn.execute(
                    """
                    INSERT INTO urls (code, long_url, short_url, source_prompt, created_at, clicks)
                    VALUES (?, ?, ?, ?, ?, 0)
                    """,
                    (
                        "rollback-probe",
                        "https://rollback.example",
                        f"{BASE_URL}/r/rollback-probe",
                        "System rollback probe",
                        created_at,
                    ),
                )
                conn.execute(
                    """
                    INSERT INTO urls (code, long_url, short_url, source_prompt, created_at, clicks)
                    VALUES (?, ?, ?, ?, ?, 0)
                    """,
                    (
                        "rollback-probe",
                        "https://duplicate.example",
                        f"{BASE_URL}/r/rollback-probe",
                        "System rollback probe duplicate",
                        created_at,
                    ),
                )

        self.assertIsNone(mcp_tools.lookup_url("rollback-probe"))

        orchestration = build_prompt_orchestration(
            "System rollback probe",
            "system_rollback_probe",
            "shorten_url",
            "medium",
            success=False,
            rollback_count=1,
        )
        mcp_tools.record_agent_metric(
            orchestration,
            prompt_text="System rollback probe",
            output_text="SQLite rejected duplicate primary key and rolled back the partial write.",
            trace_log=[
                {"step": "Act", "title": "insert url", "detail": "Inserted rollback-probe inside a transaction."},
                {"step": "Observe", "title": "Rollback", "detail": "Duplicate key raised IntegrityError; rollback-probe was not persisted."},
            ],
        )

        metrics = mcp_tools.get_agent_metrics_summary()

        self.assertEqual(metrics["summary"]["total_runs"], 1)
        self.assertEqual(metrics["summary"]["successful_runs"], 0)
        self.assertEqual(metrics["summary"]["unsuccessful_runs"], 1)
        self.assertEqual(metrics["summary"]["retry_count"], 0)
        self.assertEqual(metrics["summary"]["rollback_count"], 1)
        self.assertFalse(metrics["recent_runs"][0]["success"])
        self.assertEqual(metrics["recent_runs"][0]["intent"], "system_rollback_probe")

    def test_validation_evidence_updates_assignment_metrics(self) -> None:
        validation = {
            "duration_ms": 25.5,
            "summary": {"status": "passed"},
            "checks": [{"id": "unit_tests", "status": "passed"}],
        }

        evidence = record_validation_metric_evidence(validation)
        metrics = mcp_tools.get_agent_metrics_summary()

        self.assertEqual(len(evidence), 2)
        self.assertEqual(metrics["summary"]["total_runs"], 2)
        self.assertEqual(metrics["summary"]["successful_runs"], 2)
        self.assertEqual(metrics["summary"]["retry_count"], 1)
        self.assertEqual(metrics["summary"]["rollback_count"], 1)
        self.assertEqual(metrics["summary"]["unsuccessful_runs"], 0)

    def test_orchestration_overview_contains_parallel_sync_and_scenarios(self) -> None:
        overview = get_orchestration_overview()

        self.assertIn("dependency_graph", overview)
        self.assertEqual(
            overview["dependency_graph"]["parallel_paths"][0]["synchronizes_at"],
            "release_readiness",
        )
        self.assertIn("greenfield", overview["scenarios"])
        self.assertIn("brownfield", overview["scenarios"])
        self.assertIn("ambiguous", overview["scenarios"])


class ServerDocsTests(unittest.TestCase):
    def make_handler(self) -> UrlShortenerHandler:
        handler = object.__new__(UrlShortenerHandler)
        handler.wfile = io.BytesIO()
        handler.status = None
        handler.headers_sent = {}

        def send_response(status: HTTPStatus) -> None:
            handler.status = status

        def send_header(name: str, value: str) -> None:
            handler.headers_sent[name] = value

        def end_headers() -> None:
            return None

        def send_error(status: HTTPStatus) -> None:
            handler.status = status

        handler.send_response = send_response
        handler.send_header = send_header
        handler.end_headers = end_headers
        handler.send_error = send_error
        return handler

    def test_docs_api_and_markdown_routes(self) -> None:
        handler = self.make_handler()

        self.assertIn("API Docs", {doc["title"] for doc in DOC_LINKS})
        handler.serve_doc("api.md")

        self.assertEqual(handler.status, HTTPStatus.OK)
        self.assertEqual(handler.headers_sent["Content-Type"], "text/markdown; charset=utf-8")
        self.assertIn("# API Contract", handler.wfile.getvalue().decode("utf-8"))

    def test_unknown_doc_is_not_served(self) -> None:
        handler = self.make_handler()

        handler.serve_doc("../README.md")

        self.assertEqual(handler.status, HTTPStatus.NOT_FOUND)


class ValidationHelperTests(unittest.TestCase):
    def test_parse_unittest_count(self) -> None:
        self.assertEqual(parse_unittest_count("Ran 11 tests in 0.052s\n\nOK"), 11)
        self.assertEqual(parse_unittest_count("no test count here"), 0)


if __name__ == "__main__":
    unittest.main()
