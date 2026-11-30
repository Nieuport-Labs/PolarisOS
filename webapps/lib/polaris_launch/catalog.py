"""Installed application packages: merge, user settings, install state."""
import os
import shutil
from pathlib import Path

from . import package
from .util import config_dir, data_dir, data_home, read_json, share_dir, valid_url, write_json

def user_dir():
    return data_dir() / "apps"


def system_dirs():
    override = os.environ.get("POLARIS_CATALOG_DIRS")
    if override:
        return [Path(p) for p in override.split(":") if p]
    # Source tree: webapps/apps; installed: /usr/share/polaris/apps.
    tree = share_dir() / "apps"
    return [tree if tree.is_dir() else share_dir().parent / "apps"]


def _read_dir(directory):
    """(folder, manifest) of every usable package in `directory`."""
    try:
        folders = sorted(p for p in directory.iterdir()
                         if p.is_dir() and not p.name.startswith("."))
    except OSError:
        return
    for folder in folders:
        manifest, _ = package.check(folder)
        if manifest and manifest["id"] == folder.name:
            if manifest["icon"]:
                manifest["icon"] = str(folder / manifest["icon"])
            yield folder, manifest


def delete_user_package(folder):
    """Remove a package from the user's folder; a linked folder is only unlinked."""
    if folder.is_symlink() or folder.is_file():
        folder.unlink(missing_ok=True)
    else:
        shutil.rmtree(folder, ignore_errors=True)


class App:
    def __init__(self, manifest, system, folder, user):
        self.manifest = manifest
        self.system = system  # a package with this id ships with the system
        self.folder = folder  # where the effective package lives
        self.user = user  # the effective package is the user's own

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
            for folder, m in _read_dir(directory):
                apps[m["id"]] = App(m, True, folder, False)
    for folder, m in _read_dir(user):
        previous = apps.get(m["id"])
        apps[m["id"]] = App(m, bool(previous and previous.system), folder, True)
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
