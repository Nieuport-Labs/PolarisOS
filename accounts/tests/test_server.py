"""The real socket server: framing limits, SO_PEERCRED, logging."""
import json
import logging
import os
import socket
import threading
import time

import pytest

from polaris_accounts import client
from polaris_accounts.server import Server


@pytest.fixture
def server(env, tmp_path):
    path = str(tmp_path / "s.sock")
    srv = Server.bind(path, env.service, timeout=1.0)
    # The kernel reports our own uid; make that uid root, the greeter or a stranger.
    thread = threading.Thread(target=srv.serve_forever, daemon=True)
    thread.start()
    yield srv, path, env
    srv.shutdown()
    srv.server_close()


def as_greeter(env):
    from polaris_accounts.system import UserInfo
    env.system.users["greeter"] = UserInfo("greeter", os.getuid(), os.getgid(), "/")


def raw(path, payload, close_write=False):
    with socket.socket(socket.AF_UNIX) as s:
        s.settimeout(5)
        s.connect(path)
        try:
            s.sendall(payload)
            if close_write:
                s.shutdown(socket.SHUT_WR)
        except (BrokenPipeError, ConnectionResetError):
            pass
        data = b""
        try:
            while True:
                chunk = s.recv(65536)
                if not chunk:
                    break
                data += chunk
        except ConnectionResetError:
            pass
        return json.loads(data) if data else None


def test_peer_uid_comes_from_kernel(server):
    _, path, env = server
    if os.getuid() == 0:
        pytest.skip("needs an unprivileged test user")
    assert client.call({"op": "list"}, path)["error"] == "forbidden"
    as_greeter(env)
    assert client.call({"op": "list"}, path)["you"]["role"] == "greeter"
    reply = client.call({"op": "list", "uid": 0}, path)
    assert reply["error"] == "bad_request"


@pytest.mark.parametrize("payload", [
    b"\n", b"not json\n", b"[1]\n", b"\xff\xfe\n", b"[" * 200000 + b"\n",
    b'{"op":"list"', b'{"op": "list", "op": NaN}\n',
])
def test_garbage(server, payload):
    _, path, env = server
    as_greeter(env)
    reply = raw(path, payload, close_write=True)
    assert reply["ok"] is False and reply["error"] == "bad_request"
    assert client.call({"op": "list"}, path)["ok"]


def test_oversized_request(server):
    _, path, env = server
    as_greeter(env)
    reply = raw(path, b'{"op":"' + b"a" * (7 * 1024 * 1024))
    assert reply is None or reply["error"] == "too_large"
    assert client.call({"op": "list"}, path)["ok"]


def test_slow_client_is_dropped(server):
    _, path, env = server
    as_greeter(env)
    with socket.socket(socket.AF_UNIX) as s:
        s.settimeout(5)
        s.connect(path)
        started = time.monotonic()
        try:
            for _ in range(40):
                s.sendall(b" ")
                time.sleep(0.1)
        except (BrokenPipeError, ConnectionResetError):
            pass
        assert time.monotonic() - started < 3


def test_connection_limit_per_user(server):
    _, path, env = server
    as_greeter(env)
    held = []
    try:
        for _ in range(4):
            s = socket.socket(socket.AF_UNIX)
            s.connect(path)
            held.append(s)
        time.sleep(0.2)
        assert raw(path, b"")["error"] == "overloaded"
    finally:
        for s in held:
            s.close()
    time.sleep(0.2)
    assert client.call({"op": "list"}, path)["ok"]


def test_logs_have_no_secrets(server, caplog, monkeypatch):
    _, path, env = server
    as_greeter(env)
    caplog.set_level(logging.DEBUG)
    client.call({"op": "create_first_admin", "name": "Tajné Jméno", "pin": "918273"}, path)
    client.call({"op": "create", "name": "X", "pin": "645546",
                 "auth": {"admin": "tajnejmeno", "pin": "111999"}}, path)
    raw(path, b'{"op":"create","pin":"777888"\n')

    def explode(*a, **k):
        raise ValueError("secret 555000")

    monkeypatch.setattr(env.service.store, "read_device", explode)
    assert client.call({"op": "device_get"}, path)["error"] == "internal"
    for secret in ("918273", "645546", "111999", "777888", "555000"):
        assert secret not in caplog.text
    assert "create_first_admin" in caplog.text


def test_client_without_service(tmp_path):
    reply = client.call({"op": "list"}, str(tmp_path / "missing"))
    assert reply == {"ok": False, "error": "unavailable", "message": reply["message"]}
