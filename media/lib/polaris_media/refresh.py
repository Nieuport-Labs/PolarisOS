"""Fetch every server into the cache; one broken server never affects another."""
import fcntl
import hashlib
import os
import threading
import time

from . import accounts, net, store
from .util import MediaError, env_number, lock_file, write_atomic

IMAGE_SECONDS = 60  # per server and refresh
TOTAL_SECONDS = 150
EXTENSIONS = ("jpg", "png", "webp")


def cache_limit():
    return int(env_number("POLARIS_MEDIA_CACHE_MB", 200) * 1024 * 1024)


# ------------------------------------------------------------------- images

def _existing(stem):
    for extension in EXTENSIONS:
        file = store.images_dir() / f"{stem}.{extension}"
        if file.is_file():
            return file
    return None


def _stem(server, requests):
    key = "?".join(requests[0]).encode()
    return f"{server['id']}-{hashlib.sha256(key).hexdigest()[:32]}"


def _download(server, stem, requests, room):
    handler = accounts.backend(server)
    for path, query in requests:
        url, headers = handler.image_request(server, path, query)
        try:
            data = net.fetch(url, headers=headers, limit=net.IMAGE_LIMIT,
                             ca_file=store.ca_file(server))[1]
        except MediaError as e:
            if e.code in ("offline", "tls", "auth"):
                raise  # the server is gone: do not try every other picture
            continue
        extension = net.image_extension(data)
        if extension and len(data) <= room:
            file = store.images_dir() / f"{stem}.{extension}"
            write_atomic(file, data)
            return file
    return None


def _pictures(server, items, wanted, budget):
    """Fill in the file names, downloading what is missing, newest items first."""
    deadline = time.monotonic() + IMAGE_SECONDS
    used, online = {}, True
    for item, requests in zip(items, wanted):
        for kind in ("backdrop", "thumbnail"):
            item[kind] = ""
            if not requests[kind]:
                continue
            stem = _stem(server, requests[kind])
            if stem not in used:
                room = budget - sum(size for _, size in used.values())
                file = _existing(stem)
                if file is None and online and room > 0 and time.monotonic() < deadline:
                    try:
                        file = _download(server, stem, requests[kind], room)
                    except MediaError:
                        online = False
                    except OSError:
                        file = None  # a full disk must not lose the list
                if file is None:
                    continue
                size = file.stat().st_size
                if size > room:
                    file.unlink(missing_ok=True)
                    continue
                used[stem] = (file.name, size)
            item[kind] = used[stem][0]


# ------------------------------------------------------------------ servers

def _fetch(server):
    """(possibly updated server, items) after checking who answers."""
    handler = accounts.backend(server)
    trial = dict(server)
    if handler.probe(trial)["serverId"] != server.get("serverId"):
        raise MediaError.of("identity")
    return trial, handler.resume(trial)


def refresh_server(server, budget):
    old = store.read_cache(server)
    now = int(time.time())
    try:
        try:
            used, items = _fetch(server)
        except MediaError as e:
            moved = None
            if server["type"] == "plex" and e.code in ("offline", "tls", "auth", "identity"):
                moved = accounts.rediscover(server)
            if not moved:
                raise
            server = moved
            used, items = _fetch(server)
    except Exception as e:  # keep the stale list, remember why
        state, status = (e.code, e.status) if isinstance(e, MediaError) else ("error", 0)
        store.write_cache(server, {"items": [], "updated": 0, **old, "state": state,
                                   "status": status, "checked": now})
        store.touch_stamp()
        return
    wanted = [item.pop("images") for item in items]
    for item, requests in zip(items, wanted):
        for kind in ("backdrop", "thumbnail"):
            file = _existing(_stem(server, requests[kind])) if requests[kind] else None
            item[kind] = file.name if file else ""
    result = {"state": "ok", "updated": now, "checked": now, "items": items}
    if not store.write_cache(server, result):
        return
    store.touch_stamp()  # the text can be shown before the pictures arrive
    keep = {f"{_stem(server, r)}.{extension}" for requests in wanted
            for r in requests.values() if r for extension in EXTENSIONS}
    store.drop_images(server["id"], keep)
    _pictures(used, items, wanted, budget)
    if store.write_cache(server, result):
        store.touch_stamp()
    elif not store.find(store.load(), server["id"]):
        store.drop_cache(server["id"])  # removed while we were downloading


def _drop_orphans(known):
    for file in store.images_dir().glob(".tmp-*"):  # left by a killed refresh
        file.unlink(missing_ok=True)
    for file in [*store.cache_dir().glob("*.json"), *store.images_dir().glob("*")]:
        match = store.SERVER_RE.match(file.name)
        if match and match[0] not in known:
            file.unlink(missing_ok=True)


def refresh(lock_fd=None):
    """Refresh all signed-in servers, waiting for a running refresh first."""
    if lock_fd is None:
        lock_fd = lock_file("refresh")
        fcntl.flock(lock_fd, fcntl.LOCK_EX)
    try:
        data = store.load(strict=True)
        store.prepare_cache()
        _drop_orphans({s["id"] for s in data["servers"]})
        servers = [s for s in data["servers"] if store.signed_in(s)]
        budget = cache_limit() // max(len(servers), 1)
        threads = [threading.Thread(target=refresh_server, args=(s, budget), daemon=True)
                   for s in servers]
        for thread in threads:
            thread.start()
        deadline = time.monotonic() + TOTAL_SECONDS
        for thread in threads:
            thread.join(max(0, deadline - time.monotonic()))
        store.touch_stamp()
    finally:
        os.close(lock_fd)
