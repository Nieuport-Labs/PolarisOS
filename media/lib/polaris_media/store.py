"""Configured servers with their tokens, and the cache which belongs to them.

$XDG_CONFIG_HOME/polaris/media.json (0600):
    {"version": 1, "clientId": "...", "plexAccount": {"token": "..."},
     "servers": [{"id", "type", "name", "url", "serverId", "version", "generation",
                  "token", "tokenSource", "userId", "user", "ca", "plexLinked"}]}
$XDG_CACHE_HOME/polaris/media/<server id>.json and images/<server id>-<hash>.<ext>

`generation` changes with every sign-in: a refresh which started with an older
one may not write its result any more.
"""
import os
import re
import secrets
import stat
from contextlib import contextmanager

from .util import (MediaError, cache_dir, config_dir, locked, read_json, write_atomic,
                   write_json)

TYPES = ("jellyfin", "emby", "plex")
SERVER_RE = re.compile(r"(jellyfin|emby|plex)-[0-9]{1,4}")


def path():
    return config_dir() / "media.json"


def ca_path(server_id):
    return config_dir() / "media-ca" / f"{server_id}.pem"


def load(strict=False):
    """The configuration; with `strict` a damaged file is an error, not "empty"."""
    file = path()
    try:
        if stat.S_IMODE(file.stat().st_mode) & 0o077:
            file.chmod(0o600)
    except OSError:
        pass
    data = read_json(file)
    if data is None:
        if strict and os.path.lexists(file):
            raise MediaError(f"Soubor {file} je poškozený, opravte ho nebo smažte.",
                             f"The file {file} is damaged, repair or delete it.")
        data = {}
    servers = data.get("servers")
    data["servers"] = [
        s for s in servers if isinstance(s, dict) and s.get("type") in TYPES
        and isinstance(s.get("id"), str) and SERVER_RE.fullmatch(s["id"])
        and isinstance(s.get("url"), str)] if isinstance(servers, list) else []
    return data


@contextmanager
def editing():
    """Read-modify-write of the configuration under a lock."""
    with locked("config"):
        data = load(strict=True)
        yield data
        data["version"] = 1
        write_json(path(), data)


def client_id():
    """The identifier of this installation which the servers ask for."""
    value = load().get("clientId")
    if isinstance(value, str) and re.fullmatch(r"[0-9a-f]{32}", value):
        return value
    with editing() as data:
        value = data.get("clientId")
        if not (isinstance(value, str) and re.fullmatch(r"[0-9a-f]{32}", value)):
            value = data["clientId"] = secrets.token_hex(16)
    return value


def find(data, server_id):
    return next((s for s in data["servers"] if s["id"] == server_id), None)


def get(server_id):
    server = find(load(strict=True), server_id)
    if server is None:
        raise MediaError("Takový server není nastavený.", "No such server is configured.")
    return server


def new_id(data, kind):
    used = {s["id"] for s in data["servers"]}
    number = 1
    while f"{kind}-{number}" in used:
        number += 1
    return f"{kind}-{number}"


def new_generation():
    return secrets.token_hex(8)


def ca_file(server):
    """The extra certificate of this server, or None."""
    return str(ca_path(server["id"])) if server.get("ca") else None


def signed_in(server):
    return bool(server.get("token"))


# -------------------------------------------------------------------- cache

def images_dir():
    return cache_dir() / "images"


def prepare_cache():
    images_dir().mkdir(parents=True, exist_ok=True, mode=0o700)
    cache_dir().chmod(0o700)


def cache_file(server_id):
    return cache_dir() / f"{server_id}.json"


def read_cache(server):
    """The cache of this server and this sign-in, or an empty one."""
    data = read_json(cache_file(server["id"]))
    if not data or data.get("generation") != server.get("generation"):
        return {}
    return data


def write_cache(server, value):
    """False when the server was removed or signed in again in the meantime."""
    with locked("config"):
        current = find(load(), server["id"])
        if not current or current.get("generation") != server.get("generation"):
            return False
        write_json(cache_file(server["id"]), {**value, "generation": server.get("generation")})
        return True


def drop_images(server_id, keep=()):
    for file in images_dir().glob(f"{server_id}-*"):
        if file.name not in keep:
            file.unlink(missing_ok=True)


def drop_cache(server_id):
    cache_file(server_id).unlink(missing_ok=True)
    drop_images(server_id)


def touch_stamp():
    """The shell watches this file to learn that `continue` has news."""
    write_atomic(cache_dir() / "updated", f"{secrets.token_hex(8)}\n".encode())


def forget_unused_account(data):
    """The plex.tv token is kept only while a server found through it exists."""
    if not any(s.get("plexLinked") for s in data["servers"]):
        data.pop("plexAccount", None)


def remove(server_id):
    """Forget a server, its token, certificate and cache. Returns the old record."""
    with editing() as data:
        server = find(data, server_id)
        if server is None:
            raise MediaError("Takový server není nastavený.", "No such server is configured.")
        data["servers"].remove(server)
        forget_unused_account(data)
        ca_path(server_id).unlink(missing_ok=True)
        drop_cache(server_id)
    if cache_dir().is_dir():
        touch_stamp()
    return server
