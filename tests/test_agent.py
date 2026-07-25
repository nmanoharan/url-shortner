import io
import sys
import tempfile
import unittest
from http import HTTPStatus
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
BACKEND_DIR = PROJECT_ROOT / "backend"
sys.path.insert(0, str(BACKEND_DIR))

import agent  # noqa: E402
import mcp_tools  # noqa: E402
from server import DOC_LINKS, UrlShortenerHandler  # noqa: E402
from orchestrator import get_orchestration_overview  # noqa: E402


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
        self.assertEqual(len(mcp_tools.list_urls()), 1)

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


if __name__ == "__main__":
    unittest.main()
