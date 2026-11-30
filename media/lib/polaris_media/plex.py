"""Plex Media Server and the plex.tv PIN sign-in.

developer.plex.tv/pms ("Authenticating with Plex", the traditional token flow):
POST plex.tv/api/v2/pins -> the user types the code at plex.tv/link ->
GET plex.tv/api/v2/pins/<id> until authToken is set. The servers of the account
come from clients.plex.tv/api/v2/resources. The newer JWT flow needs Ed25519
signatures, which the Python standard library does not provide.
"""
import os
import re
import socket
import time
from urllib.parse import quote, urlencode

from . import VERSION, items, net, store
from .util import TOKEN_RE, MediaError, clean_url, count, env_number, item_id, text

LIMIT = 20
LINK_URL = "https://plex.tv/link"
WEB_URL = "https://app.plex.tv/desktop"


def _tv():
    return os.environ.get("POLARIS_PLEX_TV_URL") or "https://plex.tv"


def _clients():
    return os.environ.get("POLARIS_PLEX_CLIENTS_URL") or "https://clients.plex.tv"


def headers(token=None):
    host = socket.gethostname()[:60]
    result = {
        "Accept": "application/json",
        "X-Plex-Client-Identifier": store.client_id(),
        "X-Plex-Product": "PolarisOS",
        "X-Plex-Version": VERSION,
        "X-Plex-Platform": "Linux",
        "X-Plex-Device": "PolarisOS",
        "X-Plex-Device-Name": host if re.fullmatch(r"[A-Za-z0-9._-]+", host) else "PolarisOS",
    }
    if token:
        result["X-Plex-Token"] = token
    return result


def _container(server, path, extra=None):
    reply = net.get_json(server["url"] + path,
                         headers={**headers(server.get("token")), **(extra or {})},
                         ca_file=store.ca_file(server))
    container = reply.get("MediaContainer")
    if not isinstance(container, dict):
        raise MediaError.of("invalid")
    return container


def probe(server):
    """/identity needs no token: check who is there before sending one."""
    asked = server["url"] + "/identity"
    final, body = net.fetch(asked, headers={"Accept": "application/json"},
                            ca_file=store.ca_file(server))
    reply = net.parse_json(body)
    container = reply.get("MediaContainer") if isinstance(reply, dict) else None
    if not isinstance(container, dict) or not item_id(container.get("machineIdentifier")):
        raise MediaError.of("invalid")
    if final != asked and final.startswith("https://") and final.endswith("/identity"):
        server["url"] = final[:-len("/identity")]
    return {"serverId": container["machineIdentifier"], "name": "Plex",
            "version": text(container.get("version"), 40)}


def login_token(server, token, user=None, user_id=None):
    account = {"token": token, "tokenSource": "token", "userId": "", "user": ""}
    resume({**server, **account})
    return account


def _image_path(value):
    """A path on the media server itself; foreign addresses are never fetched."""
    if isinstance(value, str) and re.fullmatch(r"/(?!/)[A-Za-z0-9_./:%?=&-]{1,500}", value) \
            and ".." not in value:
        return value
    return None


def _images(path, width, height):
    path = _image_path(path)
    if not path:
        return []
    transcode = urlencode({"url": path, "width": width, "height": height,
                           "minSize": 1, "upscale": 0})
    # The scaled picture first, the original if the server cannot scale.
    direct, _, query = path.partition("?")
    return [("/photo/:/transcode", transcode), (direct, query)]


def _normalise(raw):
    if not isinstance(raw, dict):
        return None
    own = item_id(raw.get("ratingKey"))
    if not own:
        return None
    kind = {"episode": "episode", "movie": "movie"}.get(str(raw.get("type")), "video")
    art = _image_path(raw.get("art")) or _image_path(raw.get("grandparentArt"))
    still = _image_path(raw.get("thumb"))
    thumbnail = (still or art) if kind == "episode" else (art or still)
    genres = raw.get("Genre") if isinstance(raw.get("Genre"), list) else []
    return items.make(
        own, kind, raw.get("title"), raw.get("grandparentTitle"), raw.get("parentIndex"),
        raw.get("index"), raw.get("year"),
        [g.get("tag") for g in genres if isinstance(g, dict)], raw.get("summary"),
        count(raw.get("viewOffset")), count(raw.get("duration")), 1000,
        count(raw.get("lastViewedAt")) or 0,
        _images(art, 1920, 1080), _images(thumbnail, 640, 360))


def resume(server):
    page = {"X-Plex-Container-Start": "0", "X-Plex-Container-Size": str(LIMIT)}
    try:
        container = _container(server, "/hubs/continueWatching/items", page)
    except MediaError as e:
        if e.status != 404:  # an older server
            raise
        container = _container(server, "/library/onDeck", page)
    found = container.get("Metadata", [] if container.get("size") == 0 else None)
    if not isinstance(found, list):
        raise MediaError.of("invalid")
    return [item for item in map(_normalise, found[:LIMIT]) if item]


def image_request(server, path, query):
    return (server["url"] + path + (f"?{query}" if query else ""),
            {**headers(server.get("token")), "Accept": "image/*"})


def deep_link(server, item, web_url):
    """The details page in Plex Web (hosted, or the one set for the app)."""
    base = (web_url or WEB_URL).split("#")[0].rstrip("/")
    if base.endswith("/desktop"):
        base += "/"
    key = quote(f"/library/metadata/{item}", safe="")
    return f"{base}#!/server/{item_id(server.get('serverId'))}/details?key={key}"


# ------------------------------------------------------------------ plex.tv

def candidates(connections):
    """Usable addresses, best first. Plain http only inside the local network."""
    usable = []
    for entry in connections if isinstance(connections, list) else []:
        if not isinstance(entry, dict):
            continue
        url = clean_url(entry.get("uri"))
        local, relay = entry.get("local") is True, entry.get("relay") is True
        if not url or (url.startswith("http:") and (not local or relay)):
            continue
        usable.append(((relay, not local, url.startswith("http:")), url))
    return [url for _, url in sorted(usable, key=lambda c: c[0])][:8]


def resources(account_token):
    """The media servers of the account: machine id, name, token, addresses."""
    reply = net.get_json(_clients() + "/api/v2/resources", expect=list,
                         query={"includeHttps": 1, "includeRelay": 1, "includeIPv6": 1},
                         headers=headers(account_token))
    found = []
    for entry in reply[:50]:
        if not isinstance(entry, dict) or "server" not in str(entry.get("provides")).split(","):
            continue
        machine, token = item_id(entry.get("clientIdentifier")), entry.get("accessToken")
        urls = candidates(entry.get("connections"))
        if machine and urls and isinstance(token, str) and TOKEN_RE.fullmatch(token):
            found.append({"serverId": machine, "token": token, "urls": urls,
                          "name": text(entry.get("name"), 80) or "Plex"})
    return found


def choose_url(server, urls):
    """The first address where the expected server answers, or None."""
    for url in urls:
        trial = {**server, "url": url}
        try:
            if probe(trial)["serverId"] == server["serverId"]:
                return trial["url"]
        except MediaError:
            pass
    return None


def link(show_code):
    """The PIN flow. Calls show_code(code, url, seconds); returns the account token."""
    _, body = net.fetch(_tv() + "/api/v2/pins", method="POST", headers=headers())
    pin = net.parse_json(body)
    if not isinstance(pin, dict) or count(pin.get("id")) is None \
            or not re.fullmatch(r"[A-Za-z0-9]{4,64}", str(pin.get("code"))):
        raise MediaError.of("invalid")
    seconds = min(count(pin.get("expiresIn")) or 900, 1800)
    show_code(pin["code"], LINK_URL, seconds)
    deadline = time.monotonic() + seconds
    interval = env_number("POLARIS_PLEX_POLL", 2.0)
    while time.monotonic() < deadline:
        time.sleep(interval)
        try:
            state = net.get_json(f"{_tv()}/api/v2/pins/{int(pin['id'])}",
                                 query={"code": pin["code"]}, headers=headers())
        except MediaError as e:
            if e.status == 404:  # plex.tv forgot the code
                break
            continue  # a passing network error or rate limit
        token = state.get("authToken")
        if isinstance(token, str) and TOKEN_RE.fullmatch(token):
            return token
    raise MediaError("Kód vypršel dřív, než byl potvrzen, zkuste to znovu.",
                     "The code expired before it was confirmed, try again.")
