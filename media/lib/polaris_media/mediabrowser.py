"""Emby and Jellyfin, which share most of their REST API.

Emby:     dev.emby.media/doc/restapi (base path /emby, X-Emby-* headers)
Jellyfin: "Authorization: MediaBrowser ..." (the X-Emby-* forms are gone in 12.0);
          /UserItems/Resume since 10.9, /Users/{id}/Items/Resume before.
"""
import json
import re
import socket
from datetime import datetime, timezone
from urllib.parse import quote, urlencode

from . import VERSION, items, net, store
from .util import TOKEN_RE, MediaError, count, item_id, text

LIMIT = 20
TICKS = 10_000_000  # per second
TAG_RE = re.compile(r"[A-Za-z0-9_-]{1,128}")


def api(server):
    base = server["url"]
    if server["type"] == "emby" and not base.lower().endswith("/emby"):
        base += "/emby"
    return base


def headers(server, token=None):
    host = quote(socket.gethostname()[:60] or "PolarisOS", safe="")
    client = (f'Client="PolarisOS", Device="{host}", DeviceId="{store.client_id()}", '
              f'Version="{VERSION}"')
    if server["type"] == "emby":
        result = {"X-Emby-Authorization": f"Emby {client}"}
        if token:
            result["X-Emby-Token"] = token
    else:
        suffix = f', Token="{token}"' if token else ""
        result = {"Authorization": f"MediaBrowser {client}{suffix}"}
    return result


def _get(server, path, query=None, token=None, expect=dict):
    return net.get_json(api(server) + path, expect=expect, query=query,
                        headers=headers(server, token or server.get("token")),
                        ca_file=store.ca_file(server))


def probe(server, ca_file=None):
    """Ask who is there (no credentials). May upgrade server["url"] to https."""
    asked = api(server) + "/System/Info/Public"
    final, body = net.fetch(asked, headers={"Accept": "application/json"},
                            ca_file=ca_file or store.ca_file(server))
    info = net.parse_json(body)
    if not isinstance(info, dict) or not item_id(info.get("Id")):
        raise MediaError.of("invalid")
    jellyfin = "jellyfin" in str(info.get("ProductName", "")).lower()
    if jellyfin != (server["type"] == "jellyfin"):
        raise MediaError("Na této adrese neběží zvolený typ serveru (Jellyfin/Emby).",
                         "This address does not run the chosen kind of server (Jellyfin/Emby).")
    if final != asked and final.startswith("https://") and final.endswith("/System/Info/Public"):
        base = final[:-len("/System/Info/Public")]
        if server["type"] == "emby" and base.endswith("/emby") \
                and not server["url"].endswith("/emby"):
            base = base[:-len("/emby")]
        server["url"] = base
    return {"serverId": info["Id"], "name": text(info.get("ServerName"), 80),
            "version": text(info.get("Version"), 40)}


def _account(user, token, source):
    if not isinstance(user, dict) or not item_id(user.get("Id")) \
            or not isinstance(token, str) or not TOKEN_RE.fullmatch(token):
        raise MediaError.of("invalid")
    return {"token": token, "tokenSource": source, "userId": user["Id"],
            "user": text(user.get("Name"), 80)}


def login_password(server, user, password):
    try:
        _, body = net.fetch(
            api(server) + "/Users/AuthenticateByName", method="POST",
            headers={**headers(server), "Content-Type": "application/json",
                     "Accept": "application/json"},
            body=json.dumps({"Username": user, "Pw": password}).encode(),
            ca_file=store.ca_file(server))
    except MediaError as e:
        if e.status in (400, 401, 403):
            raise MediaError("Nesprávné jméno nebo heslo.", "Wrong user name or password.",
                             code="auth", status=e.status) from None
        raise
    reply = net.parse_json(body)
    if not isinstance(reply, dict):
        raise MediaError.of("invalid")
    return _account(reply.get("User"), reply.get("AccessToken"), "password")


def _named_user(server, token, user, paths):
    for path in paths:
        try:
            users = _get(server, path, token=token, expect=list)
        except MediaError as e:
            if path == paths[-1]:
                raise
            if e.status not in (401, 403, 404):
                raise
            continue
        for entry in users:
            if isinstance(entry, dict) and str(entry.get("Name", "")).casefold() == user.casefold():
                return entry
    raise MediaError("Uživatel tohoto jména na serveru nebyl nalezen.",
                     "No user of that name was found on the server.")


def login_token(server, token, user=None, user_id=None):
    needs_user = MediaError(
        "K tomuto tokenu zadejte i uživatele volbou --user nebo --user-id.",
        "Name the user of this token with --user or --user-id.")
    if user_id:
        if not item_id(user_id):
            raise MediaError("Neplatné id uživatele.", "Invalid user id.")
        found = {"Id": user_id, "Name": user or ""}
    elif server["type"] == "jellyfin":
        try:
            found = _get(server, "/Users/Me", token=token)
        except MediaError as e:
            if e.status not in (400, 404):  # an API key belongs to no user
                raise
            if not user:
                raise needs_user from None
            found = _named_user(server, token, user, ["/Users"])
    elif user:
        found = _named_user(server, token, user, ["/Users", "/Users/Public"])
    else:
        raise needs_user
    account = _account(found, token, "token")
    resume({**server, **account})  # proves that the token works for this user
    return account


def logout(server):
    # A token typed in by the user may be shared with something else: leave it.
    if server.get("tokenSource") == "password":
        net.fetch(api(server) + "/Sessions/Logout", method="POST",
                  headers=headers(server, server.get("token")), ca_file=store.ca_file(server))


def _time(value):
    if not isinstance(value, str):
        return 0
    try:
        parsed = datetime.fromisoformat(re.sub(r"\.\d+", "", value.strip()[:40]))
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        return int(parsed.timestamp())
    except (ValueError, OverflowError, OSError):
        return 0


def _image(owner, kind, tag, width):
    if not item_id(owner) or not isinstance(tag, str) or not TAG_RE.fullmatch(tag):
        return None
    index = "/0" if kind == "Backdrop" else ""
    return (f"/Items/{owner}/Images/{kind}{index}",
            urlencode({"maxWidth": width, "tag": tag}))


def _first(value):
    return value[0] if isinstance(value, list) and value else None


def _normalise(raw):
    if not isinstance(raw, dict):
        return None
    own = item_id(raw.get("Id"))
    if not own:
        return None
    kind = {"Episode": "episode", "Movie": "movie"}.get(str(raw.get("Type")), "video")
    tags = raw.get("ImageTags") if isinstance(raw.get("ImageTags"), dict) else {}
    data = raw.get("UserData") if isinstance(raw.get("UserData"), dict) else {}

    def backdrop(width):
        return _image(own, "Backdrop", _first(raw.get("BackdropImageTags")), width) or _image(
            raw.get("ParentBackdropItemId"), "Backdrop",
            _first(raw.get("ParentBackdropImageTags")), width)

    # The row shows 16:9 pictures: an episode's primary image is a still, a
    # movie's primary image is a poster.
    primary = _image(own, "Primary", tags.get("Primary"), 640)
    wide = _image(own, "Thumb", tags.get("Thumb"), 640) or _image(
        raw.get("ParentThumbItemId"), "Thumb", raw.get("ParentThumbImageTag"), 640)
    choices = (primary, wide, backdrop(640)) if kind == "episode" \
        else (wide, backdrop(640), primary)
    genres = raw.get("Genres") if isinstance(raw.get("Genres"), list) else []
    return items.make(
        own, kind, raw.get("Name"), raw.get("SeriesName"), raw.get("ParentIndexNumber"),
        raw.get("IndexNumber"), raw.get("ProductionYear"), genres, raw.get("Overview"),
        count(data.get("PlaybackPositionTicks")), count(raw.get("RunTimeTicks")), TICKS,
        _time(data.get("LastPlayedDate")),
        [c for c in (backdrop(1920),) if c], [c for c in choices if c][:1])


def resume(server):
    user = item_id(server.get("userId"))
    if not user:
        raise MediaError.of("auth")
    query = {"Limit": LIMIT, "MediaTypes": "Video", "Fields": "Overview,Genres",
             "EnableImageTypes": "Primary,Backdrop,Thumb"}
    old = f"/Users/{user}/Items/Resume"
    if server["type"] == "emby":
        reply = _get(server, old, query)
    else:
        try:
            reply = _get(server, "/UserItems/Resume", {"userId": user, **query})
        except MediaError as e:
            if e.status != 404:
                raise
            reply = _get(server, old, query)
    found = reply.get("Items")
    if not isinstance(found, list):
        raise MediaError.of("invalid")
    return [item for item in map(_normalise, found[:LIMIT]) if item]


def image_request(server, path, query):
    """The URL and headers for one image."""
    return f"{api(server)}{path}?{query}", headers(server, server.get("token"))


def deep_link(server, item):
    """The details page in the server's own web client."""
    base = server["url"]
    server_id = item_id(server.get("serverId"))
    if server["type"] == "emby":
        if base.lower().endswith("/emby"):
            base = base[:-len("/emby")]
        return f"{base}/web/index.html#!/item?id={item}&serverId={server_id}"
    version = re.match(r"(\d+)\.(\d+)", str(server.get("version", "")))
    old = version and (int(version[1]), int(version[2])) < (10, 9)
    mark = "#!" if old else "#"
    return f"{base}/web/index.html{mark}/details?id={item}&serverId={server_id}"
