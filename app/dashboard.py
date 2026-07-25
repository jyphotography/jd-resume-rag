"""Monitoring dashboard + app server (waku-style: stdlib HTTP, vanilla JS static
frontend, SSE for live pipeline runs).

Endpoints:
  GET  /                  static UI
  GET  /api/data          monitoring + eval results + KB stats (one blob)
  GET  /api/sample_jds    bundled sample job descriptions
  POST /api/run           SSE stream: run the pipeline, events as they happen
  POST /api/feedback      thumbs up/down on a run
"""

import json
import traceback
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from app import store
from app.config import DASHBOARD_HOST, DASHBOARD_PORT, DATA_PATH, LLM_PROVIDER, ROOT
from app.pipeline import run_match
from app.qdrant_util import get_client
from app.rag.providers import has_api_key

STATIC = Path(__file__).resolve().parent / "static"
EVALS = ROOT / "evals"

MIME = {".html": "text/html", ".css": "text/css", ".js": "text/javascript"}


def _read_json(path: Path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None


def collect() -> dict:
    with open(DATA_PATH, encoding="utf-8") as f:
        kb_types: dict[str, int] = {}
        n = 0
        for line in f:
            n += 1
            t = json.loads(line)["type"]
            kb_types[t] = kb_types.get(t, 0) + 1
    return {
        **store.monitoring_data(),
        "kb": {"chunks": n, "by_type": kb_types},
        "provider": LLM_PROVIDER,
        "has_api_key": has_api_key(),
        "retrieval_eval": _read_json(EVALS / "retrieval_results.json"),
        "llm_eval": _read_json(EVALS / "llm_results.json"),
    }


def sample_jds() -> list[dict]:
    return [
        {"name": p.stem, "text": p.read_text(encoding="utf-8")}
        for p in sorted((EVALS / "sample_jds").glob("*.md"))
    ]


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):  # quiet
        pass

    def _json(self, obj, code: int = 200) -> None:
        body = json.dumps(obj, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:
        if self.path == "/api/data":
            return self._json(collect())
        if self.path == "/api/sample_jds":
            return self._json(sample_jds())
        rel = "index.html" if self.path == "/" else self.path.lstrip("/").removeprefix("static/")
        file = (STATIC / rel).resolve()
        if file.is_file() and file.is_relative_to(STATIC):
            body = file.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", MIME.get(file.suffix, "application/octet-stream"))
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        else:
            self.send_error(404)

    def _body(self) -> dict:
        length = int(self.headers.get("Content-Length", 0))
        return json.loads(self.rfile.read(length) or b"{}")

    def do_POST(self) -> None:
        if self.path == "/api/feedback":
            data = self._body()
            store.save_feedback(data["run_id"], int(data["thumbs"]), data.get("comment", ""))
            return self._json({"ok": True})
        if self.path != "/api/run":
            return self.send_error(404)

        data = self._body()
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()

        def emit(kind: str, payload: dict) -> None:
            try:
                self.wfile.write(
                    f"event: {kind}\ndata: {json.dumps(payload, ensure_ascii=False)}\n\n".encode()
                )
                self.wfile.flush()
            except BrokenPipeError:
                pass

        try:
            result = run_match(
                data["jd"],
                observer=emit,
                strategy=data.get("strategy", "hybrid_rerank"),
                resume_prompt=data.get("resume_prompt", "v2"),
            )
            store.save_run(result)
            emit("result", result)
        except Exception as e:
            traceback.print_exc()
            emit("error", {"error": f"{type(e).__name__}: {e}"})


def ensure_ingested() -> None:
    from app.config import COLLECTION

    if not get_client().collection_exists(COLLECTION):
        print("Collection missing — ingesting knowledge base…")
        from ingest.pipeline import main as ingest_main

        ingest_main()


def main() -> None:
    ensure_ingested()
    server = ThreadingHTTPServer((DASHBOARD_HOST, DASHBOARD_PORT), Handler)
    print(f"jd-resume-rag dashboard: http://{DASHBOARD_HOST}:{DASHBOARD_PORT}")
    server.serve_forever()


if __name__ == "__main__":
    main()
