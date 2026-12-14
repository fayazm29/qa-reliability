import json
import os
import socket
import sys
import threading
import time
from pathlib import Path

import pytest
import uvicorn

ROOT = Path(__file__).parent
# SERVICE_DIR lets the mutation check run the same tests against a deliberately broken copy
sys.path.insert(0, os.environ.get("SERVICE_DIR", str(ROOT / "service")))
import app as service  # noqa: E402

PORT = int(os.environ.get("PORT", "8765"))
EXAMPLES = ROOT / "reports" / "examples.jsonl"


@pytest.fixture(scope="session")
def live_server():
    """Real HTTP server (in this process) for e2e and contract provider tests."""
    server = uvicorn.Server(uvicorn.Config(service.app, host="127.0.0.1", port=PORT, log_level="warning"))
    threading.Thread(target=server.run, daemon=True).start()
    for _ in range(50):
        try:
            socket.create_connection(("127.0.0.1", PORT), timeout=0.2).close()
            break
        except OSError:
            time.sleep(0.1)
    yield f"http://127.0.0.1:{PORT}"
    server.should_exit = True


@pytest.fixture(autouse=True)
def record_examples(request):
    """Attribute every rule decision made during a test to that test: inputs -> outcomes QA can read."""
    start = len(service.DECISIONS)
    yield
    if os.environ.get("SERVICE_DIR"):
        return  # mutation runs don't write evidence
    new = service.DECISIONS[start:]
    if new:
        EXAMPLES.parent.mkdir(exist_ok=True)
        path, name = request.node.nodeid.split("::", 1)
        with EXAMPLES.open("a") as f:
            for d in new:
                f.write(json.dumps({"ref": f"{path}::{name.split('[')[0]}", **d}) + "\n")
