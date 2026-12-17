"""Start an isolated MiniCase service: its own SQLite file and its own free port.

The service is started once per run. Tests never call /test-api/reset; every test
creates its own records instead.
"""

from __future__ import annotations

import os
import socket
import subprocess
import sys
import time
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[1]


def free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


class Service:
    def __init__(self, db_path: Path, log_path: Path, port: int | None = None):
        self.db_path = Path(db_path)
        self.log_path = Path(log_path)
        self.port = port or free_port()
        self.url = f"http://127.0.0.1:{self.port}"
        self.proc: subprocess.Popen | None = None
        self._log = None

    def start(self, timeout: float = 30.0) -> "Service":
        if self.db_path.exists():
            raise RuntimeError(f"Refusing to reuse an existing database: {self.db_path}")
        self.log_path.parent.mkdir(parents=True, exist_ok=True)
        self._log = open(self.log_path, "w", encoding="utf-8")
        env = dict(os.environ, MINICASE_DB=str(self.db_path))
        self.proc = subprocess.Popen(
            [sys.executable, "-m", "uvicorn", "minicase.main:app", "--app-dir", str(ROOT / "app"),
             "--host", "127.0.0.1", "--port", str(self.port)],
            cwd=ROOT, env=env, stdout=self._log, stderr=subprocess.STDOUT,
        )
        self._wait_healthy(timeout)
        return self

    def _wait_healthy(self, timeout: float) -> None:
        # Readiness check at start-up only. Waiting on the process (not a plain sleep)
        # returns at once if the server dies, so a crash is reported immediately.
        deadline = time.monotonic() + timeout
        while True:
            code = self.proc.poll()
            if code is not None:
                raise RuntimeError(f"MiniCase exited with code {code} during start-up; see {self.log_path}")
            try:
                if requests.get(f"{self.url}/health", timeout=1).status_code == 200:
                    return
            except requests.ConnectionError:
                pass
            if time.monotonic() > deadline:
                self.stop()
                raise RuntimeError(f"MiniCase was not healthy within {timeout}s; see {self.log_path}")
            try:
                self.proc.wait(timeout=0.2)
            except subprocess.TimeoutExpired:
                pass

    def stop(self) -> None:
        if self.proc and self.proc.poll() is None:
            self.proc.terminate()
            try:
                self.proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                self.proc.kill()
        if self._log:
            self._log.close()
            self._log = None
