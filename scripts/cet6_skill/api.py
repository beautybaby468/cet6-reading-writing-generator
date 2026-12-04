"""HTTP JSON API built on the standard library (no web framework needed).

POST /generate   body: {"topic": "...", "topic_source": "hot_news|user", "prediction": "...", "force": false}
GET  /health     health probe
GET  /status     database stats
"""
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Dict, Tuple

from .config import Config
from .pipeline import run
from .storage import status
from .validator import annotate, clean_to_json, validate


def make_handler(config: Config):
    class Handler(BaseHTTPRequestHandler):
        server_version = "CET6Skill/1.0"

        def _send(self, code: int, payload: Dict[str, Any]):
            body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            try:
                if self.path.startswith("/health"):
                    return self._send(200, {"ok": True, "service": "cet6_skill", "config": config.summary()})
                if self.path.startswith("/status"):
                    return self._send(200, {"ok": True, **status(config.db_path)})
                return self._send(404, {"ok": False, "error": "not found"})
            except Exception as exc:  # noqa: BLE001
                return self._send(500, {"ok": False, "error": str(exc)})

        def do_POST(self):
            try:
                length = int(self.headers.get("Content-Length", "0"))
                raw = self.rfile.read(length).decode("utf-8") if length else "{}"
                payload = clean_to_json(raw) if raw.strip() else {}
                if self.path.startswith("/validate"):
                    dto = clean_to_json(payload)
                    errors, warnings = validate(dto)
                    annotate(dto, errors, warnings)
                    report = dto.get("validation") if isinstance(dto, dict) else None
                    if report is None:
                        report = {"status": "fail", "errors": errors or ["top-level must be a JSON object"],
                                  "warnings": warnings or []}
                    return self._send(200, {"ok": not errors, "validation": report})
                if self.path.startswith("/generate"):
                    result = run(
                        config,
                        topic=str(payload.get("topic", "")),
                        topic_source=str(payload.get("topic_source", "hot_news")),
                        prediction=str(payload.get("prediction", "")),
                        force=bool(payload.get("force", False)),
                    )
                    result.pop("exam", None)
                    return self._send(200 if result.get("ok") else 422, result)
                return self._send(404, {"ok": False, "error": "not found"})
            except Exception as exc:  # noqa: BLE001
                return self._send(500, {"ok": False, "error": str(exc)})

        def log_message(self, fmt, *args):
            pass  # keep API output quiet

    return Handler


def serve(config: Config, host: str = "127.0.0.1", port: int = 8080) -> Tuple[ThreadingHTTPServer, threading.Thread]:
    server = ThreadingHTTPServer((host, port), make_handler(config))
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server, thread
