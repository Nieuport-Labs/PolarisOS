"""Paths, error sentences, tolerant/atomic files and cleaning of server data."""
import fcntl
import json
import math
import os
import re
import tempfile
import unicodedata
from contextlib import contextmanager
from pathlib import Path
from urllib.parse import urlsplit

ITEM_RE = re.compile(r"[A-Za-z0-9_-]{1,64}")
# Printable, without spaces and quotes: safe inside any HTTP header.
TOKEN_RE = re.compile(r"[A-Za-z0-9._~+/=-]{1,2048}")

# code: (Czech, English). One sentence each; never put server data or secrets here.
ERRORS = {
    "offline": ("Server je nedostupný.", "The server is unreachable."),
    "tls": ("Certifikát serveru nelze ověřit (u vlastního certifikátu použijte --ca-file).",
            "The server certificate cannot be verified (use --ca-file for your own certificate)."),
    "auth": ("Přihlášení vypršelo nebo bylo odmítnuto, přihlaste se znovu.",
             "The sign-in expired or was refused, sign in again."),
    "http": ("Server vrátil chybu.", "The server returned an error."),
    "redirect": ("Server přesměrovává na jinou adresu, zadejte ji přímo.",
                 "The server redirects to another address, enter that address instead."),
    "invalid": ("Server poslal neplatnou nebo příliš velkou odpověď.",
                "The server sent an invalid or oversized reply."),
    "identity": ("Na uložené adrese odpovídá jiný server.",
                 "A different server answers at the saved address."),
    "error": ("Obnovení ze serveru selhalo.", "Refreshing from the server failed."),
}


class MediaError(Exception):
    """An error shown to the user as one sentence; `code` is a key of ERRORS."""

    def __init__(self, czech, english, code="error", status=0):
        super().__init__(czech, english)
        self.czech, self.english = czech, english
        self.code, self.status = code, status

    @classmethod
    def of(cls, code, status=0):
        return cls(*ERRORS[code], code=code, status=status)

    def during(self, czech, english):
        """The same error, saying which step failed."""
        return MediaError(f"{czech}: {self.czech}", f"{english}: {self.english}",
                          self.code, self.status)

    def __str__(self):
        return with_status(tr(self.czech, self.english), self.status)


def with_status(sentence, status):
    """The sentence with the HTTP status (a number only: nothing the server wrote)."""
    return f"{sentence.rstrip('.')} (HTTP {status})." if status else sentence


def tr(czech, english):
    """The message in the interface language (config ui.language, Czech by default)."""
    ui = (read_json(config_dir() / "config.json") or {}).get("ui")
    return english if isinstance(ui, dict) and ui.get("language") == "en" else czech


def _xdg(variable, fallback):
    value = os.environ.get(variable, "")
    return Path(value) if os.path.isabs(value) else Path.home() / fallback


def config_dir():
    return _xdg("XDG_CONFIG_HOME", ".config") / "polaris"


def cache_dir():
    return _xdg("XDG_CACHE_HOME", ".cache") / "polaris" / "media"


def runtime_dir():
    value = os.environ.get("XDG_RUNTIME_DIR", "")
    if os.path.isabs(value):
        return Path(value) / "polaris-media"
    return _xdg("XDG_STATE_HOME", ".local/state") / "polaris" / "media-run"


def env_number(name, default):
    try:
        value = float(os.environ[name])
    except (KeyError, ValueError):
        return default
    return value if math.isfinite(value) and value > 0 else default


def read_json(path, default=None):
    """The JSON object in `path`, or `default` if missing or broken."""
    try:
        with open(path, encoding="utf-8") as f:
            value = json.load(f)
    except (OSError, ValueError, RecursionError):
        return default
    return value if isinstance(value, dict) else default


def write_atomic(path, data):
    """Replace `path` atomically; the new file is readable by the owner only."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".tmp-")  # mode 0600
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
        os.replace(tmp, path)
    except BaseException:
        os.unlink(tmp)
        raise


def write_json(path, value):
    write_atomic(path, (json.dumps(value, ensure_ascii=False, indent=1) + "\n").encode(
        "utf-8", "replace"))


def lock_file(name):
    directory = runtime_dir()
    directory.mkdir(parents=True, exist_ok=True, mode=0o700)
    return os.open(directory / f"{name}.lock", os.O_RDWR | os.O_CREAT, 0o600)


@contextmanager
def locked(name):
    fd = lock_file(name)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        yield
    finally:
        os.close(fd)


def clean_url(value):
    """A server base address without a trailing slash, or None if unacceptable."""
    if not isinstance(value, str) or not value or len(value) > 2048:
        return None
    if any(c.isspace() or ord(c) < 32 or ord(c) >= 127 for c in value) or "\\" in value:
        return None
    try:
        parts = urlsplit(value)
        parts.port  # raises ValueError for a nonsensical port
    except ValueError:
        return None
    if parts.scheme not in ("http", "https") or not parts.hostname:
        return None
    if "@" in parts.netloc or "?" in value or "#" in value:
        return None
    return value.rstrip("/")


def text(value, limit=300):
    """One line of plain text from a server."""
    if not isinstance(value, str):
        return ""
    value = "".join(" " if unicodedata.category(c).startswith("C") else c
                    for c in value[:limit * 4])
    return " ".join(value.split())[:limit]


def count(value):
    """A non-negative integer (any size), or None."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    if isinstance(value, float) and not math.isfinite(value):
        return None
    return int(value) if value >= 0 else None


def small(value, low=0, high=100_000):
    value = count(value)
    return value if value is not None and low <= value <= high else None


def item_id(value):
    return value if isinstance(value, str) and ITEM_RE.fullmatch(value) else None
