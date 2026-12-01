"""Open an item in the web client, started the way polaris-launch starts apps.

polaris-launch has no way to pass an address yet, so its library is used: the
catalog's application gets another start address for this one launch. A web
client opens the details page; for Emby and Jellyfin it then resumes by itself.
"""
import importlib
import os
import sys
import time
from pathlib import Path

from . import accounts, feed
from .util import MediaError, env_number

MODULES = ("catalog", "launcher", "ipc", "process", "util")


def _unavailable():
    return MediaError("Spouštěč aplikací polaris-launch chybí nebo je nekompatibilní.",
                      "The application launcher polaris-launch is missing or incompatible.")


def launcher_modules():
    """(catalog, launcher, ipc, process, util) of polaris_launch."""
    override = os.environ.get("POLARIS_WEBAPPS_LIB")
    # Installed: /usr/share/polaris/webapps/lib; source tree: webapps/lib.
    library = Path(override) if override else \
        Path(__file__).resolve().parents[3] / "webapps" / "lib"
    if not (library / "polaris_launch" / "launcher.py").is_file():
        raise _unavailable()
    if str(library) not in sys.path:
        sys.path.append(str(library))
    try:
        return tuple(importlib.import_module(f"polaris_launch.{m}") for m in MODULES)
    except ImportError:
        raise _unavailable() from None


def _windows_of(ipc, app_id):
    return [w for w in ipc.windows() or []
            if w.get("app_id") == f"polaris-{app_id}" and isinstance(w.get("id"), int)]


def _stop(ipc, process, app):
    """A running web app cannot be told another address: close it first."""
    windows = _windows_of(ipc, app.id)
    if not windows and not process.running(app.id):
        return
    for window in windows:
        ipc.request("close", id=window["id"])
    deadline = time.monotonic() + env_number("POLARIS_MEDIA_CLOSE_TIMEOUT", 6.0)
    while True:
        windows = _windows_of(ipc, app.id)
        if not windows and not process.running(app.id):
            return
        if time.monotonic() >= deadline:
            break
        time.sleep(0.1)
    if windows:
        ipc.request("activate", id=windows[0]["id"])
    name = app.manifest["name"]
    raise MediaError(
        f"Aplikace {name} už běží a nepodařilo se ji zavřít; zavřete ji a zkuste to znovu.",
        f"{name} is already running and could not be closed; close it and try again.")


def play(item):
    found = feed.find(item)
    if not found:
        raise MediaError("Tento titul v seznamu rozkoukaných není.",
                         "This title is not in the continue watching list.")
    server, own = found
    catalog, launcher, ipc, process, util = launcher_modules()
    try:
        app = catalog.load().get(server["type"])
        if app is None or app.kind != "web":
            raise MediaError(f"Webová aplikace {server['type']} není v katalogu.",
                             f"The web app {server['type']} is not in the catalog.")
        handler = accounts.backend(server)
        if server["type"] == "plex":
            url = handler.deep_link(server, own, app.manifest["web"]["url"])
        else:
            url = handler.deep_link(server, own)
        if not util.valid_url(url):
            raise MediaError.of("invalid")
        # The launcher's extension presses "Resume" in the web client of Emby and
        # Jellyfin, signed in with the same account. Plex only opens the details.
        resumes = server["type"] != "plex" and server.get("tokenSource") == "password"
        web = {**app.manifest["web"], "url": url}
        if resumes:
            web["autoplay"] = own
        app.manifest = {**app.manifest, "web": web}
        _stop(ipc, process, app)
        launcher.launch(app)
    except util.LaunchError as e:
        raise MediaError(str(e), str(e)) from None
    return {"app": app.id, "opened": "details", "resumes": resumes}
