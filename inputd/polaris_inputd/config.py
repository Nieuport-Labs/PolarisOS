"""Reading $XDG_CONFIG_HOME/polaris/config.json (see docs/INTERFACES.md).

The daemon never writes the file.  Anything missing or malformed falls back to
the default, and only a literal JSON ``true`` turns a feature on.
"""
import json
import os
import re
from dataclasses import dataclass
from pathlib import Path

_MAX_BYTES = 1 << 20
_COLOR = re.compile(r"#[0-9a-fA-F]{6}\Z")


@dataclass(frozen=True)
class Settings:
    phone: bool = False
    port: int = 8787
    language: str = "cs"
    accent: str = "#4f8cff"
    cec: bool = False
    cec_power_sync: bool = False


def config_path() -> Path:
    base = os.environ.get("XDG_CONFIG_HOME") or os.path.join(os.path.expanduser("~"), ".config")
    return Path(base) / "polaris" / "config.json"


def _section(data, name) -> dict:
    value = data.get(name) if isinstance(data, dict) else None
    return value if isinstance(value, dict) else {}


def parse(data) -> Settings:
    d = Settings()
    remote, ui, exp = (_section(data, n) for n in ("remote", "ui", "experimental"))
    port = remote.get("port")
    if type(port) is not int or not 1024 <= port <= 65535:
        port = d.port
    language = ui.get("language")
    if language not in ("cs", "en"):
        language = d.language
    accent = ui.get("accent")
    if not isinstance(accent, str) or not _COLOR.match(accent):
        accent = d.accent
    return Settings(
        phone=remote.get("phone") is True,
        port=port,
        language=language,
        accent=accent,
        cec=exp.get("cec") is True,
        cec_power_sync=exp.get("cecPowerSync") is True,
    )


def load(path=None) -> Settings:
    path = Path(path) if path is not None else config_path()
    try:
        if not path.is_file():
            return Settings()
        with open(path, "rb") as fh:
            raw = fh.read(_MAX_BYTES + 1)
        if len(raw) > _MAX_BYTES:
            return Settings()
        return parse(json.loads(raw.decode("utf-8")))
    except (OSError, ValueError, RecursionError):
        return Settings()


class Watcher:
    """Poll-based watcher; survives the file being replaced, removed or created."""

    def __init__(self, path=None):
        self.path = Path(path) if path is not None else config_path()
        self._current = None

    def poll(self):
        """Return new Settings if something relevant changed, otherwise None."""
        # The file is tiny; re-reading it avoids missing same-mtime rewrites.
        settings = load(self.path)
        if settings == self._current:
            return None
        self._current = settings
        return settings
