"""The phone remote: a small HTTP + WebSocket server for the local network."""
import asyncio
import ipaddress
import json
import logging
import os
import socket
import struct
import time
from pathlib import Path

from aiohttp import WSCloseCode, WSMsgType, web

from . import remote_auth, remote_protocol
from .actions import Action
from .textinput import TypingError

log = logging.getLogger(__name__)

WEB_DIR = Path(__file__).with_name("web")
STATIC = {
    "/": ("index.html", "text/html"),
    "/app.js": ("app.js", "text/javascript"),
    "/style.css": ("style.css", "text/css"),
    "/icon.svg": ("icon.svg", "image/svg+xml"),
    "/manifest.webmanifest": ("manifest.webmanifest", "application/manifest+json"),
}
MAX_CONNECTIONS = 12
MAX_UNAUTH_PER_IP = 4
MAX_MESSAGE = 4096
RATE, BURST = 150.0, 300.0           # messages per second per connection
CLOSE_INVALID, CLOSE_AUTH, CLOSE_FLOOD = 4400, 4401, 4429

SECURITY_HEADERS = {
    "Content-Security-Policy": (
        "default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self'; "
        "connect-src 'self'; manifest-src 'self'; base-uri 'none'; form-action 'none'; "
        "frame-ancestors 'none'"),
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Cross-Origin-Resource-Policy": "same-origin",
    "Cache-Control": "no-store",
}


def is_lan_address(address) -> bool:
    try:
        ip = ipaddress.ip_address(str(address).split("%")[0])
    except ValueError:
        return False
    ip = getattr(ip, "ipv4_mapped", None) or ip
    if ip.is_unspecified or ip.is_multicast:
        return False
    return ip.is_loopback or ip.is_link_local or ip.is_private


def _host_allowed(host: str) -> bool:
    """Only IP literals and our own names, which defeats DNS rebinding."""
    if host.startswith("["):
        name = host[1:].partition("]")[0]
    else:
        name = host.rsplit(":", 1)[0] if host.count(":") == 1 else host
    try:
        ipaddress.ip_address(name)
        return True
    except ValueError:
        pass
    own = socket.gethostname().lower()
    short = own.split(".")[0]
    return name.lower().rstrip(".") in {"localhost", own, short, f"{short}.local"}


def _same_origin(request) -> bool:
    return request.headers.get("Origin") == f"http://{request.headers.get('Host', '')}"


def _error(status, code, **extra):
    return web.json_response({"error": code, **extra}, status=status)


@web.middleware
async def _guard(request, handler):
    if not is_lan_address(request.remote) or not _host_allowed(request.headers.get("Host", "")):
        raise web.HTTPForbidden()
    return await handler(request)


class _Remote:
    def __init__(self, dispatcher, typer, pairing, tokens, settings, auth_timeout):
        self.d = dispatcher
        self.typer = typer
        self.pairing = pairing
        self.tokens = tokens
        self.settings = settings
        self.auth_timeout = auth_timeout
        self.sockets = {}            # websocket -> [client ip, authenticated]

    async def pair(self, request):
        if not _same_origin(request):
            return _error(403, "origin")
        if request.content_type != "application/json":
            return _error(400, "bad_request")
        try:
            body = json.loads(await request.read())
        except (ValueError, RecursionError):
            return _error(400, "bad_request")
        if not isinstance(body, dict) or set(body) != {"pin"}:
            return _error(400, "bad_request")
        result = self.pairing.attempt(request.remote, body["pin"])
        if result.ok:
            log.info("phone paired: %s", request.remote)
            return web.json_response({"token": self.tokens.issue()})
        if result.retry_after:
            response = _error(429, "locked", retryAfter=result.retry_after)
            response.headers["Retry-After"] = str(result.retry_after)
            return response
        return _error(403, "bad_pin")

    async def websocket(self, request):
        if not _same_origin(request):
            raise web.HTTPForbidden()
        pending = sum(1 for ip, authed in self.sockets.values() if ip == request.remote and not authed)
        if len(self.sockets) >= MAX_CONNECTIONS or pending >= MAX_UNAUTH_PER_IP:
            raise web.HTTPTooManyRequests()
        ws = web.WebSocketResponse(max_msg_size=MAX_MESSAGE, heartbeat=30, compress=False)
        entry = self.sockets[ws] = [request.remote, False]
        try:
            await ws.prepare(request)
            token = await self._authenticate(ws)
            if token is not None:
                entry[1] = True
                await self._session(ws, token)
        except ConnectionError:
            pass
        finally:
            self.sockets.pop(ws, None)
        return ws

    async def _authenticate(self, ws):
        try:
            first = await ws.receive(timeout=self.auth_timeout)
            if first.type is WSMsgType.TEXT:
                message = remote_protocol.parse(first.data)
                if message["t"] == "auth" and self.tokens.verify(message["token"]):
                    return message["token"]
        except (asyncio.TimeoutError, remote_protocol.Invalid):
            pass
        if not ws.closed:
            await ws.close(code=CLOSE_AUTH)
        return None

    async def _session(self, ws, token):
        outbox = asyncio.Queue(maxsize=32)

        def mode_changed(pointer):
            if not outbox.full():
                outbox.put_nowait({"t": "mode", "pointer": pointer})

        async def writer():
            try:
                while True:
                    await ws.send_json(await outbox.get())
            except ConnectionError:
                pass

        settings = self.settings()
        await ws.send_json({"t": "ready", "pointer": self.d.pointer,
                            "language": settings.language, "accent": settings.accent})
        self.d.on_pointer_change(mode_changed)
        sender = asyncio.create_task(writer())
        budget, last = BURST, time.monotonic()
        try:
            async for frame in ws:
                now = time.monotonic()
                budget, last = min(BURST, budget + (now - last) * RATE) - 1, now
                if budget < 0:
                    await ws.close(code=CLOSE_FLOOD)
                    break
                if frame.type is not WSMsgType.TEXT:
                    await ws.close(code=CLOSE_INVALID)
                    break
                try:
                    message = remote_protocol.parse(frame.data)
                    if message["t"] == "auth":
                        raise remote_protocol.Invalid("already authenticated")
                except remote_protocol.Invalid:
                    await ws.close(code=CLOSE_INVALID)
                    break
                if not self.tokens.verify(token):        # revoked meanwhile
                    await ws.close(code=CLOSE_AUTH)
                    break
                await self._execute(message, outbox)
        finally:
            self.d.remove_pointer_listener(mode_changed)
            sender.cancel()

    async def _execute(self, message, outbox):
        kind = message["t"]
        if kind == "key":
            self.d.tap(Action(message["k"]), "phone")
        elif kind == "move":
            self.d.move(message["dx"], message["dy"])
        elif kind == "scroll":
            self.d.scroll(message["dx"], message["dy"])
        elif kind == "click":
            self.d.click(message["b"])
        elif kind == "pointer":
            self.d.set_pointer(message["on"])
        elif kind == "ping":
            await outbox.put({"t": "pong"})
        elif kind == "text":
            self.d.activity()
            try:
                await self.typer.type_text(message["text"])
                await outbox.put({"t": "typed"})
            except TypingError as exc:
                log.warning("text entry failed: %s", exc)
                await outbox.put({"t": "error", "code": "text_failed"})

    async def shutdown(self, app):
        for ws in list(self.sockets):
            if ws.prepared:
                await ws.close(code=WSCloseCode.GOING_AWAY)


def create_app(dispatcher, typer, pairing, tokens, settings, auth_timeout=5.0):
    remote = _Remote(dispatcher, typer, pairing, tokens, settings, auth_timeout)
    app = web.Application(middlewares=[_guard], client_max_size=1024)

    async def add_headers(request, response):
        response.headers.update(SECURITY_HEADERS)
        response.headers["Server"] = "polaris"

    def static(name, content_type):
        async def handler(request):
            return web.Response(body=(WEB_DIR / name).read_bytes(), content_type=content_type,
                                charset="utf-8")
        return handler

    app.on_response_prepare.append(add_headers)
    app.on_shutdown.append(remote.shutdown)
    for path, (name, content_type) in STATIC.items():
        app.router.add_get(path, static(name, content_type))
    app.router.add_post("/api/pair", remote.pair)
    app.router.add_get("/ws", remote.websocket)
    return app


# -- lifecycle -------------------------------------------------------------------

_VIRTUAL = ("lo", "docker", "veth", "br-", "virbr", "tun", "tap", "wg", "tailscale")


def lan_address() -> str:
    """Best guess for the address a phone on the same network should use."""
    candidates = []
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
        try:
            probe.connect(("192.0.2.1", 9))          # no packet is sent
            candidates.append(probe.getsockname()[0])
        except OSError:
            pass
        import fcntl
        for _, name in socket.if_nameindex():
            if name.startswith(_VIRTUAL):
                continue
            try:
                reply = fcntl.ioctl(probe.fileno(), 0x8915,          # SIOCGIFADDR
                                    struct.pack("256s", name.encode()[:15]))
                candidates.append(socket.inet_ntoa(reply[20:24]))
            except OSError:
                continue
    for address in candidates:
        if is_lan_address(address) and not address.startswith(("127.", "169.254.")):
            return address
    return "127.0.0.1"


def write_state(path, data):
    remote_auth.write_private_json(path, data)


class RemoteService:
    """Runs the server exactly while ``remote.phone`` is enabled."""

    def __init__(self, dispatcher, typer, tokens=None, runtime_dir=None, host="0.0.0.0",
                 address=lan_address):
        self.d = dispatcher
        self.typer = typer
        self.tokens = tokens or remote_auth.TokenStore()
        self.pairing = remote_auth.Pairing()
        self.pairing.on_change(self._publish)
        self.state_path = Path(runtime_dir) / "polaris-remote.json" if runtime_dir else None
        self.host = host
        self.address = address
        self.settings = None
        self._runner = None
        self._port = None
        self._published = None
        self._complained = False
        self._lock = asyncio.Lock()

    @property
    def running(self):
        return self._runner is not None

    async def apply(self, settings):
        async with self._lock:
            self.settings = settings
            if self._runner and (not settings.phone or settings.port != self._port):
                await self._stop()
            if not settings.phone:
                self._complained = False
                self._remove_state()
            elif not self._runner:
                await self._start()

    async def tick(self):
        """Periodic upkeep: retry a failed start, follow network changes."""
        async with self._lock:
            if not self.settings or not self.settings.phone:
                return
            if not self._runner:
                await self._start()
            else:
                self._publish()

    async def close(self):
        async with self._lock:
            self.settings = None
            await self._stop()
            self._remove_state()

    async def _start(self):
        port = self.settings.port
        if self.state_path is None:
            self._complain("XDG_RUNTIME_DIR is not set; phone remote disabled")
            return
        app = create_app(self.d, self.typer, self.pairing, self.tokens, lambda: self.settings)
        runner = web.AppRunner(app, access_log=None, shutdown_timeout=2.0)
        await runner.setup()
        try:
            await web.TCPSite(runner, self.host, port).start()
        except OSError as exc:
            await runner.cleanup()
            self._complain(f"cannot listen on port {port}: {exc.strerror}; will retry")
            return
        self._runner, self._port, self._complained = runner, port, False
        self.pairing.rotate()
        self._published = None
        self._publish()
        if self._published is None:          # nobody could ever learn the PIN
            await self._stop()
            return
        log.info("phone remote listening on %s", self._published["url"])

    def _complain(self, text):
        if not self._complained:
            log.error(text)
            self._complained = True

    def _publish(self):
        if not self._runner:
            return
        data = {"url": f"http://{self.address()}:{self._port}/", "pin": self.pairing.pin}
        if data == self._published and self.state_path.exists():
            return
        try:
            write_state(self.state_path, data)
            self._published = data
        except OSError as exc:
            self._complain(f"cannot write {self.state_path}: {exc.strerror}")

    async def _stop(self):
        if self._runner:
            runner, self._runner = self._runner, None
            self._remove_state()
            await runner.cleanup()
            log.info("phone remote stopped")

    def _remove_state(self):
        self._published = None
        if self.state_path is not None:
            try:
                os.unlink(self.state_path)
            except FileNotFoundError:
                pass
            except OSError as exc:
                log.warning("cannot remove %s: %s", self.state_path, exc.strerror)
