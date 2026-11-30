"""The merged list served from the cache (no network, fast to import)."""
import re
import time

from . import store
from .util import ERRORS, count, item_id, small, tr, with_status

LIMIT = 40
REFRESH_AGE = 30  # seconds after which `continue` asks the servers again
SIGNED_OUT = ("Server není přihlášený.", "The server is not signed in.")
TEXTS = ("type", "title", "subtitle", "episodeTitle", "description")
NUMBERS = ("minutesLeft", "durationMinutes", "lastPlayed")


def _image(server_id, name):
    """The absolute path of a cached picture, or "" (the cache is not trusted)."""
    if not isinstance(name, str) or not re.fullmatch(
            re.escape(server_id) + r"-[0-9a-f]{32}\.(jpg|png|webp)", name):
        return ""
    file = store.images_dir() / name
    return str(file) if file.is_file() else ""


def _item(server, raw, stale):
    if not isinstance(raw, dict) or not item_id(raw.get("itemId")):
        return None
    progress = raw.get("progress")
    genres = raw.get("genres")
    return {
        "id": f"{server['id']}.{raw['itemId']}", "server": server["id"],
        "serverName": str(server.get("name", "")), "serverType": server["type"],
        **{k: raw[k] if isinstance(raw.get(k), str) else "" for k in TEXTS},
        **{k: raw[k] if count(raw.get(k)) is not None else None
           for k in ("season", "episode", "year")},
        **{k: count(raw.get(k)) or 0 for k in NUMBERS},
        "genres": [g for g in genres if isinstance(g, str)] if isinstance(genres, list) else [],
        "progress": progress if isinstance(progress, (int, float)) and 0 <= progress <= 1 else 0,
        "stale": stale,
        "backdrop": _image(server["id"], raw.get("backdrop")),
        "thumbnail": _image(server["id"], raw.get("thumbnail")),
    }


def build():
    """(answer without "refreshing", whether a refresh is due)."""
    now = time.time()
    merged, servers, due = [], [], False
    for order, server in enumerate(store.load()["servers"]):
        signed = store.signed_in(server)
        cache = store.read_cache(server) if signed else {}
        state = cache.get("state") if cache.get("state") in (*ERRORS, "ok") else "never"
        updated, checked = count(cache.get("updated")) or 0, count(cache.get("checked")) or 0
        if not signed:
            state, error = "signedout", tr(*SIGNED_OUT)
        else:
            error = with_status(tr(*ERRORS[state]), small(cache.get("status"), 100, 599)) \
                if state in ERRORS else ""
            due = due or state == "never" or not -60 <= now - checked <= REFRESH_AGE
        servers.append({"id": server["id"], "name": str(server.get("name", "")),
                        "type": server["type"], "state": state, "updated": updated,
                        "error": error})
        raw = cache.get("items")
        for position, entry in enumerate(raw if isinstance(raw, list) else []):
            item = _item(server, entry, state != "ok")
            if item:
                merged.append(((-item["lastPlayed"], order, position), item))
    merged.sort(key=lambda pair: pair[0])
    answer = {"items": [item for _, item in merged[:LIMIT]], "servers": servers,
              "updated": max((s["updated"] for s in servers), default=0)}
    return answer, due


def find(item):
    """(server, item id) of a listed entry, or None."""
    server_id, _, own = str(item).partition(".")
    if not item_id(own):
        return None
    server = store.find(store.load(), server_id)
    if not server or not store.signed_in(server):
        return None
    raw = store.read_cache(server).get("items")
    if any(isinstance(e, dict) and e.get("itemId") == own
           for e in (raw if isinstance(raw, list) else [])):
        return server, own
    return None
