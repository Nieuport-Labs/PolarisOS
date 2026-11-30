"""add, remove, set-url, install and uninstall."""
import re
import shutil
import subprocess
import unicodedata

from . import browser, catalog, icons, launcher, process
from .util import LaunchError, data_dir, locked, valid_url, write_atomic, write_json

FLATHUB = "https://dl.flathub.org/repo/flathub.flatpakrepo"
RESERVED = {"list", "recent", "add", "remove", "install", "uninstall", "set-url", "help"}


def slug(name):
    text = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "-", text).strip("-")[:48] or "app"


def add(name, url, color):
    name = name.strip()
    if not name or len(name) > 64 or any(unicodedata.category(c).startswith("C") for c in name):
        raise LaunchError("Název aplikace musí mít 1 až 64 viditelných znaků.")
    if not valid_url(url):
        raise LaunchError("Adresa musí být platná a začínat http:// nebo https://.")
    if color is not None and not re.fullmatch(r"#[0-9a-fA-F]{6}", color):
        raise LaunchError("Barva musí být ve tvaru #rrggbb.")
    with locked(".catalog"):
        taken = set(catalog.load()) | RESERVED
        base = slug(name)
        app_id, n = base, 1
        while app_id in taken or (catalog.user_dir() / f"{app_id}.json").exists():
            n += 1
            app_id = f"{base}-{n}"
        manifest = {"id": app_id, "name": name, "kind": "web", "category": "custom",
                    "color": color or "#2a2f3b", "textColor": "#ffffff", "icon": "", "default": True,
                    "web": {"url": url, "userAgent": "", "inputMode": "pointer"}}
        path = catalog.user_dir() / f"{app_id}.json"
        write_json(path, manifest)
    icon = icons.fetch(url)
    if icon:
        target = data_dir() / "icons" / f"{app_id}.{icon[0]}"
        write_atomic(target, icon[1])
        manifest["icon"] = str(target)
        write_json(path, manifest)
    return app_id


def remove(app):
    if app.user_file is None:
        raise LaunchError("Systémovou aplikaci nelze odebrat.")
    with locked(app.id):
        if process.running(app.id):
            raise LaunchError("Aplikace běží, nejprve ji zavřete.")
        app.user_file.unlink(missing_ok=True)
        if app.system:
            return  # only the user's override is gone; keep the logins
        for engine in browser.BINARIES:
            shutil.rmtree(browser.profile_dir(engine, app.id), ignore_errors=True)
        for name in (app.id, f"{app.id}.ubol"):
            shutil.rmtree(browser.extension_dir(name), ignore_errors=True)
        browser.extension_dir(f"{app.id}.ubol.source").unlink(missing_ok=True)
        for icon in (data_dir() / "icons").glob(f"{app.id}.*"):
            icon.unlink(missing_ok=True)
        process.forget(app.id)
        catalog.set_server_url(app.id, "")
    launcher.update_recent(app.id, False)


def set_url(app, url):
    if app.kind != "web" or app.manifest["web"].get("configurableUrl") is not True:
        raise LaunchError("U této aplikace adresu serveru nastavit nelze.")
    if url and not valid_url(url):
        raise LaunchError("Adresa musí být platná a začínat http:// nebo https://.")
    with locked(".catalog"):
        catalog.set_server_url(app.id, url)


def _flatpak(*args):
    binary = shutil.which("flatpak")
    if not binary:
        raise LaunchError("Flatpak není v systému nainstalovaný.")
    result = subprocess.run([binary, *args], stdin=subprocess.DEVNULL, capture_output=True,
                            text=True, errors="replace")
    if result.returncode != 0:
        lines = [line.strip() for line in result.stderr.splitlines() if line.strip()]
        reason = lines[-1] if lines else f"kód {result.returncode}"
        raise LaunchError(f"Flatpak selhal: {reason.rstrip('.')}.")


def _flatpak_app(app):
    if app.kind == "flatpak":
        return app.manifest["flatpak"]["appId"]
    if app.kind == "native":
        package = app.manifest["native"].get("package") or app.id
        raise LaunchError(f"Tato aplikace se instaluje jako systémový balíček {package}.")
    raise LaunchError("Webová aplikace se neinstaluje, stačí ji spustit.")


def install(app):
    app_id = _flatpak_app(app)
    _flatpak("remote-add", "--user", "--if-not-exists", "flathub", FLATHUB)
    _flatpak("install", "--user", "--noninteractive", "-y", "flathub", app_id)


def uninstall(app):
    app_id = _flatpak_app(app)
    scope = catalog.flatpak_scope(app_id)
    if not scope:
        raise LaunchError("Aplikace není nainstalovaná.")
    _flatpak("uninstall", f"--{scope}", "--noninteractive", "-y", app_id)
