"""The application package format (docs/PLUGINS.md): reading and validation.

A package is a folder with `polaris-app.json` and, optionally, a few flat files
next to it (icon, style sheets, scripts). Built-in and user apps are the same.
"""
import re
import stat

from .util import FLATPAK_RE, read_json, tr, valid_id, valid_url

MANIFEST = "polaris-app.json"
SCHEMA = 1
KINDS = ("web", "flatpak", "native")
CATEGORIES = ("video", "music", "games", "tools", "custom")
INPUT_MODES = ("dpad", "pointer", "native")
# Names which would collide with commands or with the shell's own window.
RESERVED = {"list", "recent", "add", "remove", "install", "uninstall", "set-url", "help",
            "plugin", "engine", "shell"}
FILE_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}")
# "light": the icon is a wide logo shown on a white tile
TILES = ("light", "color")
ICON_TYPES = (".svg", ".png", ".jpg", ".jpeg", ".webp", ".ico")
ICON_LIMIT = 1024 * 1024
CODE_LIMIT = 256 * 1024
COLOR_RE = re.compile(r"#[0-9a-fA-F]{6}")
# Flatpak repositories a package may name; no package can bring one of its own.
FLATPAK_REMOTES = {
    "flathub": "https://dl.flathub.org/repo/flathub.flatpakrepo",
    "GeForceNOW": "https://international.download.nvidia.com/GFNLinux/flatpak/geforcenow.flatpakrepo",
}


def _file(directory, name, suffixes, limit, field, errors):
    """Check one referenced file; it must be a plain file inside the package."""
    if not (isinstance(name, str) and FILE_RE.fullmatch(name) and name != MANIFEST
            and name.lower().endswith(suffixes)):
        errors.append(f"{field}: " + tr(
            f"musí být název souboru ve složce balíčku s příponou {', '.join(suffixes)}",
            f"must name a file in the package folder ending in {', '.join(suffixes)}"))
        return
    try:
        info = (directory / name).lstat()
    except OSError:
        errors.append(f"{field}: " + tr(f"soubor {name} chybí", f"file {name} is missing"))
        return
    if not stat.S_ISREG(info.st_mode):
        errors.append(f"{field}: " + tr(f"{name} musí být obyčejný soubor",
                                        f"{name} must be a regular file"))
    elif info.st_size > limit:
        errors.append(f"{field}: " + tr(f"{name} je příliš velký", f"{name} is too large"))


def _command(value):
    return (isinstance(value, list) and bool(value)
            and all(isinstance(c, str) and c and "\0" not in c for c in value))


def check(directory):
    """(manifest with defaults filled in, []) or (None, [problems])."""
    raw = read_json(directory / MANIFEST)
    if raw is None:
        return None, [tr(f"chybí nebo nejde přečíst {MANIFEST} (musí to být JSON objekt)",
                         f"{MANIFEST} is missing or unreadable (it must be a JSON object)")]
    errors = []

    def need(condition, field, czech, english):
        if not condition:
            errors.append(f"{field}: " + tr(czech, english))

    need(raw.get("schema") == SCHEMA, "schema", f"musí být {SCHEMA}", f"must be {SCHEMA}")
    app_id = raw.get("id")
    need(valid_id(app_id) and app_id not in RESERVED, "id",
         "malá písmena, číslice, - a _; nesmí být vyhrazené slovo",
         "lower case letters, digits, - and _; must not be a reserved word")
    name = raw.get("name")
    need(isinstance(name, str) and 0 < len(name.strip()) <= 64, "name",
         "povinný, nejvýše 64 znaků", "required, at most 64 characters")
    version = raw.get("version")
    need(isinstance(version, str) and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._+-]{0,31}", version),
         "version", "povinná, například 1.0.0", "required, for example 1.0.0")
    need(raw.get("category", "custom") in CATEGORIES, "category",
         f"jedna z: {', '.join(CATEGORIES)}", f"one of: {', '.join(CATEGORIES)}")
    for key in ("color", "textColor"):
        if key in raw:
            need(isinstance(raw[key], str) and COLOR_RE.fullmatch(raw[key]), key,
                 "barva ve tvaru #rrggbb", "a colour like #rrggbb")
    if raw.get("icon", "") != "":
        _file(directory, raw["icon"], ICON_TYPES, ICON_LIMIT, "icon", errors)
    if "tile" in raw:
        need(raw["tile"] in TILES, "tile", f"jeden z: {', '.join(TILES)}",
             f"one of: {', '.join(TILES)}")

    if "family" in raw:  # the same service as another package, e.g. its web and native app
        need(valid_id(raw["family"]), "family", "malá písmena, číslice, - a _",
             "lower case letters, digits, - and _")

    kind = raw.get("kind")
    need(kind in KINDS, "kind", f"jeden z: {', '.join(KINDS)}", f"one of: {', '.join(KINDS)}")
    section = raw.get(kind) if kind in KINDS else None
    if kind in KINDS:
        need(isinstance(section, dict), str(kind), "chybí tato sekce", "this section is missing")
    section = dict(section) if isinstance(section, dict) else None

    if section is not None and kind == "web":
        url = section.get("url", "")
        if url != "" or section.get("configurableUrl") is not True:
            need(valid_url(url), "web.url", "platná adresa http:// nebo https://",
                 "a valid http:// or https:// address")
        section.setdefault("userAgent", "")
        need(isinstance(section["userAgent"], str), "web.userAgent", "text", "a string")
        section.setdefault("inputMode", "pointer")
        need(section["inputMode"] in INPUT_MODES, "web.inputMode",
             f"jeden z: {', '.join(INPUT_MODES)}", f"one of: {', '.join(INPUT_MODES)}")
        for key, suffix in (("scripts", ".js"), ("styles", ".css")):
            names = section.get(key, [])
            if not isinstance(names, list) or len(names) > 8:
                need(False, f"web.{key}", "seznam nejvýše 8 souborů", "a list of at most 8 files")
                continue
            for item in names:
                _file(directory, item, (suffix,), CODE_LIMIT, f"web.{key}", errors)
    elif section is not None and kind == "flatpak":
        flatpak = section.get("appId")
        need(isinstance(flatpak, str) and FLATPAK_RE.fullmatch(flatpak), "flatpak.appId",
             "ID z Flathubu, například org.videolan.VLC",
             "a Flathub id, for example org.videolan.VLC")
        need(section.get("remote", "flathub") in FLATPAK_REMOTES, "flatpak.remote",
             f"jeden z: {', '.join(FLATPAK_REMOTES)}", f"one of: {', '.join(FLATPAK_REMOTES)}")
    elif section is not None:
        need(_command(section.get("command")), "native.command",
             "seznam: program a jeho parametry", "a list: program and its arguments")

    if errors:
        return None, errors
    manifest = {"category": "custom", "color": "#2a2f3b", "textColor": "#ffffff", "icon": "",
                "default": False}
    manifest.update(raw)
    manifest[kind] = section
    return manifest, []


def files(manifest):
    """Names of all files which belong to a (valid) package."""
    names = [MANIFEST]
    if manifest["icon"]:
        names.append(manifest["icon"])
    if manifest["kind"] == "web":
        names += manifest["web"].get("scripts", []) + manifest["web"].get("styles", [])
    return list(dict.fromkeys(names))


def privileges(manifest):
    """What this package can do beyond opening a page; shown before installing."""
    found = []
    if manifest["kind"] == "native":
        found.append(tr("spouští program: ", "runs a program: ")
                     + " ".join(manifest["native"]["command"]))
    elif manifest["kind"] == "web":
        if manifest["web"].get("scripts"):
            found.append(tr("vkládá do webu skripty (uvidí i vaše přihlášení)",
                            "injects scripts into the site (they can see your login)"))
        if manifest["web"].get("styles"):
            found.append(tr("mění web vlastními styly", "restyles the site"))
    return found
