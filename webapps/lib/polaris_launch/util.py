"""Paths, errors and tolerant/atomic JSON files."""
import fcntl
import json
import os
import re
import tempfile
from contextlib import contextmanager
from pathlib import Path
from urllib.parse import urlsplit

ID_RE = re.compile(r"[a-z0-9][a-z0-9_-]{0,63}")
FLATPAK_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_-]*(\.[A-Za-z_][A-Za-z0-9_-]*){2,}")


class LaunchError(Exception):
    """An error shown to the user as one sentence."""


def tr(czech, english):
    """The message in the interface language (config ui.language, Czech by default)."""
    ui = (read_json(config_dir() / "config.json") or {}).get("ui")
    return english if isinstance(ui, dict) and ui.get("language") == "en" else czech


def valid_id(value):
    return isinstance(value, str) and ID_RE.fullmatch(value) is not None


def valid_url(value):
    if not isinstance(value, str) or not value or len(value) > 2048:
        return False
    if any(c.isspace() or ord(c) < 32 or ord(c) == 127 for c in value):
        return False
    try:
        parts = urlsplit(value)
        parts.port  # raises ValueError for a nonsensical port
    except ValueError:
        return False
    return parts.scheme in ("http", "https") and bool(parts.hostname)


def _xdg(variable, fallback):
    value = os.environ.get(variable, "")
    if os.path.isabs(value):
        return Path(value)
    return Path.home() / fallback


def config_dir():
    return _xdg("XDG_CONFIG_HOME", ".config") / "polaris"


def data_home():
    return _xdg("XDG_DATA_HOME", ".local/share")


def data_dir():
    return data_home() / "polaris"


def state_dir():
    return _xdg("XDG_STATE_HOME", ".local/state") / "polaris"


def runtime_dir():
    value = os.environ.get("XDG_RUNTIME_DIR", "")
    return Path(value) / "polaris-launch" if os.path.isabs(value) else state_dir() / "run"


def share_dir():
    """/usr/share/polaris/webapps when installed, webapps/ in a source tree."""
    override = os.environ.get("POLARIS_SHARE_DIR")
    return Path(override) if override else Path(__file__).resolve().parents[2]


def read_json(path, default=None):
    """Return the JSON object in `path`, or `default` if missing or broken."""
    try:
        with open(path, encoding="utf-8") as f:
            value = json.load(f)
    except (OSError, ValueError, RecursionError):
        return default
    return value if isinstance(value, dict) else default


def write_atomic(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".tmp-")
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
        os.replace(tmp, path)
    except BaseException:
        os.unlink(tmp)
        raise


def write_json(path, value):
    write_atomic(path, (json.dumps(value, ensure_ascii=False, indent=2) + "\n").encode())


@contextmanager
def locked(name):
    """Serialise concurrent polaris-launch invocations."""
    directory = runtime_dir()
    directory.mkdir(parents=True, exist_ok=True, mode=0o700)
    with open(directory / f"{name}.lock", "w") as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        yield
