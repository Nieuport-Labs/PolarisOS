"""Harness for the end-to-end tests: a headless compositor, its real IPC socket,
real Wayland/X clients and grim screenshots."""

import json
import os
import re
import signal
import socket
import struct
import subprocess
import time
import zlib
from pathlib import Path

import pytest

BUILD = Path(os.environ.get("POLARIS_BUILD", "/tmp/build"))

WHITE = (255, 255, 255)
BLACK = (0, 0, 0)
RED = (255, 0, 0)
GREEN = (0, 255, 0)
BLUE = (0, 0, 255)
YELLOW = (255, 255, 0)
MAGENTA = (255, 0, 255)
CYAN = (0, 255, 255)


def wait_until(check, timeout=10.0, message="condition"):
    """Poll until check() returns something true; returns that value."""
    end = time.monotonic() + timeout
    while True:
        value = check()
        if value:
            return value
        if time.monotonic() > end:
            raise AssertionError(f"timed out waiting for {message}")
        time.sleep(0.05)


def write_png(path, width, height, pixel):
    """Write an RGB PNG, pixel(x, y) -> (r, g, b)."""
    raw = b"".join(
        b"\0" + b"".join(bytes(pixel(x, y)) for x in range(width))
        for y in range(height)
    )

    def chunk(kind, data):
        body = kind + data
        return struct.pack(">I", len(data)) + body + struct.pack(">I", zlib.crc32(body))

    header = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    Path(path).write_bytes(
        b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header)
        + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b""))


class Image:
    def __init__(self, data):
        match = re.match(rb"P6\s+(\d+)\s+(\d+)\s+255\s", data)
        assert match, "not a PPM image"
        self.width, self.height = int(match[1]), int(match[2])
        self.data = data[match.end():]

    def __getitem__(self, xy):
        x, y = xy
        assert 0 <= x < self.width and 0 <= y < self.height, xy
        offset = (y * self.width + x) * 3
        return tuple(self.data[offset:offset + 3])

    def row(self, y, x0, x1):
        return self.data[(y * self.width + x0) * 3:(y * self.width + x1) * 3]

    def region_is(self, x, y, width, height, color):
        """Every pixel of the rectangle has this colour."""
        expected = bytes(color) * width
        return all(self.row(line, x, x + width) == expected
                   for line in range(y, y + height))

    def outside_is(self, rect, color):
        """Every pixel outside rect=(x, y, w, h) has this colour."""
        x, y, w, h = rect
        regions = [
            (0, 0, self.width, y),
            (0, y + h, self.width, self.height - y - h),
            (0, y, x, h),
            (x + w, y, self.width - x - w, h),
        ]
        return all(rw <= 0 or rh <= 0 or self.region_is(rx, ry, rw, rh, color)
                   for rx, ry, rw, rh in regions)

    def framed_surface_at(self, rect, color, frame=4):
        """A test client surface fills exactly rect: white frame on its very
        edge, its colour inside."""
        x, y, w, h = rect
        return (self.region_is(x, y, w, frame, WHITE)
                and self.region_is(x, y + h - frame, w, frame, WHITE)
                and self.region_is(x, y, frame, h, WHITE)
                and self.region_is(x + w - frame, y, frame, h, WHITE)
                and self.region_is(x + frame, y + frame, w - 2 * frame,
                                   h - 2 * frame, color))


class Client:
    def __init__(self, argv, env, log):
        self.log = Path(log)
        with open(self.log, "wb") as out:
            self.process = subprocess.Popen(argv, env=env, stdout=out,
                                            stderr=subprocess.STDOUT)

    def text(self):
        return self.log.read_text(errors="replace")

    def lines(self):
        return self.text().splitlines()

    def last(self, pattern):
        found = [m for m in (re.fullmatch(pattern, line) for line in self.lines()) if m]
        return found[-1] if found else None

    def wait(self, pattern, timeout=10.0):
        return wait_until(lambda: self.last(pattern), timeout,
                          f"{pattern!r} in:\n{self.text()}")

    def mark(self):
        return len(self.lines())

    def wait_after(self, mark, pattern, timeout=10.0):
        def check():
            for line in self.lines()[mark:]:
                match = re.fullmatch(pattern, line)
                if match:
                    return match
        return wait_until(check, timeout, f"new {pattern!r} in:\n{self.text()}")

    def stop(self):
        if self.process.poll() is None:
            self.process.terminate()
            try:
                self.process.wait(5)
            except subprocess.TimeoutExpired:
                self.process.kill()
                self.process.wait()


class Ipc:
    def __init__(self, path, timeout=10.0):
        self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.sock.settimeout(timeout)
        self.sock.connect(str(path))
        self.file = self.sock.makefile("rwb")

    def send_raw(self, data):
        self.file.write(data)
        self.file.flush()

    def read(self):
        line = self.file.readline()
        assert line, "IPC connection closed"
        return json.loads(line)

    def request(self, cmd, **params):
        self.send_raw(json.dumps({"cmd": cmd, **params}).encode() + b"\n")
        return self.read()

    def event(self, name):
        """Next event with this name, skipping others."""
        while True:
            message = self.read()
            if message.get("event") == name:
                return message

    def close(self):
        self.file.close()
        self.sock.close()


class Compositor:
    def __init__(self, root, config=None, args=(), env=None, shell=None):
        self.root = Path(root)
        self.runtime = self.root / "runtime"
        self.runtime.mkdir(mode=0o700)
        config_dir = self.root / "config" / "polaris"
        config_dir.mkdir(parents=True)
        if config is not None:
            text = config if isinstance(config, str) else json.dumps(config)
            (config_dir / "config.json").write_text(text)
        self.bin = self.root / "bin"
        self.bin.mkdir()
        self.fake_tool("wpctl")
        self.clients = []
        self.ipcs = []
        self.env = {
            "PATH": f"{self.bin}:{os.environ['PATH']}",
            "HOME": str(self.root),
            "XDG_RUNTIME_DIR": str(self.runtime),
            "XDG_CONFIG_HOME": str(self.root / "config"),
            # never the real device settings of the machine running the tests
            "POLARIS_DEVICE_CONFIG": str(self.root / "device.json"),
            "WLR_BACKENDS": "headless",
            "WLR_RENDERER": "pixman",
            "WLR_LIBINPUT_NO_DEVICES": "1",
            "LANG": "C.UTF-8",
            "POLARIS_DEBUG_IPC": "1",
            **{k: os.environ[k] for k in ("ASAN_OPTIONS", "UBSAN_OPTIONS")
               if k in os.environ},
            **(env or {}),
        }
        # a value of None removes the variable
        self.env = {k: v for k, v in self.env.items() if v is not None}
        self.envfile = self.root / "child-env"
        if shell is None:
            shell = ["sh", "-c",
                     f"env -0 > {self.envfile}.tmp && "
                     f"mv {self.envfile}.tmp {self.envfile}; exec sleep 600"]
        self.log = self.root / "compositor.log"
        with open(self.log, "wb") as out:
            self.process = subprocess.Popen(
                [str(BUILD / "polaris-compositor"), *args, "--", *shell],
                env=self.env, stdout=out, stderr=subprocess.STDOUT)

    def start(self):
        def ready():
            assert self.process.poll() is None, self.log.read_text()
            return self.envfile.exists()
        wait_until(ready, message="compositor start")
        self.child_env = dict(
            item.split("=", 1)
            for item in self.envfile.read_text().split("\0") if "=" in item)
        self.ipc = self.connect()
        return self

    def fake_tool(self, name):
        script = self.bin / name
        script.write_text(f'#!/bin/sh\necho "$@" >> {self.root}/{name}.log\n')
        script.chmod(0o755)

    def connect(self):
        ipc = Ipc(self.runtime / "polaris-compositor.sock")
        self.ipcs.append(ipc)
        return ipc

    def spawn(self, *argv, name=None, env=None):
        argv = [str(a) for a in argv]
        log = self.root / f"client{len(self.clients)}-{name or Path(argv[0]).name}.log"
        client = Client(argv, {**self.child_env, **(env or {})}, log)
        self.clients.append(client)
        return client

    def client(self, app_id="app", color="ff0000", *args):
        client = self.spawn(BUILD / "tests/testclient", "--app-id", app_id,
                            "--title", app_id, "--color", color, *args, name=app_id)
        if "--layer" in args:
            client.wait("mapped layer")
        else:
            client.wait("mapped main")
            wait_until(lambda: any(w["app_id"] == app_id for w in self.windows()),
                       message=f"window {app_id}")
        return client

    def home(self, color="0000ff", *args):
        return self.client("polaris-shell", color, *args)

    def run(self, *argv, check=True):
        return subprocess.run([str(a) for a in argv], env=self.child_env,
                              check=check, capture_output=True, timeout=20)

    def screenshot(self):
        return Image(self.run("grim", "-t", "ppm", "-").stdout)

    def wait_screen(self, check, timeout=10.0, message="screen content"):
        state = {}

        def poll():
            state["image"] = self.screenshot()
            return state["image"] if check(state["image"]) else None
        try:
            return wait_until(poll, timeout, message)
        except AssertionError:
            image = state.get("image")
            if not image:
                raise
            path = Path(f"/tmp/failed-{self.root.parent.name}-{self.root.name}.ppm")
            path.write_bytes(
                b"P6\n%d %d\n255\n" % (image.width, image.height) + image.data)
            raise AssertionError(f"timed out waiting for {message}, see {path}")

    def windows(self):
        return self.ipc.request("list_windows")["windows"]

    def window(self, app_id):
        return next(w for w in self.windows() if w["app_id"] == app_id)

    def pointer(self, *commands):
        self.run(BUILD / "tests/vptr", *commands)

    def key(self, *args):
        self.run("wtype", *args)

    def stop(self):
        """Terminates everything; returns the compositor's exit status."""
        for client in self.clients:
            client.stop()
        for ipc in self.ipcs:
            try:
                ipc.close()
            except OSError:
                pass
        status = self.process.poll()
        if status is None:
            self.process.send_signal(signal.SIGTERM)
            try:
                status = self.process.wait(10)
            except subprocess.TimeoutExpired:
                self.process.kill()
                self.process.wait()
                raise AssertionError("compositor ignored SIGTERM")
        return status


def assert_clean(instance, status):
    """A crash (signal, assertion, sanitizer report) must never go unnoticed."""
    log = instance.log.read_text(errors="replace")
    assert status == 0, f"compositor ended with {status}:\n{log}"
    for marker in ("Assertion", "AddressSanitizer", "runtime error:"):
        assert marker not in log, log


@pytest.fixture
def compositor(tmp_path):
    """Factory; every compositor must end cleanly after the test."""
    started = []

    def factory(**kwargs):
        root = tmp_path / f"c{len(started)}"
        root.mkdir()
        instance = Compositor(root, **kwargs)
        started.append(instance)
        return instance.start()

    yield factory
    for instance in started:
        assert_clean(instance, instance.stop())


def overscan(top=0, right=0, bottom=0, left=0):
    return {"top": top, "right": right, "bottom": bottom, "left": left}


def inner_rect(margins, width=1280, height=720):
    """(x, y, w, h) of the visible rectangle on the physical output."""
    return (margins["left"], margins["top"],
            width - margins["left"] - margins["right"],
            height - margins["top"] - margins["bottom"])
