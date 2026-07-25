import json
import mimetypes
import os
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlparse

from agent import run_url_agent
from mcp_tools import clear_history, list_urls, record_redirect
from orchestrator import get_orchestration_overview


ROOT_DIR = Path(__file__).resolve().parents[1]
PUBLIC_DIR = ROOT_DIR / "public"
DOCS_DIR = ROOT_DIR / "docs"
HOST = "127.0.0.1"
PORT = int(os.environ.get("PORT", "8000"))

DOC_LINKS = [
    {
        "slug": "architecture.md",
        "title": "Architecture",
        "description": "Components, orchestration model, control flow, guardrails, metrics, and design decisions.",
    },
    {
        "slug": "scenarios.md",
        "title": "Use Cases",
        "description": "Greenfield, brownfield, and ambiguous scenarios with decomposition and validation.",
    },
    {
        "slug": "testing.md",
        "title": "Testing",
        "description": "Automated tests, syntax checks, manual smoke test, validation matrix, risks, and trade-offs.",
    },
    {
        "slug": "api.md",
        "title": "API Docs",
        "description": "Request and response contract for agent, history, orchestration, clear, and redirect endpoints.",
    },
    {
        "slug": "final-summary.md",
        "title": "Final Summary",
        "description": "Plan, rationale, artifacts, risks, validation, assumptions, limitations, and resubmission readiness.",
    },
]
DOC_SLUGS = {doc["slug"] for doc in DOC_LINKS}


class UrlShortenerHandler(BaseHTTPRequestHandler):
    server_version = "AgenticURLShortener/1.0"

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        path = unquote(parsed.path)

        if path == "/":
            self.serve_static(PUBLIC_DIR / "index.html")
            return

        if path == "/api/history":
            self.send_json({"history": list_urls()})
            return

        if path == "/api/orchestration":
            self.send_json(get_orchestration_overview())
            return

        if path == "/api/docs":
            self.send_json({"docs": DOC_LINKS})
            return

        if path.startswith("/docs/"):
            self.serve_doc(path.removeprefix("/docs/").strip("/"))
            return

        if path.startswith("/r/"):
            code = path.removeprefix("/r/").strip("/")
            record = record_redirect(code, self.client_info())
            if not record:
                self.send_json({"error": f'Short code "{code}" was not found.'}, HTTPStatus.NOT_FOUND)
                return
            self.send_response(HTTPStatus.FOUND)
            self.send_header("Location", record["long_url"])
            self.end_headers()
            return

        self.serve_static(PUBLIC_DIR / path.lstrip("/"))

    def serve_doc(self, slug: str) -> None:
        if slug not in DOC_SLUGS:
            self.send_error(HTTPStatus.NOT_FOUND)
            return

        file_path = DOCS_DIR / slug
        try:
            resolved = file_path.resolve()
            resolved.relative_to(DOCS_DIR.resolve())
        except ValueError:
            self.send_error(HTTPStatus.FORBIDDEN)
            return

        if not resolved.exists() or not resolved.is_file():
            self.send_error(HTTPStatus.NOT_FOUND)
            return

        body = resolved.read_bytes()
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", "text/markdown; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self) -> None:
        parsed = urlparse(self.path)

        if parsed.path == "/api/agent":
            body = self.read_json()
            prompt = str(body.get("prompt", ""))
            response = run_url_agent(prompt, self.base_url())
            self.send_json(response.to_dict())
            return

        if parsed.path == "/api/history/clear":
            clear_history()
            self.send_json({"history": []})
            return

        self.send_json({"error": "Endpoint not found."}, HTTPStatus.NOT_FOUND)

    def read_json(self) -> dict:
        length = int(self.headers.get("Content-Length", "0"))
        if length == 0:
            return {}
        raw = self.rfile.read(length).decode("utf-8")
        return json.loads(raw or "{}")

    def send_json(self, payload: dict, status: HTTPStatus = HTTPStatus.OK) -> None:
        body = json.dumps(payload, indent=2).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def serve_static(self, file_path: Path) -> None:
        try:
            resolved = file_path.resolve()
            resolved.relative_to(PUBLIC_DIR.resolve())
        except ValueError:
            self.send_error(HTTPStatus.FORBIDDEN)
            return

        if not resolved.exists() or not resolved.is_file():
            self.send_error(HTTPStatus.NOT_FOUND)
            return

        content_type = mimetypes.guess_type(resolved.name)[0] or "application/octet-stream"
        body = resolved.read_bytes()
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def base_url(self) -> str:
        host = self.headers.get("Host", f"{HOST}:{PORT}")
        return f"http://{host}"

    def client_info(self) -> dict[str, str]:
        forwarded_for = self.headers.get("X-Forwarded-For", "")
        client_ip = forwarded_for.split(",")[0].strip() if forwarded_for else self.client_address[0]
        return {
            "client_ip": client_ip,
            "user_agent": self.headers.get("User-Agent", ""),
            "referer": self.headers.get("Referer", ""),
            "accept_language": self.headers.get("Accept-Language", ""),
        }

    def log_message(self, fmt: str, *args) -> None:
        print(f"{self.address_string()} - {fmt % args}")


def run() -> None:
    server = ThreadingHTTPServer((HOST, PORT), UrlShortenerHandler)
    print(f"Python backend running at http://{HOST}:{PORT}")
    print("Press Ctrl+C to stop.")
    server.serve_forever()


if __name__ == "__main__":
    run()
