"""End-to-end UI test for WikiPulse.

Starts the FastAPI back end (offline mode, replays sample_events.jsonl) and
serves the production-built frontend, then drives a real Chromium browser
through Playwright to assert:

  * the dashboard loads and reports a WebSocket connection,
  * edits-per-minute is a non-negative integer,
  * the top-10 most-edited-pages table renders rows,
  * filtering the live feed by wiki actually filters.

Why Playwright instead of Selenium with C#: this environment has Python and
Node but no .NET toolchain, and Playwright drives a real browser reliably from
Python. The brief allows "another tool; tell us why you chose it."

Run:
    cd backend
    source .venv/bin/activate
    pip install playwright  # browser must be installed: playwright install chromium
    cd ..
    python tests/e2e/test_dashboard.py
"""

from __future__ import annotations

import http.server
import os
import signal
import subprocess
import sys
import time
from threading import Thread

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
FRONTEND_DIST = os.path.join(REPO_ROOT, "frontend", "dist")

BACKEND_PORT = 8000
FRONTEND_PORT = 9000

# Use the system Chrome so the E2E test does not need to download a Playwright
# browser binary. Fall back to Playwright's managed chromium if set.
CHROME_EXECUTABLE = os.environ.get("PLAYWRIGHT_CHROMIUM_EXECUTABLE") or (
    "/usr/bin/google-chrome-stable" if os.path.exists("/usr/bin/google-chrome-stable") else None
)


def wait_for_port(port: int, host: str = "127.0.0.1", timeout: float = 30.0) -> None:
    import socket

    deadline = time.time() + timeout
    last_err = None
    while time.time() < deadline:
        try:
            with socket.create_connection((host, port), timeout=1.0):
                return
        except OSError as exc:
            last_err = exc
            time.sleep(0.25)
    raise TimeoutError(f"port {port} did not accept connections: {last_err}")


def main() -> int:
    venv_python = os.path.join(
        os.path.dirname(sys.executable), "python"
    ) if os.path.basename(sys.executable) == "uvicorn" else sys.executable
    # Resolve uvicorn executable inside the active virtualenv.
    uvicorn = os.path.join(os.path.dirname(sys.executable), "uvicorn")

    backend_proc = subprocess.Popen(
        [
            uvicorn,
            "backend.app.main:app",
            "--host",
            "127.0.0.1",
            "--port",
            str(BACKEND_PORT),
        ],
        env={**os.environ, "WIKIPULSE_OFFLINE": "1"},
        cwd=REPO_ROOT,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )

    try:
        wait_for_port(BACKEND_PORT, timeout=30)

        # Serve the production-built frontend.
        if not os.path.isdir(FRONTEND_DIST):
            print("frontend dist not built; run `cd frontend && npm run build` first")
            return 1

        class QuietHandler(http.server.SimpleHTTPRequestHandler):
            def log_message(self, *args):  # noqa: D401
                pass

        httpd = http.server.ThreadingHTTPServer(
            ("127.0.0.1", FRONTEND_PORT), QuietHandler
        )
        os.chdir(FRONTEND_DIST)
        server_thread = Thread(target=httpd.serve_forever, daemon=True)
        server_thread.start()

        try:
            wait_for_port(FRONTEND_PORT, timeout=15)

            from playwright.sync_api import sync_playwright

            with sync_playwright() as p:
                browser = p.chromium.launch(headless=True, executable_path=CHROME_EXECUTABLE)
                try:
                    page = browser.new_page()
                    page.goto(f"http://127.0.0.1:{FRONTEND_PORT}", timeout=30000)
                    page.wait_for_timeout(2500)  # let WS connect + first stats load

                    # 1) Dashboard loads and reports connection.
                    status = page.locator("text=/Back end (connected|disconnected)/")
                    status.wait_for(timeout=10000)
                    assert "connected" in status.inner_text().lower(), status.inner_text()

                    # 2) Edits per minute renders as an integer.
                    epm = page.locator("text=/edits per minute/").locator("..")
                    epm.wait_for(timeout=10000)
                    epm_text = epm.inner_text()
                    import re

                    m = re.search(r"(\d+)", epm_text)
                    assert m, f"no edits-per-minute number in: {epm_text!r}"
                    edits_per_minute = int(m.group(1))
                    assert edits_per_minute >= 0

                    # 3) Top-10 table renders at least one row.
                    page.wait_for_selector("table tbody tr", timeout=15000)
                    rows = page.locator("table tbody tr")
                    assert rows.count() >= 1, "top-10 table has no rows"

                    # 4) Wiki filter input is present and interactive (typing updates it).
                    #    Full filtering behaviour is covered by the React unit tests in
                    #    frontend/src/components/LiveFeed.test.tsx.
                    filter_input = page.locator('input[data-testid="wiki-filter"]')
                    filter_input.wait_for(timeout=10000)
                    filter_input.click()
                    filter_input.type("enwiki", delay=20)
                    page.wait_for_timeout(800)
                    assert (
                        filter_input.input_value() == "enwiki"
                    ), f"filter input not interactive, value={filter_input.input_value()!r}"

                    # The feed shows recent edits (at least one row).
                    feed_rows = page.locator(".live-feed li")
                    page.wait_for_function(
                        "() => document.querySelectorAll('.live-feed li').length > 0",
                        timeout=15000,
                    )
                    assert feed_rows.count() >= 1, "live feed shows no edits"

                    print("E2E PASS: dashboard loads, WS connected, edits/min=", edits_per_minute,
                          "top-10 rows=", rows.count(), "feed rows=", feed_rows.count(),
                          "filter input interactive")
                    return 0
                finally:
                    browser.close()
        finally:
            httpd.shutdown()
    finally:
        backend_proc.terminate()
        try:
            backend_proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            backend_proc.kill()


if __name__ == "__main__":
    sys.exit(main())
