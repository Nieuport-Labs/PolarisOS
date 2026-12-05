"""Brave/Chromium command lines, profiles and the per-launch extension."""
import ipaddress
import json
import os
import re
import secrets
import shutil
import subprocess
import sys
from pathlib import Path
from urllib.parse import urlsplit

from . import settings
from .util import (LaunchError, config_dir, data_dir, read_json, share_dir, tr, valid_url,
                   write_atomic, write_json)

BINARIES = {"brave": ("brave", "brave-browser"), "chromium": ("chromium", "chromium-browser")}

FLAGS = (
    "--no-first-run",
    "--no-default-browser-check",
    "--disable-default-apps",
    "--disable-sync",
    "--disable-breakpad",
    "--disable-domain-reliability",
    "--noerrdialogs",
    "--hide-crash-restore-bubble",
    "--disable-search-engine-choice-screen",
    "--check-for-update-interval=31536000",
    "--autoplay-policy=no-user-gesture-required",
    "--disable-pinch",
    # the television is dark: pages are told to prefer their dark theme
    "--force-dark-mode",
    "--overscroll-history-navigation=0",
    # A TV has no keyring dialog to answer.
    "--password-store=basic",
    # Never add --disable-component-update: Widevine arrives that way.
)
# Chromium keeps only the last of repeated --enable-features, so join everything.
ENABLE_FEATURES = ("AcceleratedVideoDecodeLinuxGL", "AcceleratedVideoDecodeLinuxZeroCopyGL")
DISABLE_FEATURES = ("MediaRouter", "OptimizationHints", "Translate")

CONTENT_SETTING_BLOCK = 2


def warn(message):
    print(f"polaris-launch: {message}", file=sys.stderr)


def downloaded(engine):
    """The copy "polaris-launch engine install" put into the home directory, or None."""
    path = data_dir() / "browsers" / engine / engine
    return path if path.is_file() and os.access(path, os.X_OK) else None


def find_engine(preference):
    """(engine name, executable path)."""
    order = ["brave", "chromium"]
    if preference == "chromium":
        order.reverse()
    for engine in order:
        own = downloaded(engine)
        for path in [str(own) if own else None, *map(shutil.which, BINARIES[engine])]:
            if path:
                if preference not in ("auto", engine):
                    warn(tr(f"prohlížeč {preference} není nainstalovaný, používám {engine}.", f"the browser {preference} is not installed, using {engine}."))
                return engine, path
    raise LaunchError(tr("Není nainstalovaný žádný podporovaný prohlížeč (Brave ani Chromium).", "No supported browser is installed (Brave or Chromium)."))


def gpu_vendors():
    base = Path(os.environ.get("POLARIS_DRM_DIR") or "/sys/class/drm")
    vendors = set()
    for path in base.glob("card*/device/vendor"):
        try:
            vendors.add(path.read_text().strip().lower())
        except OSError:
            pass
    return vendors


def hardware_codecs(environment):
    """Which of av1/vp9 the GPU decodes according to vainfo (none if unknown)."""
    vainfo = shutil.which("vainfo")
    if not vainfo:
        return set()
    # vainfo takes up to seconds, and the answer only changes with the GPU or the driver:
    # remember it between starts.
    try:
        stamp = int(Path(vainfo).stat().st_mtime)
    except OSError:
        stamp = 0
    key = json.dumps([stamp, sorted(gpu_vendors()),
                      sorted((k, v) for k, v in environment.items() if k.startswith("LIBVA"))])
    cache = data_dir() / "vainfo-cache.json"
    cached = read_json(cache, None)
    if isinstance(cached, dict) and cached.get("key") == key and isinstance(cached.get("codecs"), list):
        return {c for c in cached["codecs"] if c in ("av1", "vp9")}
    try:
        # vainfo must load the same VA driver as the browser will.
        out = subprocess.run([vainfo], capture_output=True, text=True, errors="replace",
                             timeout=3, env={**os.environ, **environment}).stdout
    except (OSError, subprocess.SubprocessError):
        return set()
    found = {codec for codec, profile in (("av1", "VAProfileAV1"), ("vp9", "VAProfileVP9"))
             if re.search(profile + r"\S*\s*:\s*VAEntrypointVLD", out)}
    try:
        cache.parent.mkdir(parents=True, exist_ok=True)
        cache.write_text(json.dumps({"key": key, "codecs": sorted(found)}))
    except OSError:
        pass
    return found


def blocked_codecs(mode, environment):
    if mode == "all":
        return []
    supported = set() if mode == "h264" else hardware_codecs(environment)
    return [c for c in ("av1", "vp9") if c not in supported]


def ubol_dir():
    path = Path(os.environ.get("POLARIS_UBOL_DIR") or share_dir() / "ubol")
    return path if (path / "manifest.json").is_file() else None


def profile_dir(engine, app_id):
    return data_dir() / "profiles" / engine / app_id


def extension_dir(app_id):
    return data_dir() / "extensions" / app_id


def _update_json(path, change):
    """Edit a browser preference file; leave a file we cannot parse untouched."""
    if path.exists():
        value = read_json(path)
        if value is None:
            return
    else:
        value = {}
    change(value)
    write_json(path, value)


def _child(mapping, *keys):
    for key in keys:
        if not isinstance(mapping.get(key), dict):
            mapping[key] = {}
        mapping = mapping[key]
    return mapping


def prepare_profile(engine, app_id, shields):
    """Per-launch settings without root. Call only while the browser is stopped."""
    profile = profile_dir(engine, app_id)
    profile.mkdir(parents=True, exist_ok=True, mode=0o700)

    def preferences(p):
        _child(p, "profile").update(exit_type="Normal", exited_cleanly=True)
        if engine == "brave":
            # Brave Shields: a "*,*" block entry switches them off for all sites.
            exceptions = _child(p, "profile", "content_settings", "exceptions", "braveShields")
            if shields:
                exceptions.pop("*,*", None)
            else:
                exceptions["*,*"] = {"setting": CONTENT_SETTING_BLOCK}

    _update_json(profile / "Default" / "Preferences", preferences)
    if engine == "brave":
        # Allow the Widevine component; an existing choice of the user wins.
        _update_json(profile / "Local State",
                     lambda s: _child(s, "brave").setdefault("widevine_opted_in", True))
    return profile


def prepare_extension(app, blocked):
    """Copy the Polaris extension and write this launch's configuration next to it."""
    web = app.manifest["web"]
    mode = web["inputMode"]
    config = {
        "app": app.id,
        "inputMode": mode,
        "spatialNav": mode != "native" and web.get("spatialNav", True) is not False,
        "backKey": web.get("backKey", True) is not False,
        "blockCodecs": blocked,
        "startUrl": web["url"],
    }
    source = share_dir() / "extension"
    if not (source / "manifest.json").is_file():
        raise LaunchError(tr(f"Chybí rozšíření PolarisOS v adresáři {source}.", f"The PolarisOS extension is missing in {source}."))
    target = extension_dir(app.id)
    target.mkdir(parents=True, exist_ok=True)
    for item in source.iterdir():
        if item.is_file():
            write_atomic(target / item.name, item.read_bytes())
    _add_package_code(app, target)
    _add_media_signin(app, target)
    # One file per JavaScript world: Chromium injects a file which two content
    # script entries list only once.
    # The page's own world learns nothing but the codec list.
    for name, content in (("config.js", config), ("page-config.js", {"blockCodecs": blocked})):
        write_atomic(target / name,
                     f"globalThis.__polarisConfig = {json.dumps(content)};\n".encode())
    return target


def _match_patterns(url):
    """The pages a package's own scripts may touch: its site and subdomains."""
    parts = urlsplit(url)
    host = parts.hostname or ""
    try:
        address = ipaddress.ip_address(host)
    except ValueError:
        return [f"{parts.scheme}://{host}/*", f"{parts.scheme}://*.{host}/*"]
    return [f"{parts.scheme}://{f'[{host}]' if address.version == 6 else host}/*"]


def _add_package_code(app, target):
    """Inject the package's scripts and styles into its own site, nowhere else."""
    for old in target.glob("plugin-*"):
        old.unlink(missing_ok=True)
    web = app.manifest["web"]
    entry = {}
    for key, field in (("scripts", "js"), ("styles", "css")):
        for number, name in enumerate(web.get(key, [])):
            copy = f"plugin-{number}.{field}"
            write_atomic(target / copy, (app.folder / name).read_bytes())
            entry.setdefault(field, []).append(copy)
    if not entry:
        return
    manifest = read_json(target / "manifest.json")
    manifest["content_scripts"].append(
        {"matches": _match_patterns(web["url"]), "run_at": "document_idle", **entry})
    write_json(target / "manifest.json", manifest)


def media_servers(app_id):
    """The servers of this kind which polaris-media signed in to with a password.

    Read from its configuration (media/lib/polaris_media/store.py). A token the user
    typed in may be an API key of the whole server: that one never reaches a browser.
    """
    if app_id not in ("emby", "jellyfin"):
        return []
    stored = (read_json(config_dir() / "media.json") or {}).get("servers")
    found = []
    for s in stored if isinstance(stored, list) else []:
        if not isinstance(s, dict) or s.get("type") != app_id \
                or s.get("tokenSource") != "password" or not valid_url(s.get("url")):
            continue
        fields = {k: s.get(k) for k in ("token", "userId", "serverId", "generation")}
        if not all(isinstance(v, str) and v for v in fields.values()):
            continue
        url = s["url"].rstrip("/")
        if app_id == "emby" and url.lower().endswith("/emby"):
            url = url[:-len("/emby")]
        found.append({"type": app_id, "url": url, "name": str(s.get("name") or ""), **fields})
    return found


def _add_media_signin(app, target):
    """Let media.js sign in the web client of the user's own server, on its host only."""
    config_file = target / "media-config.js"
    servers = media_servers(app.id)
    if not servers:
        config_file.unlink(missing_ok=True)
        return
    config = {"servers": servers}
    item = app.manifest["web"].get("autoplay")  # set by "polaris-media play"
    if item:
        config["play"] = {"item": item, "nonce": secrets.token_hex(8)}
    # write_atomic creates the file readable by its owner only: it holds the token
    write_atomic(config_file, f"globalThis.__polarisMedia = {json.dumps(config)};\n".encode())
    manifest = read_json(target / "manifest.json")
    matches = []
    for server in servers:
        parts = urlsplit(server["url"])
        host = parts.hostname or ""
        pattern = f"{parts.scheme}://{f'[{host}]' if ':' in host else host}/*"
        if pattern not in matches:
            matches.append(pattern)
    manifest["content_scripts"].append(
        {"matches": matches, "run_at": "document_start",
         "js": ["media-config.js", "media.js"]})
    write_json(target / "manifest.json", manifest)


def prepare_ubol(source, app_id):
    """A writable copy of the blocker: Chromium stores its indexed rules inside
    the directory of an unpacked extension, which /usr/share does not allow."""
    target = data_dir() / "extensions" / f"{app_id}.ubol"
    marker = target.with_name(f"{app_id}.ubol.source")
    stat = (source / "manifest.json").stat()
    stamp = f"{source}\n{stat.st_mtime_ns}\n{stat.st_size}\n".encode()
    try:
        current = marker.read_bytes() == stamp and (target / "manifest.json").is_file()
    except OSError:
        current = False
    if not current:
        shutil.rmtree(target, ignore_errors=True)
        # copyfile: do not inherit read-only permission bits of the files
        shutil.copytree(source, target, copy_function=shutil.copyfile,
                        ignore=shutil.ignore_patterns("_metadata"))
        for path in [target, *target.rglob("*")]:
            if path.is_dir():
                path.chmod(0o755)
        write_atomic(marker, stamp)
    return target


def command(app, running):
    """(argv, extra environment) for a web application."""
    web = app.manifest["web"]
    conf = settings.browser()
    engine, binary = find_engine(conf["engine"])

    builtin = engine == "brave" and conf["adblockProvider"] == "builtin"
    environment = {}
    enable = list(ENABLE_FEATURES)
    if gpu_vendors() == {"0x10de"}:
        enable.append("VaapiOnNvidiaGPUs")
        for key, value in (("LIBVA_DRIVER_NAME", "nvidia"), ("NVD_BACKEND", "direct")):
            environment[key] = os.environ.get(key, value)

    if not running:
        prepare_profile(engine, app.id, shields=conf["adblock"] and builtin)
    blocked = blocked_codecs(web.get("codecs", "auto"), environment)
    extensions = [prepare_extension(app, blocked)]

    if conf["adblock"] and not builtin:
        # Chromium has no blocker of its own, so "builtin" means uBO Lite there.
        ubol = ubol_dir()
        if ubol:
            extensions.append(prepare_ubol(ubol, app.id))
        else:
            warn(tr("blokování reklam není dostupné, protože chybí rozšíření uBlock Origin Lite.", "ad blocking is unavailable because uBlock Origin Lite is missing."))

    # --class becomes the window's app_id: the shell and the input daemon rely on it.
    argv = [binary, *FLAGS, f"--user-data-dir={profile_dir(engine, app.id)}",
            f"--class=polaris-{app.id}"]
    if os.environ.get("WAYLAND_DISPLAY"):
        argv.append("--ozone-platform=wayland")
    argv.append("--enable-features=" + ",".join(enable))
    argv.append("--disable-features=" + ",".join(DISABLE_FEATURES))
    argv.append("--load-extension=" + ",".join(str(e) for e in extensions))
    if web["userAgent"]:
        argv.append(f"--user-agent={web['userAgent']}")
    argv += os.environ.get("POLARIS_BROWSER_EXTRA_FLAGS", "").split()
    if web.get("mode") == "browser":
        argv += ["--start-maximized", web["url"]]
    else:
        # Plain URL, not --app=: with --app the first start of a freshly copied blocker
        # often left the window on about:blank (seen in headless Chromium 158).
        argv += ["--kiosk", web["url"]]
    return argv, environment
