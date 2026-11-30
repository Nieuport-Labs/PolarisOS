"""HTTP with the limits a TV needs.

Only http and https; TLS is always verified; every request has a size limit and
a total deadline; redirects never leave the server the request was meant for.
"""
import http.client
import json
import socket
import ssl
import threading
from urllib.parse import urlencode, urljoin, urlsplit

from .util import MediaError, env_number

JSON_LIMIT = 4 * 1024 * 1024
IMAGE_LIMIT = 8 * 1024 * 1024
MAX_REDIRECTS = 3
REDIRECTS = (301, 302, 303, 307, 308)
PORTS = {"http": 80, "https": 443}


def timeout():
    """Seconds one socket operation may take; a whole request may take twice that."""
    return env_number("POLARIS_MEDIA_TIMEOUT", 8.0)


def tls_context(ca_file=None):
    context = ssl.create_default_context()
    if ca_file:
        context.load_verify_locations(cafile=ca_file)
        # Home-made certificates often lack extensions which strict mode demands.
        context.verify_flags &= ~getattr(ssl, "VERIFY_X509_STRICT", 0)
    return context


def _origin(url):
    parts = urlsplit(url)
    return parts.scheme, (parts.hostname or "").lower(), parts.port or PORTS.get(parts.scheme)


def _may_follow(old, new):
    """The same origin, or the same host upgraded from http to https."""
    before, after = _origin(old), _origin(new)
    if before == after:
        return True
    return (before[0], after[0]) == ("http", "https") and before[1] == after[1] and (
        before[2] == after[2] or (before[2], after[2]) == (80, 443))


def _once(url, method, headers, body, limit, ca_file):
    """(status, headers, body) of a single exchange, without following anything."""
    try:
        parts = urlsplit(url)
        host, port = parts.hostname, parts.port or PORTS.get(parts.scheme)
    except ValueError:
        raise MediaError.of("invalid") from None
    if parts.scheme not in ("http", "https") or not host:
        raise MediaError.of("invalid")
    seconds = timeout()
    expired = threading.Event()
    connection = watchdog = None
    try:
        if parts.scheme == "https":
            try:
                context = tls_context(ca_file)
            except (OSError, ValueError):
                raise MediaError.of("tls") from None
            connection = http.client.HTTPSConnection(host, port, timeout=seconds,
                                                     context=context)
        else:
            connection = http.client.HTTPConnection(host, port, timeout=seconds)
        connection.connect()
        sock = connection.sock

        def cut():
            expired.set()
            try:
                sock.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass

        # A per-read timeout alone would let a trickling server hold us for ever.
        watchdog = threading.Timer(seconds * 2, cut)
        watchdog.daemon = True
        watchdog.start()
        path = (parts.path or "/") + (f"?{parts.query}" if parts.query else "")
        connection.request(method, path, body=body,
                           headers={"Accept-Encoding": "identity", "Connection": "close",
                                    "User-Agent": "PolarisOS-media/1.0", **headers})
        response = connection.getresponse()
        if response.status in REDIRECTS or not 200 <= response.status < 300:
            return response.status, response.headers, b""
        if response.length is not None and response.length > limit:
            raise MediaError.of("invalid")
        data = bytearray()
        while True:
            chunk = response.read(65536)
            if not chunk:
                break
            data += chunk
            if len(data) > limit:
                raise MediaError.of("invalid")
        if expired.is_set() or response.length:  # cut off before the announced end
            raise MediaError.of("offline")
        return response.status, response.headers, bytes(data)
    except ssl.SSLError:
        raise MediaError.of("offline" if expired.is_set() else "tls") from None
    except (OSError, UnicodeError):
        raise MediaError.of("offline") from None
    except (http.client.HTTPException, ValueError):
        raise MediaError.of("offline" if expired.is_set() else "invalid") from None
    finally:
        if watchdog:
            watchdog.cancel()
        if connection:
            connection.close()


def fetch(url, method="GET", headers=None, body=None, query=None, limit=JSON_LIMIT,
          ca_file=None):
    """(final URL, body) of a successful request, else MediaError."""
    if query:
        url += ("&" if "?" in url else "?") + urlencode(query)
    for _ in range(MAX_REDIRECTS + 1):
        status, reply, data = _once(url, method, headers or {}, body, limit, ca_file)
        if status in REDIRECTS:
            target = reply.get("Location")
            try:
                target = urljoin(url, target) if target else None
                allowed = target is not None and _may_follow(url, target)
            except ValueError:
                allowed = False
            # A request with a body is only repeated where the status says so.
            if not allowed or (method != "GET" and status not in (307, 308)):
                raise MediaError.of("redirect", status)
            url = target
            continue
        if status in (401, 403):
            raise MediaError.of("auth", status)
        if not 200 <= status < 300:
            raise MediaError.of("http", status)
        return url, data
    raise MediaError.of("redirect")


def parse_json(data):
    try:
        return json.loads(data)
    except (ValueError, RecursionError):
        raise MediaError.of("invalid") from None


def get_json(url, expect=dict, **options):
    headers = {"Accept": "application/json", **options.pop("headers", {})}
    value = parse_json(fetch(url, headers=headers, **options)[1])
    if not isinstance(value, expect):
        raise MediaError.of("invalid")
    return value


def image_extension(data):
    """The file type judged from the content; the server's claim is ignored."""
    if data.startswith(b"\xff\xd8\xff"):
        return "jpg"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "webp"
    return None
