"""Fake Emby, Jellyfin, Plex and plex.tv servers on localhost.

They mimic the responses described in the official documentation; they are not
real servers and prove nothing about the behaviour of real ones.
"""
import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

JPEG = b"\xff\xd8\xff\xe0\x00\x10JFIF\x00" + b"\x01" * 200
PNG = b"\x89PNG\r\n\x1a\n" + b"\x02" * 200


class Request:
    def __init__(self, method, path, query, headers, body):
        self.method, self.path, self.query = method, path, query
        self.headers, self.body = headers, body

    def json(self):
        return json.loads(self.body or b"{}")


class Fake:
    """A server whose routes can be replaced by the test: (method, path) -> function."""

    def __init__(self, ssl_context=None):
        self.requests = []
        self.routes = {}
        fake = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def handle_one(self):
                parts = urlsplit(self.path)
                length = int(self.headers.get("Content-Length") or 0)
                request = Request(self.command, parts.path, parse_qs(parts.query),
                                  self.headers, self.rfile.read(length))
                fake.requests.append(request)
                route = fake.routes.get((self.command, parts.path)) or fake.fallback
                try:
                    reply = route(request)
                    if callable(reply):  # raw control of the connection
                        reply(self)
                        return
                    status, body, headers = (list(reply) + [None, None])[:3]
                    if isinstance(body, (dict, list)):
                        body = json.dumps(body).encode()
                        headers = {"Content-Type": "application/json", **(headers or {})}
                    body = body or b""
                    self.send_response(status)
                    headers = headers or {}
                    for key, value in headers.items():
                        self.send_header(key, value)
                    if "Content-Length" not in headers:
                        self.send_header("Content-Length", str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)
                except (BrokenPipeError, ConnectionError):
                    pass

            do_GET = do_POST = handle_one

        class Server(ThreadingHTTPServer):
            daemon_threads = True

            def handle_error(self, request, client_address):
                pass

        self.server = Server(("127.0.0.1", 0), Handler)
        if ssl_context:
            self.server.socket = ssl_context.wrap_socket(self.server.socket, server_side=True)
        self.scheme = "https" if ssl_context else "http"
        self.port = self.server.server_address[1]
        self.url = f"{self.scheme}://127.0.0.1:{self.port}"
        threading.Thread(target=self.server.serve_forever, args=(0.05,), daemon=True).start()
        self.stopped = False

    def fallback(self, request):
        return 404, b"not found"

    def route(self, method, path, function):
        self.routes[(method, path)] = function

    def stop(self):
        if not self.stopped:
            self.stopped = True
            self.server.shutdown()
            self.server.server_close()


def slow(handler):
    """Headers, then a body which never finishes."""
    handler.send_response(200)
    handler.send_header("Content-Type", "application/json")
    handler.send_header("Content-Length", "100000")
    handler.end_headers()
    try:
        for _ in range(200):
            handler.wfile.write(b" ")
            handler.wfile.flush()
            time.sleep(0.1)
    except OSError:
        pass


# ---------------------------------------------------------------- Jellyfin / Emby

def episode(item_id="e1", played="2026-11-30T20:00:00.1234567Z", **extra):
    item = {
        "Id": item_id, "Name": "Pilot", "Type": "Episode", "SeriesName": "The Show",
        "SeriesId": "s1", "ParentIndexNumber": 2, "IndexNumber": 5, "ProductionYear": 2024,
        "Genres": ["Drama", "Sci-Fi"], "Overview": "Something happens.",
        "RunTimeTicks": 40 * 60 * 10_000_000,
        "UserData": {"PlaybackPositionTicks": 10 * 60 * 10_000_000, "LastPlayedDate": played},
        "ImageTags": {"Primary": "tagprimary"},
        "BackdropImageTags": [],
        "ParentBackdropItemId": "s1", "ParentBackdropImageTags": ["tagback"],
    }
    item.update(extra)
    return item


def movie(item_id="m1", played="2026-11-29T20:00:00Z", **extra):
    item = {
        "Id": item_id, "Name": "A Movie", "Type": "Movie", "ProductionYear": 1999,
        "Genres": ["Action"], "Overview": "Boom.",
        "RunTimeTicks": 100 * 60 * 10_000_000,
        "UserData": {"PlaybackPositionTicks": 75 * 60 * 10_000_000, "LastPlayedDate": played},
        "ImageTags": {"Primary": "poster", "Thumb": "thumbtag"},
        "BackdropImageTags": ["mback"],
    }
    item.update(extra)
    return item


class MediaBrowser(Fake):
    """kind = "jellyfin" or "emby"."""

    def __init__(self, kind="jellyfin", items=None, legacy=False, **kw):
        super().__init__(**kw)
        self.kind = kind
        self.items = items if items is not None else [episode(), movie()]
        self.token = f"{kind}-token-SECRET123"
        self.password = "correct horse"
        self.server_id = f"{kind}serverid01"
        self.prefix = "/emby" if kind == "emby" else ""
        p = self.prefix
        info = {"Id": self.server_id, "ServerName": f"My {kind}",
                "Version": "10.8.13" if legacy else ("4.9.1.0" if kind == "emby" else "10.11.2")}
        if kind == "jellyfin":
            info["ProductName"] = "Jellyfin Server"
        self.route("GET", p + "/System/Info/Public", lambda r: (200, info))
        self.route("POST", p + "/Users/AuthenticateByName", self.login)
        self.route("GET", p + "/Users/Me", self.guard(
            lambda r: (200, {"Id": "user1", "Name": "alice"}) if kind == "jellyfin"
            else (404, b"")))
        self.route("GET", p + "/Users", self.guard(
            lambda r: (200, [{"Id": "user1", "Name": "alice"}])))
        resume = self.guard(lambda r: (200, {"Items": self.items,
                                             "TotalRecordCount": len(self.items)}))
        if kind == "emby" or legacy:
            self.route("GET", p + "/Users/user1/Items/Resume", resume)
        else:
            self.route("GET", p + "/UserItems/Resume", resume)
        self.route("POST", p + "/Sessions/Logout", self.guard(lambda r: (204, b"")))

    def authorization(self, request):
        if self.kind == "emby":
            return request.headers.get("X-Emby-Authorization", "")
        return request.headers.get("Authorization", "")

    def guard(self, function):
        def checked(request):
            if self.kind == "emby":
                ok = request.headers.get("X-Emby-Token") == self.token
            else:
                header = request.headers.get("Authorization", "")
                ok = header.startswith("MediaBrowser ") and f'Token="{self.token}"' in header
            return function(request) if ok else (401, b"Access token is invalid or expired.")
        return checked

    def login(self, request):
        scheme = "Emby " if self.kind == "emby" else "MediaBrowser "
        header = self.authorization(request)
        if not (header.startswith(scheme) and 'DeviceId="' in header and 'Client="' in header):
            return 400, b"bad header"
        body = request.json()
        if body.get("Username") != "alice" or body.get("Pw") != self.password:
            return 401, b"Invalid username or password"
        return 200, {"AccessToken": self.token, "ServerId": self.server_id,
                     "User": {"Id": "user1", "Name": "alice"}}

    def fallback(self, request):
        if "/Images/" in request.path and request.path.startswith(self.prefix + "/Items/"):
            return 200, JPEG, {"Content-Type": "image/jpeg"}
        return 404, b""


# ---------------------------------------------------------------- Plex

def plex_episode(key="101", viewed=1_764_600_000, **extra):
    item = {
        "ratingKey": key, "type": "episode", "title": "Chapter One",
        "grandparentTitle": "Plex Show", "parentIndex": 1, "index": 3, "year": 2023,
        "summary": "An episode.", "Genre": [{"tag": "Mystery"}],
        "duration": 50 * 60 * 1000, "viewOffset": 25 * 60 * 1000, "lastViewedAt": viewed,
        "thumb": f"/library/metadata/{key}/thumb/1", "art": f"/library/metadata/{key}/art/1",
        "grandparentArt": "/library/metadata/100/art/1",
    }
    item.update(extra)
    return item


class Plex(Fake):
    def __init__(self, items=None, machine="abcdef0123456789abcdef0123456789abcdef01", **kw):
        super().__init__(**kw)
        self.machine = machine
        self.token = "plex-server-token-SECRET"
        self.items = items if items is not None else [plex_episode()]
        self.route("GET", "/identity", lambda r: (200, {"MediaContainer": {
            "machineIdentifier": self.machine, "version": "1.41.0"}}))
        hub = self.guard(lambda r: (200, {"MediaContainer": {"size": len(self.items),
                                                             "Metadata": self.items}}))
        self.route("GET", "/hubs/continueWatching/items", hub)
        self.route("GET", "/photo/:/transcode", self.guard(
            lambda r: (200, JPEG, {"Content-Type": "image/jpeg"})))

    def guard(self, function):
        def checked(request):
            if request.headers.get("X-Plex-Token") != self.token:
                return 401, b"Unauthorized"
            return function(request)
        return checked


class PlexTV(Fake):
    """The PIN flow and the resource list of plex.tv."""

    def __init__(self, servers=(), polls=1):
        super().__init__()
        self.account = "plex-account-token-SECRET"
        self.polls = polls
        self.servers = list(servers)
        self.route("POST", "/api/v2/pins", self.create)
        self.route("GET", "/api/v2/pins/4242", self.check)
        self.route("GET", "/api/v2/resources", self.resources)

    def create(self, request):
        if not request.headers.get("X-Plex-Client-Identifier"):
            return 400, {"errors": []}
        return 201, {"id": 4242, "code": "WXYZ", "expiresIn": 900, "authToken": None}

    def check(self, request):
        self.polls -= 1
        return 200, {"id": 4242, "code": "WXYZ", "expiresIn": 800,
                     "authToken": self.account if self.polls < 0 else None}

    def resources(self, request):
        if request.headers.get("X-Plex-Token") != self.account:
            return 401, {"errors": []}
        result = [{"name": "A player", "provides": "player", "clientIdentifier": "p",
                   "connections": []}]
        for plex, connections in self.servers:
            result.append({"name": "Living room", "provides": "server",
                           "clientIdentifier": plex.machine, "accessToken": plex.token,
                           "owned": True, "connections": connections or [
                               {"protocol": "http", "uri": plex.url, "local": True,
                                "relay": False}]})
        return 200, result
