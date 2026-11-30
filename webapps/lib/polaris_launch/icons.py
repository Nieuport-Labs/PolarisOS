"""Fetch the icon of a user-added web application from the site itself.

Only http(s), bounded in time and size, raster images only. A public site may
not point the TV at addresses inside the local network.
"""
import ipaddress
import signal
import socket
import time
import urllib.request
from html.parser import HTMLParser
from urllib.parse import urljoin, urlsplit

from .util import valid_url

PAGE_LIMIT = 512 * 1024
ICON_LIMIT = 1024 * 1024
TOTAL_SECONDS = 10
USER_AGENT = "PolarisOS/1.0 (icon fetch)"


def is_private(url):
    """True if the host resolves to any non-public address; None if it does not resolve."""
    try:
        infos = socket.getaddrinfo(urlsplit(url).hostname, None, type=socket.SOCK_STREAM)
        return any(not ipaddress.ip_address(i[4][0].split("%")[0]).is_global for i in infos)
    except (OSError, ValueError, UnicodeError):
        return None


def allowed(url, origin_private):
    if not valid_url(url):
        return False
    private = is_private(url)
    return private is False or (private is True and origin_private)


class _Redirects(urllib.request.HTTPRedirectHandler):
    max_redirections = 5

    def __init__(self, origin_private):
        self.origin_private = origin_private

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not allowed(newurl, self.origin_private):
            return None
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _opener(origin_private):
    # Built by hand so that no file:, ftp: or data: handler exists at all.
    opener = urllib.request.OpenerDirector()
    for handler in (urllib.request.ProxyHandler(), urllib.request.HTTPHandler(),
                    urllib.request.HTTPSHandler(), urllib.request.HTTPDefaultErrorHandler(),
                    urllib.request.HTTPErrorProcessor(), _Redirects(origin_private)):
        opener.add_handler(handler)
    return opener


def _get(opener, url, limit, deadline):
    """(final url, body); the body may exceed `limit` by one chunk."""
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with opener.open(request, timeout=4) as response:
        data = bytearray()
        while len(data) <= limit:
            if time.monotonic() >= deadline:
                raise TimeoutError
            chunk = response.read1(65536)
            if not chunk:
                break
            data += chunk
        return response.url, bytes(data)


def extension_for(data):
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if data.startswith(b"\xff\xd8\xff"):
        return "jpg"
    if data.startswith((b"GIF87a", b"GIF89a")):
        return "gif"
    if data.startswith(b"\x00\x00\x01\x00"):
        return "ico"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "webp"
    return None


class _Links(HTMLParser):
    def __init__(self):
        super().__init__()
        self.found = []  # (size, href)

    def handle_starttag(self, tag, attrs):
        a = {k: v or "" for k, v in attrs}
        rel = a.get("rel", "").lower().split()
        if tag != "link" or not a.get("href"):
            return
        apple = any(r.startswith("apple-touch-icon") for r in rel)
        if not apple and "icon" not in rel:
            return
        sizes = [int(s.split("x")[0]) for s in a.get("sizes", "").lower().split()
                 if s.split("x")[0].isdecimal() and len(s) < 12]
        self.found.append((max(sizes, default=180 if apple else 32), a["href"].strip()))


class _Deadline(BaseException):
    pass


def _alarm(signum, frame):
    raise _Deadline


def _fetch(url):
    deadline = time.monotonic() + TOTAL_SECONDS - 1
    origin_private = is_private(url)
    if origin_private is None:
        return None
    opener = _opener(origin_private)
    candidates, base = [], url
    try:
        # Leave time for the icon itself even if the page is slow.
        base, page = _get(opener, url, PAGE_LIMIT, time.monotonic() + 4)
        links = _Links()
        links.feed(page[:PAGE_LIMIT].decode("utf-8", "replace"))
        candidates = [urljoin(base, h) for _, h in sorted(links.found, key=lambda x: -x[0])[:4]]
    except Exception:
        pass
    try:
        candidates.append(urljoin(base, "/favicon.ico"))
    except ValueError:
        pass
    for candidate in candidates:
        if time.monotonic() >= deadline:
            break
        try:
            if not allowed(candidate, origin_private):
                continue
            _, data = _get(opener, candidate, ICON_LIMIT, deadline)
        except Exception:
            continue
        kind = extension_for(data)
        if kind and len(data) <= ICON_LIMIT:
            return kind, data
    return None


def fetch(url):
    """(file extension, bytes) or None. Never raises, never takes much over 10 s."""
    previous = signal.signal(signal.SIGALRM, _alarm)
    signal.setitimer(signal.ITIMER_REAL, TOTAL_SECONDS)
    try:
        return _fetch(url)
    except (_Deadline, Exception):
        return None
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, previous)
