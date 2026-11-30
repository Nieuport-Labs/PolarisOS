"""Application manifests: merge, validation, user settings."""
import os
import shutil
from pathlib import Path

from .util import (FLATPAK_RE, config_dir, data_dir, data_home, read_json, share_dir, valid_id,
                   valid_url, write_json)

KINDS = ("web", "flatpak", "native")


def user_dir():
    return data_dir() / "apps"


def system_dirs():
    override = os.environ.get("POLARIS_CATALOG_DIRS")
    if override:
        return [Path(p) for p in override.split(":") if p]
    # Source tree: webapps/catalog; installed: /usr/share/polaris/catalog.
    tree = share_dir() / "catalog"
    return [tree if tree.is_dir() else share_dir().parent / "catalog"]


def _normalise(m):
    """Return the manifest with defaults filled in, or None if unusable."""
    if not valid_id(m.get("id")) or m.get("kind") not in KINDS:
        return None
    if not isinstance(m.get("name"), str) or not m["name"].strip():
        return None
    kind = m["kind"]
    section = m.get(kind)
    if not isinstance(section, dict):
        return None
    section = dict(section)
    if kind == "web":
        url = section.get("url", "")
        if url != "" or section.get("configurableUrl") is not True:
            if not valid_url(url):
                return None
        if not isinstance(section.get("userAgent", ""), str):
            return None
        section.setdefault("userAgent", "")
        if section.get("inputMode") not in ("dpad", "pointer", "native"):
            section["inputMode"] = "pointer"
    elif kind == "flatpak":
        app_id = section.get("appId")
        if not isinstance(app_id, str) or not FLATPAK_RE.fullmatch(app_id):
            return None
    else:
        command = section.get("command")
        if not (isinstance(command, list) and command
                and all(isinstance(c, str) and c and "\0" not in c for c in command)):
            return None
    out = {"category": "custom", "color": "#2a2f3b", "textColor": "#ffffff", "icon": "",
           "default": False}
    out.update(m)
    out[kind] = section
    return out


def _read_dir(directory):
    try:
        files = sorted(directory.glob("*.json"))
    except OSError:
        return
    for path in files:
        raw = read_json(path)
        manifest = _normalise(raw) if raw is not None else None
        if manifest:
            yield path, manifest


class App:
    def __init__(self, manifest, system, user_file):
        self.manifest = manifest
        self.system = system  # a manifest with this id ships with the system
        self.user_file = user_file  # path of the user's manifest, if any

    @property
    def id(self):
        return self.manifest["id"]

    @property
    def kind(self):
        return self.manifest["kind"]

    @property
    def custom(self):
        return not self.system

    @property
    def needs_setup(self):
        return self.kind == "web" and not self.manifest["web"]["url"]


def settings_path():
    """Per-user settings owned by webapps (server addresses of self-hosted apps)."""
    return config_dir() / "webapps.json"


def server_urls():
    urls = (read_json(settings_path()) or {}).get("serverUrls")
    return urls if isinstance(urls, dict) else {}


def set_server_url(app_id, url):
    settings = read_json(settings_path()) or {}
    urls = dict(server_urls())
    if url:
        urls[app_id] = url
    elif app_id not in urls:
        return
    else:
        del urls[app_id]
    settings["serverUrls"] = urls
    write_json(settings_path(), settings)


def load():
    """All applications by id; the user's manifest replaces the system one."""
    apps = {}
    user = user_dir()
    for directory in system_dirs():
        if directory != user:
            for _, m in _read_dir(directory):
                apps[m["id"]] = App(m, True, None)
    for path, m in _read_dir(user):
        previous = apps.get(m["id"])
        apps[m["id"]] = App(m, bool(previous and previous.system), path)
    urls = server_urls()
    for app in apps.values():
        if app.kind == "web" and app.manifest["web"].get("configurableUrl") is True:
            url = urls.get(app.id)
            if valid_url(url):
                app.manifest["web"]["url"] = url
    return apps


def flatpak_user_dir():
    return data_home() / "flatpak"


def flatpak_system_dir():
    return Path(os.environ.get("POLARIS_FLATPAK_SYSTEM_DIR") or "/var/lib/flatpak")


def flatpak_scope(app_id):
    """"user", "system" or None, judged from the installation directories."""
    for scope, base in (("user", flatpak_user_dir()), ("system", flatpak_system_dir())):
        if (base / "app" / app_id / "current").exists():
            return scope
    return None


def installed(app):
    if app.kind == "flatpak":
        return flatpak_scope(app.manifest["flatpak"]["appId"]) is not None
    if app.kind == "native":
        return shutil.which(app.manifest["native"]["command"][0]) is not None
    return True


def listing():
    def order(app):
        o = app.manifest.get("order")
        return (o if isinstance(o, (int, float)) else 1000, app.manifest["name"].casefold())

    return [{**a.manifest, "installed": installed(a), "custom": a.custom, "needsSetup": a.needs_setup}
            for a in sorted(load().values(), key=order)]
