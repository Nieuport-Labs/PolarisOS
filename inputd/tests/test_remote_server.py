import asyncio
import json
import os
import socket
import stat
from contextlib import asynccontextmanager

import aiohttp
import pytest
from aiohttp.test_utils import TestClient, TestServer
from evdev import ecodes as e

from polaris_inputd import remote_auth, remote_server, textinput
from polaris_inputd.config import Settings

from helpers import make_dispatcher, run, until


class FakeTyper:
    def __init__(self):
        self.texts = []
        self.fail = False

    async def type_text(self, text):
        if self.fail:
            raise textinput.TypingError("boom")
        self.texts.append(text)


class Env:
    pass


@asynccontextmanager
async def server(tmp_path):
    env = Env()
    env.d, env.out, env.clock = make_dispatcher()
    env.typer = FakeTyper()
    env.pairing = remote_auth.Pairing(clock=env.clock)
    env.tokens = remote_auth.TokenStore(tmp_path / "tokens.json")
    app = remote_server.create_app(env.d, env.typer, env.pairing, env.tokens,
                                   lambda: Settings(phone=True, language="cs", accent="#112233"),
                                   auth_timeout=0.5)
    async with TestClient(TestServer(app, host="127.0.0.1")) as client:
        env.client = client
        env.origin = f"http://127.0.0.1:{client.port}"
        yield env


async def pair(env, pin=None, **kwargs):
    kwargs.setdefault("headers", {"Origin": env.origin})
    return await env.client.post("/api/pair", json={"pin": pin or env.pairing.pin}, **kwargs)


async def connect(env, token=None, origin=None):
    ws = await env.client.ws_connect("/ws", headers={"Origin": origin or env.origin})
    if token is not False:
        await ws.send_json({"t": "auth", "token": token or env.tokens.issue()})
        ready = await ws.receive_json(timeout=3)
        assert ready["t"] == "ready"
        ws.ready = ready
    return ws


async def roundtrip(ws):
    await ws.send_json({"t": "ping"})
    while (msg := await ws.receive_json(timeout=3))["t"] != "pong":
        pass


async def closed_code(ws):
    while True:
        msg = await ws.receive(timeout=3)
        if msg.type in (aiohttp.WSMsgType.CLOSE, aiohttp.WSMsgType.CLOSED, aiohttp.WSMsgType.CLOSING):
            return ws.close_code


def test_static_files_and_security_headers(tmp_path):
    async def scenario():
        async with server(tmp_path) as env:
            for path, kind in [("/", "text/html"), ("/app.js", "javascript"), ("/style.css", "text/css"),
                               ("/icon.svg", "image/svg"), ("/manifest.webmanifest", "manifest")]:
                r = await env.client.get(path)
                assert r.status == 200 and kind in r.headers["Content-Type"], path
                assert "default-src 'none'" in r.headers["Content-Security-Policy"]
                assert r.headers["X-Content-Type-Options"] == "nosniff"
                assert r.headers["X-Frame-Options"] == "DENY"
                assert r.headers["Cache-Control"] == "no-store"
                assert "Access-Control-Allow-Origin" not in r.headers
                assert env.pairing.pin not in await r.text()
            for path in ["/../config.py", "/%2e%2e/config.py", "/web/app.js", "/state", "/api/pin"]:
                assert (await env.client.get(path)).status == 404, path

    run(scenario())


def test_dns_rebinding_host_header_rejected(tmp_path):
    async def scenario():
        async with server(tmp_path) as env:
            evil = {"Host": "evil.example:8787", "Origin": "http://evil.example:8787"}
            assert (await env.client.get("/", headers=evil)).status == 403
            assert (await pair(env, headers=evil)).status == 403
            with pytest.raises(aiohttp.WSServerHandshakeError):
                await env.client.ws_connect("/ws", headers=evil)
            ok = {"Host": f"{socket.gethostname()}.local:1"}
            assert (await env.client.get("/", headers=ok)).status == 200

    run(scenario())


def test_origin_required_on_pair_and_websocket(tmp_path):
    async def scenario():
        async with server(tmp_path) as env:
            for headers in [{}, {"Origin": "null"}, {"Origin": "http://evil.example"},
                            {"Origin": env.origin + ".evil.example"},
                            {"Origin": env.origin.replace("http", "https")},
                            {"Origin": "http://127.0.0.1:1"}]:
                r = await env.client.post("/api/pair", json={"pin": env.pairing.pin}, headers=headers)
                assert r.status == 403, headers
                with pytest.raises(aiohttp.WSServerHandshakeError) as err:
                    await env.client.ws_connect("/ws", headers=headers)
                assert err.value.status == 403

    run(scenario())


def test_pairing_success_and_token_works(tmp_path):
    async def scenario():
        async with server(tmp_path) as env:
            r = await pair(env)
            assert r.status == 200
            token = (await r.json())["token"]
            ws = await connect(env, token)
            assert ws.ready == {"t": "ready", "pointer": False, "language": "cs", "accent": "#112233"}
            await ws.close()

    run(scenario())


def test_pairing_failures_and_lockout(tmp_path):
    async def scenario():
        async with server(tmp_path) as env:
            bad = "000000" if env.pairing.pin != "000000" else "111111"
            for _ in range(4):
                r = await pair(env, bad)
                assert r.status == 403 and (await r.json()) == {"error": "bad_pin"}
            r = await pair(env, bad)
            assert r.status == 429 and (await r.json())["retryAfter"] == 60
            r = await pair(env)                     # right PIN while locked
            assert r.status == 429 and "token" not in await r.json()
            assert int(r.headers["Retry-After"]) > 0
            env.clock.t += 61
            assert (await pair(env)).status == 200

    run(scenario())


def test_pair_rejects_malformed_requests(tmp_path):
    async def scenario():
        async with server(tmp_path) as env:
            h = {"Origin": env.origin, "Content-Type": "application/json"}
            for body in ["", "nope", "[]", '"123456"', '{"pin": "123456", "x": 1}', "{}", "[" * 200]:
                r = await env.client.post("/api/pair", data=body, headers=h)
                assert r.status == 400, body
            # form posts (which need no CORS preflight) are refused
            r = await env.client.post("/api/pair", data='{"pin":"1"}',
                                      headers={"Origin": env.origin, "Content-Type": "text/plain"})
            assert r.status == 400
            r = await env.client.post("/api/pair", data="x" * 5000, headers=h)
            assert r.status in (400, 413)
            assert (await env.client.get("/api/pair")).status == 405

    run(scenario())


@pytest.mark.parametrize("first", [
    {"t": "auth", "token": "wrong"}, {"t": "auth"}, {"t": "auth", "token": 5},
    {"t": "key", "k": "ok"}, {"t": "auth", "token": "x", "k": 1}, "garbage", [1]])
def test_unauthenticated_socket_can_do_nothing(tmp_path, first):
    async def scenario():
        async with server(tmp_path) as env:
            ws = await connect(env, token=False)
            await ws.send_str(first if isinstance(first, str) else json.dumps(first))
            assert await closed_code(ws) == 4401
            assert env.out.events == [] and env.typer.texts == []

    run(scenario())


def test_auth_timeout_binary_and_connection_limit(tmp_path):
    async def scenario():
        async with server(tmp_path) as env:
            silent = [await connect(env, token=False) for _ in range(remote_server.MAX_UNAUTH_PER_IP)]
            with pytest.raises(aiohttp.WSServerHandshakeError) as err:
                await connect(env, token=False)
            assert err.value.status == 429
            for ws in silent:
                assert await closed_code(ws) == 4401
            ws = await connect(env, token=False)
            await ws.send_bytes(b"\x00")
            assert await closed_code(ws) == 4401

    run(scenario())


def test_total_connection_limit(tmp_path):
    async def scenario():
        async with server(tmp_path) as env:
            token = env.tokens.issue()
            keep = [await connect(env, token) for _ in range(remote_server.MAX_CONNECTIONS)]
            with pytest.raises(aiohttp.WSServerHandshakeError):
                await connect(env, token)
            for ws in keep:
                await ws.close()

    run(scenario())


def test_commands(tmp_path):
    async def scenario():
        async with server(tmp_path) as env:
            ws = await connect(env)
            for m in [{"t": "key", "k": "up"}, {"t": "key", "k": "home"},
                      {"t": "move", "dx": 4, "dy": -2}, {"t": "scroll", "dx": 0, "dy": 1},
                      {"t": "click", "b": "right"}]:
                await ws.send_json(m)
            await roundtrip(ws)
            assert env.out.events == [
                ("key", e.KEY_UP, 1), ("key", e.KEY_UP, 0),
                ("key", e.KEY_HOMEPAGE, 1), ("key", e.KEY_HOMEPAGE, 0),
                ("move", 4, -2), ("scroll", 0, 1),
                ("button", e.BTN_RIGHT, 1), ("button", e.BTN_RIGHT, 0)]
            await ws.send_json({"t": "text", "text": "Žluťoučký kůň 🐎"})
            assert (await ws.receive_json(timeout=3)) == {"t": "typed"}
            assert env.typer.texts == ["Žluťoučký kůň 🐎"]
            env.typer.fail = True
            await ws.send_json({"t": "text", "text": "a"})
            assert (await ws.receive_json(timeout=3)) == {"t": "error", "code": "text_failed"}
            await roundtrip(ws)                    # connection survives
            await ws.close()

    run(scenario())


def test_pointer_mode_is_broadcast(tmp_path):
    async def scenario():
        async with server(tmp_path) as env:
            a, b = await connect(env), await connect(env)
            await a.send_json({"t": "pointer", "on": True})
            assert await a.receive_json(timeout=3) == {"t": "mode", "pointer": True}
            assert await b.receive_json(timeout=3) == {"t": "mode", "pointer": True}
            env.d.set_pointer(False)               # e.g. toggled by a gamepad
            assert await b.receive_json(timeout=3) == {"t": "mode", "pointer": False}
            await a.close()
            await b.close()
            await until(lambda: not env.d._pointer_listeners)

    run(scenario())


@pytest.mark.parametrize("message", [
    "nope", "[]", "1", "null", "[" * 3000,
    {"t": "exec", "cmd": "reboot"}, {"t": "run"}, {}, {"t": 1},
    {"t": "key", "k": "power"}, {"t": "key", "k": "KEY_POWER"}, {"t": "key", "k": 116},
    {"t": "key", "k": ["ok"]}, {"t": "key", "k": "pointer_toggle"}, {"t": "key"},
    {"t": "key", "k": "ok", "extra": 1},
    {"t": "move", "dx": 1.5, "dy": 0}, {"t": "move", "dx": True, "dy": 0},
    {"t": "move", "dx": 100000, "dy": 0}, {"t": "move", "dx": "1", "dy": 0},
    {"t": "scroll", "dx": 0, "dy": 999},
    {"t": "click", "b": "side"}, {"t": "click", "b": {}},
    {"t": "text", "text": "ls\n"}, {"t": "text", "text": "\x1b"}, {"t": "text", "text": "x" * 501},
    {"t": "text", "text": ""}, {"t": "text", "text": None},
    {"t": "pointer", "on": 1}, {"t": "auth", "token": "again"},
    '{"t": "move", "dx": NaN, "dy": 0}',
])
def test_strict_validation_closes_connection(tmp_path, message):
    async def scenario():
        async with server(tmp_path) as env:
            ws = await connect(env)
            await ws.send_str(message if isinstance(message, str) else json.dumps(message))
            assert await closed_code(ws) == 4400
            assert env.out.events == [] and env.typer.texts == []

    run(scenario())


def test_oversized_message(tmp_path):
    async def scenario():
        async with server(tmp_path) as env:
            ws = await connect(env)
            await ws.send_str(" " * 20000)
            assert await closed_code(ws) == 1009

    run(scenario())


def test_message_flood_is_cut_off(tmp_path):
    async def scenario():
        async with server(tmp_path) as env:
            ws = await connect(env)
            try:
                for _ in range(2000):
                    await ws.send_json({"t": "move", "dx": 1, "dy": 0})
            except (ConnectionError, aiohttp.ClientError):
                pass
            assert await closed_code(ws) == 4429
            assert len(env.out.events) < 1000

    run(scenario())


def test_revoked_token_drops_live_connection(tmp_path):
    async def scenario():
        async with server(tmp_path) as env:
            ws = await connect(env)
            env.tokens.forget_all()
            await ws.send_json({"t": "key", "k": "ok"})
            assert await closed_code(ws) == 4401
            assert env.out.events == []

    run(scenario())


def test_lan_addresses_only():
    ok = ["127.0.0.1", "10.1.2.3", "192.168.1.5", "172.16.0.1", "169.254.1.1", "::1", "fe80::1%eth0",
          "fd00::1", "::ffff:192.168.1.1"]
    for a in ok:
        assert remote_server.is_lan_address(a), a
    for a in ["8.8.8.8", "2001:4860:4860::8888", "::ffff:8.8.8.8", "", None, "x", "100.64.0.1", "0.0.0.0"]:
        assert not remote_server.is_lan_address(a), a


# -- service lifecycle ---------------------------------------------------------

def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


async def reachable(port):
    try:
        async with aiohttp.ClientSession() as s, s.get(f"http://127.0.0.1:{port}/") as r:
            return r.status == 200
    except aiohttp.ClientError:
        return False


def make_service(tmp_path, runtime):
    d, _, _ = make_dispatcher()
    return remote_server.RemoteService(d, FakeTyper(), remote_auth.TokenStore(tmp_path / "t.json"),
                                       runtime_dir=runtime, host="127.0.0.1",
                                       address=lambda: "192.168.1.50")


def test_service_runs_only_while_enabled(tmp_path):
    async def scenario():
        state = tmp_path / "polaris-remote.json"
        state.write_text("stale")
        service = make_service(tmp_path, tmp_path)
        port = free_port()
        await service.apply(Settings(phone=False, port=port))
        assert not state.exists() and not await reachable(port)

        os.umask(0o000)
        try:
            await service.apply(Settings(phone=True, port=port))
        finally:
            os.umask(0o022)
        assert await reachable(port)
        data = json.loads(state.read_text())
        assert data == {"url": f"http://192.168.1.50:{port}/", "pin": service.pairing.pin}
        assert stat.S_IMODE(state.stat().st_mode) == 0o600

        # successful pairing rotates the PIN and the file follows
        async with aiohttp.ClientSession() as s:
            origin = f"http://127.0.0.1:{port}"
            async with s.post(origin + "/api/pair", json={"pin": data["pin"]},
                              headers={"Origin": origin}) as r:
                token = (await r.json())["token"]
            assert json.loads(state.read_text())["pin"] == service.pairing.pin
            ws = await s.ws_connect(origin + "/ws", headers={"Origin": origin})
            await ws.send_json({"t": "auth", "token": token})
            assert (await ws.receive_json(timeout=3))["t"] == "ready"

            other = free_port()
            await asyncio.wait_for(service.apply(Settings(phone=True, port=other)), 5)
            assert await closed_code(ws) is not None
        assert await reachable(other) and not await reachable(port)
        assert str(other) in json.loads(state.read_text())["url"]

        await service.apply(Settings(phone=False, port=other))
        assert not state.exists() and not await reachable(other)
        await service.close()

    run(scenario())


def test_service_port_busy_retries(tmp_path):
    async def scenario():
        blocker = socket.socket()
        blocker.bind(("127.0.0.1", 0))
        blocker.listen()
        port = blocker.getsockname()[1]
        service = make_service(tmp_path, tmp_path)
        await service.apply(Settings(phone=True, port=port))
        assert not service.running and not (tmp_path / "polaris-remote.json").exists()
        blocker.close()
        await service.tick()
        assert service.running and (tmp_path / "polaris-remote.json").exists()
        await service.close()

    run(scenario())


def test_service_refuses_without_runtime_dir(tmp_path):
    async def scenario():
        service = make_service(tmp_path, None)
        port = free_port()
        await service.apply(Settings(phone=True, port=port))
        assert not service.running and not await reachable(port)

    run(scenario())


def test_state_file_does_not_follow_symlinks(tmp_path):
    target = tmp_path / "victim"
    target.write_text("keep")
    link = tmp_path / "polaris-remote.json"
    link.symlink_to(target)
    remote_server.write_state(link, {"url": "u", "pin": "1"})
    assert target.read_text() == "keep" and not link.is_symlink()
