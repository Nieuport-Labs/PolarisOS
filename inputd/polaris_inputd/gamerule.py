"""Decides whether the active window wants the gamepad for itself.

The rule: the pad belongs to the application when the active window
  1. has a well-known game / game-streaming app_id, or
  2. is a catalog entry with category "games" or web inputMode "native", or
  3. was started (directly or indirectly) by Steam, gamescope, Moonlight or RetroArch.
The home window never counts.  (The daemon additionally leaves gamepads alone
whenever the compositor is unreachable.)
"""
import fnmatch
import json
import os
import time
from pathlib import Path
from urllib.parse import urlsplit

APP_ID_PATTERNS = (
    "steam", "steam_app_*", "com.valvesoftware.steam", "steamwebhelper",
    "moonlight", "moonlight-qt", "com.moonlight_stream.moonlight",
    "gamescope", "retroarch", "org.libretro.retroarch",
    "heroic", "com.heroicgameslauncher.hgl",
    "dolphin-emu", "org.dolphinemu.dolphinemu", "pcsx2*", "net.pcsx2.pcsx2",
    "ppsspp*", "org.ppsspp.ppsspp",
    "chiaki*", "io.github.streetpea.chiaki4deck", "re.chiaki.chiaki",
)
ANCESTORS = frozenset({"steam", "gamescope", "gamescope-wl", "moonlight", "retroarch"})
_RELOAD = 10.0


def default_catalog_dirs():
    explicit = os.environ.get("POLARIS_CATALOG_DIRS")
    if explicit:
        return [Path(p) for p in explicit.split(":") if p]
    data = os.environ.get("XDG_DATA_HOME") or os.path.join(os.path.expanduser("~"), ".local", "share")
    return [Path("/usr/share/polaris/catalog"), Path(data) / "polaris" / "apps"]


def _text(value) -> str:
    return value if isinstance(value, str) else ""


def _manifest_patterns(manifest):
    """app_id patterns (lower case) for one catalog entry that wants the pad."""
    web = manifest.get("web") if isinstance(manifest.get("web"), dict) else {}
    games = manifest.get("category") == "games"
    if not games and web.get("inputMode") != "native":
        return []
    kind = manifest.get("kind")
    found = []
    if kind == "flatpak" and isinstance(manifest.get("flatpak"), dict):
        found.append(_text(manifest["flatpak"].get("appId")))
    elif kind == "native" and isinstance(manifest.get("native"), dict):
        command = manifest["native"].get("command")
        if isinstance(command, list) and command:
            name = os.path.basename(_text(command[0]))
            if name not in ("flatpak", "sh", "bash", "env"):
                found.append(name)
    elif kind == "web":
        try:
            host = urlsplit(_text(web.get("url"))).hostname
        except ValueError:
            host = None
        if host:
            # Chromium/Brave app windows: "<browser>-<host>__<path>-<profile>"
            return [f"*-{glob_escape(host.lower())}__*"]
    return [glob_escape(f.lower()) for f in found if f]


def glob_escape(text: str) -> str:
    return "".join(f"[{c}]" if c in "*?[" else c for c in text)


class GameRule:
    def __init__(self, catalog_dirs=None, proc_root="/proc", clock=time.monotonic):
        self.catalog_dirs = catalog_dirs
        self.proc_root = Path(proc_root)
        self.clock = clock
        self._patterns = ()
        self._loaded = None

    def _catalog(self):
        now = self.clock()
        if self._loaded is None or now - self._loaded >= _RELOAD:
            manifests = {}
            for directory in self.catalog_dirs or default_catalog_dirs():
                try:
                    files = sorted(Path(directory).glob("*.json"))
                except OSError:
                    continue
                for path in files:
                    try:
                        data = json.loads(path.read_bytes()[: 1 << 16])
                    except (OSError, ValueError, RecursionError):
                        continue
                    if isinstance(data, dict) and isinstance(data.get("id"), str):
                        manifests[data["id"]] = data     # later directories override
            self._patterns = tuple(p for m in manifests.values() for p in _manifest_patterns(m))
            self._loaded = now
        return self._patterns

    def _started_by_game_launcher(self, pid) -> bool:
        for _ in range(16):
            if type(pid) is not int or pid <= 1:
                return False
            try:
                stat = (self.proc_root / str(pid) / "stat").read_text(errors="replace")
                comm = stat[stat.index("(") + 1: stat.rindex(")")]
                parent = int(stat[stat.rindex(")") + 1:].split()[1])
            except (OSError, ValueError, IndexError):
                return False
            if comm.lower() in ANCESTORS:
                return True
            pid = parent
        return False

    def is_game(self, window) -> bool:
        if not isinstance(window, dict) or window.get("home") is True:
            return False
        app_id = _text(window.get("app_id")).lower()
        if app_id and any(fnmatch.fnmatchcase(app_id, p) for p in APP_ID_PATTERNS + self._catalog()):
            return True
        return self._started_by_game_launcher(window.get("pid"))

    def active_game(self, windows) -> bool:
        return any(isinstance(w, dict) and w.get("active") is True and self.is_game(w)
                   for w in windows or ())
