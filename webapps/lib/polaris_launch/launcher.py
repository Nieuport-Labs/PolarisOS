"""Start an application or bring the running one to the front."""
import os
import shutil
import subprocess
import time

from . import browser, catalog, ipc, process
from .util import LaunchError, locked, read_json, state_dir, write_json

STARTUP_GRACE = 30.0


def recent_path():
    return state_dir() / "recent.json"


def _recent_map():
    data = read_json(recent_path()) or {}
    return {k: v for k, v in data.items() if isinstance(v, int)}


def recent():
    entries = sorted(_recent_map().items(), key=lambda kv: -kv[1])
    return [{"id": k, "lastUsed": v} for k, v in entries]


def update_recent(app_id, used):
    with locked(".recent"):
        data = _recent_map()
        if used:
            data[app_id] = int(time.time())
        elif data.pop(app_id, None) is None:
            return
        write_json(recent_path(), data)


def _app_ids(app):
    """Wayland app_id / X11 class values which identify the application."""
    if app.kind == "web":
        return set()  # web windows are recognised by their process only
    ids = [app.manifest["flatpak"]["appId"]] if app.kind == "flatpak" else []
    extra = app.manifest[app.kind].get("appIds")
    if isinstance(extra, list):
        ids += [i for i in extra if isinstance(i, str)]
    return {i.casefold() for i in ids}


def _find_window(windows, app, rec):
    candidates = [w for w in windows if not w.get("home") and isinstance(w.get("id"), int)]
    if rec:
        for w in candidates:
            if isinstance(w.get("pid"), int) and process.belongs_to(w["pid"], rec["pid"]):
                return w
    ids = _app_ids(app)
    for w in candidates:
        if str(w.get("app_id", "")).casefold() in ids:
            return w
    return None


def _command(app, running):
    if app.kind == "web":
        return browser.command(app, running)
    if app.kind == "flatpak":
        if not catalog.installed(app):
            raise LaunchError("Aplikace není nainstalovaná, spusťte nejprve "
                              f"polaris-launch install {app.id}.")
        flatpak = shutil.which("flatpak")
        if not flatpak:
            raise LaunchError("Flatpak není v systému nainstalovaný.")
        return [flatpak, "run", app.manifest["flatpak"]["appId"]], {}
    native = app.manifest["native"]
    binary = shutil.which(native["command"][0])
    if not binary:
        package = native.get("package") or native["command"][0]
        raise LaunchError(f"Aplikace není nainstalovaná (chybí balíček {package}).")
    return [binary, *native["command"][1:]], {}


def _spawn(app_id, argv, environment):
    logs = state_dir() / "logs"
    logs.mkdir(parents=True, exist_ok=True)
    try:
        with open(logs / f"{app_id}.log", "wb") as log:
            child = subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=log, stderr=log,
                                     env={**os.environ, **environment}, start_new_session=True)
    except OSError as e:
        raise LaunchError(f"Aplikaci se nepodařilo spustit: {e.strerror}.") from None
    return child.pid


def _grace():
    try:
        return float(os.environ["POLARIS_STARTUP_GRACE"])
    except (KeyError, ValueError):
        return STARTUP_GRACE


def launch(app):
    if app.needs_setup:
        raise LaunchError("Nejprve nastavte adresu serveru příkazem "
                          f"polaris-launch set-url {app.id} --url http://server:port.")
    with locked(app.id):
        rec = process.running(app.id)
        windows = ipc.windows()
        window = _find_window(windows or [], app, rec)
        if window:
            ipc.request("activate", id=window["id"])
        elif rec and (windows is None or time.time() - rec.get("time", 0) < _grace()):
            pass  # still starting, or we cannot tell: never start a second copy
        else:
            # A running program without a window gets the command again; browsers
            # and Steam hand it over to the existing instance.
            argv, environment = _command(app, running=rec is not None)
            pid = _spawn(app.id, argv, environment)
            if not rec:
                process.record(app.id, pid)
    update_recent(app.id, True)
