"""Installed desktop sessions (wayland-sessions; xsessions are listed as unsupported)."""
import os
import re
import shutil

ID_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._+-]{0,63}")
DESKTOP_NAME_RE = re.compile(r"[A-Za-z0-9._-]{1,64}")
DEFAULT = "polaris"
X11_REASON = "Prostředí pro X11 PolarisOS nepodporuje."
LIMIT = 64 * 1024
# TryExec is resolved the same way by the service, the greeter and the session.
SEARCH_PATH = "/usr/local/bin:/usr/bin:/bin"


def _entry(path):
    """Keys of the [Desktop Entry] group."""
    with open(path, "rb") as f:
        text = f.read(LIMIT).decode("utf-8")
    keys, inside = {}, False
    for line in text.splitlines():
        line = line.strip()
        if line.startswith("["):
            inside = line == "[Desktop Entry]"
        elif inside and "=" in line and not line.startswith("#"):
            key, value = line.split("=", 1)
            keys.setdefault(key.rstrip(), value.lstrip())
    return keys


def parse_exec(line):
    """Exec= as an argument list following the Desktop Entry quoting rules, without
    any shell. Field codes are dropped. None when unusable."""
    escapes = {"s": " ", "n": "\n", "t": "\t", "r": "\r", "\\": "\\"}
    line = re.sub(r"\\([sntr\\])", lambda m: escapes[m.group(1)], line)
    arguments, current, quoted, i = [], None, False, 0
    while i < len(line):
        c = line[i]
        if quoted:
            if c == '"':
                quoted = False
            elif c == "\\" and i + 1 < len(line) and line[i + 1] in '"`$\\':
                i += 1
                current += line[i]
            else:
                current += c
        elif c == '"':
            quoted, current = True, current or ""
        elif c in " \t\n":
            if current is not None:
                arguments.append(current)
                current = None
        else:
            current = (current or "") + c
        i += 1
    if quoted:
        return None
    if current is not None:
        arguments.append(current)
    result = []
    for argument in arguments:
        if re.fullmatch(r"%[a-zA-Z]", argument):
            continue
        result.append(re.sub(r"%(.)", lambda m: "%" if m.group(1) == "%" else "", argument))
    if not result or not result[0] or any("\0" in a for a in result):
        return None
    return result


def _localised(keys, name):
    value = keys.get(f"{name}[cs]") or keys.get(name) or ""
    return "".join(c for c in value if c.isprintable())[:200]


def load(paths):
    """All usable sessions, PolarisOS first. Includes the private "argv" key."""
    found = []
    for kind, directories in (("wayland", paths.wayland_dirs), ("x11", paths.x_dirs)):
        seen = {}
        for directory in directories:
            try:
                names = os.listdir(directory)
            except OSError:
                continue
            for filename in names:
                ident = filename.removesuffix(".desktop")
                if (ident == filename or not ID_RE.fullmatch(ident) or ident in seen
                        or any(s["id"] == ident for s in found)):
                    continue
                path = os.path.join(directory, filename)
                if not os.path.isfile(path):
                    continue
                try:
                    keys = _entry(path)
                except (OSError, UnicodeError):
                    continue
                seen[ident] = None  # an earlier directory hides later ones
                if "true" in (keys.get("Hidden"), keys.get("NoDisplay")):
                    continue
                if keys.get("TryExec") and not shutil.which(keys["TryExec"], path=SEARCH_PATH):
                    continue
                argv = parse_exec(keys.get("Exec", ""))
                name = _localised(keys, "Name")
                if not argv or not name:
                    continue
                supported = kind == "wayland"
                seen[ident] = {
                    "id": ident, "name": name, "comment": _localised(keys, "Comment"),
                    "type": kind, "supported": supported,
                    "reason": "" if supported else X11_REASON,
                    "overscan": supported and ident == DEFAULT,
                    "default": supported and ident == DEFAULT,
                    "desktop_names": [n for n in keys.get("DesktopNames", "").split(";")
                                      if DESKTOP_NAME_RE.fullmatch(n)],
                    "argv": argv}
        found += sorted((s for s in seen.values() if s),
                        key=lambda s: (s["id"] != DEFAULT, s["name"].casefold()))
    return found


def listing(paths):
    return [{k: v for k, v in s.items() if k != "argv"} for s in load(paths)]


def usable(paths, ident):
    return any(s["id"] == ident and s["supported"] for s in load(paths))


def environment(session):
    """Variables logind and the desktop expect."""
    result = {"XDG_SESSION_TYPE": "wayland", "XDG_SESSION_DESKTOP": session["id"]}
    if session["desktop_names"]:
        result["XDG_CURRENT_DESKTOP"] = ":".join(session["desktop_names"])
    return result
