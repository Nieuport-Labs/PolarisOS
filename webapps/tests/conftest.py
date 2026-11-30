import json
import os
import socket
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
BIN = ROOT / "bin" / "polaris-launch"
sys.path.insert(0, str(ROOT / "lib"))

FAKE_BROWSER = """#!/usr/bin/env python3
import json, os, sys, time
with open(os.environ["FAKE_LOG"], "a") as f:
    f.write(json.dumps({"argv": sys.argv, "pid": os.getpid(),
                        "env": {k: v for k, v in os.environ.items() if k.startswith(("LIBVA", "NVD"))}}) + "\\n")
time.sleep(float(os.environ.get("FAKE_SLEEP", "30")))
"""


class Env:
    def __init__(self, tmp: Path):
        self.tmp = tmp
        self.bin = tmp / "bin"
        self.catalog = tmp / "catalog"
        self.config = tmp / "config"
        self.data = tmp / "data"
        self.state = tmp / "state"
        self.runtime = tmp / "run"
        self.log = tmp / "spawn.log"
        for d in (self.bin, self.catalog, self.config, self.data, self.state, self.runtime):
            d.mkdir()
        self.env = {
            "PATH": str(self.bin),
            "HOME": str(tmp),
            "XDG_CONFIG_HOME": str(self.config),
            "XDG_DATA_HOME": str(self.data),
            "XDG_STATE_HOME": str(self.state),
            "XDG_RUNTIME_DIR": str(self.runtime),
            "POLARIS_CATALOG_DIRS": str(self.catalog),
            "POLARIS_SHARE_DIR": str(ROOT),
            "POLARIS_FLATPAK_SYSTEM_DIR": str(tmp / "flatpak-system"),
            "POLARIS_DRM_DIR": str(tmp / "drm"),
            "FAKE_LOG": str(self.log),
        }
        os.symlink(sys.executable, self.bin / "python3")

    def fake(self, name, script=FAKE_BROWSER):
        p = self.bin / name
        p.write_text(script)
        p.chmod(0o755)
        return p

    def manifest(self, id, directory=None, **kw):
        m = {"schema": 1, "id": id, "version": "1.0.0", "name": id.title(), "kind": "web",
             "category": "video",
             "web": {"url": f"https://{id}.example/", "userAgent": "", "inputMode": "pointer"}}
        m.update(kw)
        d = (directory or self.catalog) / id
        d.mkdir(parents=True, exist_ok=True)
        (d / "polaris-app.json").write_text(json.dumps(m))
        return m

    def user_config(self, obj):
        d = self.config / "polaris"
        d.mkdir(exist_ok=True)
        (d / "config.json").write_text(obj if isinstance(obj, str) else json.dumps(obj))

    def run(self, *args, **extra):
        return subprocess.run([sys.executable, str(BIN), *args], env={**self.env, **extra},
                              capture_output=True, text=True, timeout=60)

    def ok(self, *args, **extra):
        r = self.run(*args, **extra)
        assert r.returncode == 0, r.stderr
        return r.stdout

    def spawns(self, count=1, timeout=5.0):
        """Wait for at least `count` fake spawns (children start asynchronously)."""
        end = time.time() + timeout
        while True:
            lines = self.log.read_text().splitlines() if self.log.exists() else []
            if len(lines) >= count or time.time() > end:
                return [json.loads(x) for x in lines]
            time.sleep(0.05)

    def kill_all(self):
        for s in self.spawns(0):
            try:
                os.kill(s["pid"], 9)
            except OSError:
                pass


@pytest.fixture
def env(tmp_path):
    e = Env(tmp_path)
    yield e
    e.kill_all()


class FakeCompositor:
    def __init__(self, path):
        self.windows = []
        self.requests = []
        self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.sock.bind(str(path))
        self.sock.listen(8)
        threading.Thread(target=self._serve, daemon=True).start()

    def _serve(self):
        while True:
            try:
                conn, _ = self.sock.accept()
            except OSError:
                return
            with conn, conn.makefile("rwb") as f:
                for line in f:
                    req = json.loads(line)
                    self.requests.append(req)
                    resp = {"ok": True}
                    if req["cmd"] == "list_windows":
                        resp["windows"] = self.windows
                    f.write((json.dumps(resp) + "\n").encode())
                    f.flush()

    def activated(self):
        return [r["id"] for r in self.requests if r["cmd"] == "activate"]


@pytest.fixture
def compositor(env):
    c = FakeCompositor(env.runtime / "polaris-compositor.sock")
    yield c
    c.sock.close()
