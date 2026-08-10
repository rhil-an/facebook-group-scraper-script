"""Local, safe test server for the Facebook group importer.

It never contacts Facebook, Apify, or image CDNs. Photo downloads are replaced
with tiny placeholder files under ``test_runs/``.
"""

from __future__ import annotations

import importlib.util
import json
import sys
import types
import uuid
from datetime import datetime, timezone
from http import HTTPStatus
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse


ROOT = Path(__file__).parent.resolve()
SITE_ROOT = ROOT / "test_site"
RUNS_ROOT = ROOT / "test_runs"
DATASET_PATH = ROOT / "test2.json"
CURRENT_RUN: Path | None = None


def load_importer():
    """Load the importer without requiring requests for mock-only testing."""
    try:
        import requests  # noqa: F401
    except ModuleNotFoundError:
        sys.modules["requests"] = types.SimpleNamespace(RequestException=Exception)
    spec = importlib.util.spec_from_file_location("group_importer", ROOT / "download.py")
    if spec is None or spec.loader is None:
        raise RuntimeError("Could not load download.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.time.sleep = lambda _: None
    return module


def dataset() -> list[dict]:
    with DATASET_PATH.open(encoding="utf-8") as source:
        return json.load(source)


def response_summary(importer, run: Path) -> dict:
    state_path = run / "gt.trading" / "metadata" / "sync_state.json"
    state = json.loads(state_path.read_text(encoding="utf-8"))
    images = sorted((run / "gt.trading" / "images").glob("*.jpg"))
    return {
        "runFolder": str(run.relative_to(ROOT)),
        "posts": len(state["posts"]),
        "attachments": len(state["attachments"]),
        "checkpoint": state["checkpoint"],
        "filenames": [image.name for image in images[:8]],
        "metadataFiles": [
            "metadata/metadata.txt",
            "metadata/metadata.jsonl",
            "metadata/sync_state.json",
        ],
        "nextSyncStart": importer.checkpoint_start("https://www.facebook.com/groups/gt.trading", 72, run / "gt.trading"),
    }


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(SITE_ROOT), **kwargs)

    def send_json(self, payload: dict, status: int = HTTPStatus.OK) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:  # noqa: N802
        if urlparse(self.path).path == "/api/preview":
            posts = dataset()
            importer = load_importer()
            first = posts[0]
            created = importer.parse_post_time(first["time"])
            timestamp, _ = importer.display_post_time(created)
            username = importer.sanitize_filename(first["user"]["name"])
            self.send_json({
                "dataset": DATASET_PATH.name,
                "posts": len(posts),
                "stableId": importer.extract_post_id(first),
                "postTime": first["time"],
                "filename": f"{timestamp.split('-')[0]}-{username}-{timestamp.split('-')[1]}.jpg",
                "mode": "Mock mode: no external requests are made.",
            })
            return
        super().do_GET()

    def do_POST(self) -> None:  # noqa: N802
        global CURRENT_RUN
        action = urlparse(self.path).path
        if action not in {"/api/first-import", "/api/reimport"}:
            self.send_json({"error": "Unknown test action."}, HTTPStatus.NOT_FOUND)
            return
        if action == "/api/reimport" and CURRENT_RUN is None:
            self.send_json({"error": "Run a first mock import before the duplicate check."}, HTTPStatus.BAD_REQUEST)
            return
        importer = load_importer()
        if action == "/api/first-import":
            CURRENT_RUN = RUNS_ROOT / datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
            CURRENT_RUN.mkdir(parents=True, exist_ok=False)
        assert CURRENT_RUN is not None
        importer.GROUPS_ROOT = CURRENT_RUN
        importer.download_photo = lambda _url, target: (target.write_bytes(b"mock image " + uuid.uuid4().bytes) or True)
        summary = importer.import_posts(dataset(), apify_run_id="mock-apify-run")
        self.send_json({"summary": summary, "state": response_summary(importer, CURRENT_RUN)})


def main() -> None:
    RUNS_ROOT.mkdir(exist_ok=True)
    server = ThreadingHTTPServer(("127.0.0.1", 8765), Handler)
    print("Test dashboard: http://127.0.0.1:8765")
    print("Mock output folder: test_runs/")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped test dashboard.")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
