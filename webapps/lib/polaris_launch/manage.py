"""add, remove, set-url, install and uninstall."""
import re
import shutil
import subprocess
import unicodedata

from . import browser, catalog, icons, launcher, package, process
from .util import LaunchError, locked, tr, valid_url, write_atomic, write_json


def slug(name):
    text = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "-", text).strip("-")[:48] or "app"


def add(name, url, color):
    name = name.strip()
    if not name or len(name) > 64 or any(unicodedata.category(c).startswith("C") for c in name):
        raise LaunchError(tr("Název aplikace musí mít 1 až 64 viditelných znaků.", "The app name needs 1 to 64 visible characters."))
    if not valid_url(url):
        raise LaunchError(tr("Adresa musí být platná a začínat http:// nebo https://.", "The address must be valid and start with http:// or https://."))
    if color is not None and not re.fullmatch(r"#[0-9a-fA-F]{6}", color):
        raise LaunchError(tr("Barva musí být ve tvaru #rrggbb.", "The colour must look like #rrggbb."))
    with locked(".catalog"):
        taken = set(catalog.load()) | package.RESERVED
        base = slug(name)
        app_id, n = base, 1
        while app_id in taken or (catalog.user_dir() / app_id).exists():
            n += 1
            app_id = f"{base}-{n}"
        manifest = {"schema": package.SCHEMA, "id": app_id, "version": "1.0.0", "name": name,
                    "kind": "web", "category": "custom",
                    "color": color or "#2a2f3b", "textColor": "#ffffff", "icon": "", "default": True,
                    "web": {"url": url, "userAgent": "", "inputMode": "pointer"}}
        path = catalog.user_dir() / app_id / package.MANIFEST
        write_json(path, manifest)
    icon = icons.fetch(url)
    if icon:
        manifest["icon"] = f"icon.{icon[0]}"
        write_atomic(path.parent / manifest["icon"], icon[1])
        write_json(path, manifest)
    return app_id


def remove(app):
    if not app.user:
        raise LaunchError(tr("Systémovou aplikaci nelze odebrat.", "A built-in app cannot be removed."))
    with locked(app.id):
        if process.running(app.id):
            raise LaunchError(tr("Aplikace běží, nejprve ji zavřete.", "The app is running, close it first."))
        catalog.delete_user_package(app.folder)
        if app.system:
            return  # only the user's override is gone; keep the logins
        for engine in browser.BINARIES:
            shutil.rmtree(browser.profile_dir(engine, app.id), ignore_errors=True)
        for name in (app.id, f"{app.id}.ubol"):
            shutil.rmtree(browser.extension_dir(name), ignore_errors=True)
        browser.extension_dir(f"{app.id}.ubol.source").unlink(missing_ok=True)
        process.forget(app.id)
        catalog.set_server_url(app.id, "")
    launcher.update_recent(app.id, False)


def set_url(app, url):
    if app.kind != "web" or app.manifest["web"].get("configurableUrl") is not True:
        raise LaunchError(tr("U této aplikace adresu serveru nastavit nelze.", "This app has no server address to set."))
    if url and not valid_url(url):
        raise LaunchError(tr("Adresa musí být platná a začínat http:// nebo https://.", "The address must be valid and start with http:// or https://."))
    with locked(".catalog"):
        catalog.set_server_url(app.id, url)


def _flatpak(*args):
    binary = shutil.which("flatpak")
    if not binary:
        raise LaunchError(tr("Flatpak není v systému nainstalovaný.", "Flatpak is not installed."))
    result = subprocess.run([binary, *args], stdin=subprocess.DEVNULL, capture_output=True,
                            text=True, errors="replace")
    if result.returncode != 0:
        lines = [line.strip() for line in result.stderr.splitlines() if line.strip()]
        reason = lines[-1] if lines else f"kód {result.returncode}"
        raise LaunchError(tr(f"Flatpak selhal: {reason.rstrip('.')}.", f"Flatpak failed: {reason.rstrip('.')}."))


def _flatpak_app(app):
    if app.kind == "flatpak":
        return app.manifest["flatpak"]["appId"]
    if app.kind == "native":
        name = app.manifest["native"].get("package") or app.id
        raise LaunchError(tr(f"Tato aplikace se instaluje jako systémový balíček {name}.",
                             f"This app is installed as the system package {name}."))
    raise LaunchError(tr("Webová aplikace se neinstaluje, stačí ji spustit.", "A web app needs no installation, just open it."))


def install(app):
    app_id = _flatpak_app(app)
    remote = app.manifest["flatpak"].get("remote", "flathub")
    # Flathub always: it also holds the runtimes of applications from elsewhere.
    for name in dict.fromkeys(("flathub", remote)):
        _flatpak("remote-add", "--user", "--if-not-exists", name, package.FLATPAK_REMOTES[name])
    _flatpak("install", "--user", "--noninteractive", "-y", remote, app_id)


def uninstall(app):
    app_id = _flatpak_app(app)
    scope = catalog.flatpak_scope(app_id)
    if not scope:
        raise LaunchError(tr("Aplikace není nainstalovaná.", "The app is not installed."))
    _flatpak("uninstall", f"--{scope}", "--noninteractive", "-y", app_id)
