import os
import socket
import subprocess
import sys
import time
from pathlib import Path
from urllib.error import URLError
from urllib.request import urlopen

from ethorg import desktop

ROOT = Path(__file__).resolve().parents[1]


def test_headless_backend_starts_and_serves_desktop_page(tmp_path):
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    environment = dict(
        os.environ,
        ETHORG_DATABASE=str(tmp_path / "web.db"),
        ETHORG_ARCHIVE_DIR=str(tmp_path / "archive"),
    )
    environment.pop("PYTEST_CURRENT_TEST", None)
    with subprocess.Popen(
        [sys.executable, str(ROOT / "main.py"), "--headless", "--port", str(port)],
        cwd=ROOT,
        env=environment,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    ) as process:
        try:
            for _ in range(150):
                if process.poll() is not None:
                    raise AssertionError(process.stdout.read())
                try:
                    with urlopen(f"http://127.0.0.1:{port}", timeout=1) as response:
                        html = response.read().decode()
                    break
                except (URLError, TimeoutError):
                    time.sleep(0.1)
            else:
                raise AssertionError("Frontend did not become ready")
            assert "Submit import" in html
            assert "Import service files" in html
            assert not (tmp_path / "web.db").exists()
        finally:
            process.terminate()
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()


def test_default_launcher_opens_native_desktop_window(monkeypatch):
    options = {}
    monkeypatch.setattr(desktop.ui, "run", lambda **kwargs: options.update(kwargs))
    desktop.main([])
    assert options["native"] is True
    assert options["window_size"] == (1180, 900)
    assert options["show"] is False
    assert options["host"] == "127.0.0.1"
    assert options["port"] is None
