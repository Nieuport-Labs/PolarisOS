"""PIN pairing with brute-force protection, and long-lived device tokens."""
import hashlib
import hmac
import json
import logging
import os
import secrets
import tempfile
import time
from collections import OrderedDict
from dataclasses import dataclass
from pathlib import Path

log = logging.getLogger(__name__)

PIN_DIGITS = 6
CLIENT_ATTEMPTS = 5          # failures from one address before it is locked
GLOBAL_ATTEMPTS = 10         # failures from anywhere before everybody is locked
BASE_LOCK = 60
MAX_LOCK = 3600
FORGIVE_AFTER = 6 * 3600     # quiet time after which escalation is forgotten
MAX_CLIENTS = 256
MAX_DEVICES = 8


@dataclass(frozen=True)
class Attempt:
    ok: bool
    retry_after: int = 0
    checked: bool = True     # False when rejected without looking at the PIN


class _Counter:
    def __init__(self, limit):
        self.limit = limit
        self.failures = 0
        self.locks = 0
        self.locked_until = 0.0
        self.last = 0.0

    def remaining(self, now):
        return max(0.0, self.locked_until - now)

    def fail(self, now) -> bool:
        """Count a failure; True if this one triggered a lockout."""
        if now - self.last > FORGIVE_AFTER:
            self.failures = self.locks = 0
        self.last = now
        self.failures += 1
        if self.failures < self.limit:
            return False
        self.failures = 0
        self.locked_until = now + min(BASE_LOCK * 2 ** min(self.locks, 10), MAX_LOCK)
        self.locks += 1
        return True


class Pairing:
    """The PIN shown on the TV.  Single use; replaced after a global lockout."""

    def __init__(self, clock=time.monotonic):
        self.clock = clock
        self._listeners = []
        self._clients = OrderedDict()
        self._global = _Counter(GLOBAL_ATTEMPTS)
        self.pin = self._new_pin()

    @staticmethod
    def _new_pin():
        return f"{secrets.randbelow(10 ** PIN_DIGITS):0{PIN_DIGITS}d}"

    def on_change(self, callback):
        self._listeners.append(callback)

    def rotate(self):
        old = self.pin
        while self.pin == old:
            self.pin = self._new_pin()
        for callback in self._listeners:
            callback()

    def attempt(self, client: str, pin) -> Attempt:
        now = self.clock()
        counter = self._clients.get(client)
        wait = max(self._global.remaining(now), counter.remaining(now) if counter else 0)
        if wait > 0:
            return Attempt(False, int(wait) + (wait % 1 > 0), checked=False)
        valid = (isinstance(pin, str) and pin.isascii()
                 and hmac.compare_digest(pin.encode(), self.pin.encode()))
        if valid:
            self._clients.pop(client, None)
            self._global = _Counter(GLOBAL_ATTEMPTS)
            self.rotate()
            return Attempt(True)
        if counter is None:
            counter = self._clients[client] = _Counter(CLIENT_ATTEMPTS)
            while len(self._clients) > MAX_CLIENTS:
                self._clients.popitem(last=False)
        counter.fail(now)
        if self._global.fail(now):
            log.warning("phone pairing locked after repeated wrong PINs (last from %s)", client)
            self.rotate()
        wait = max(self._global.remaining(now), counter.remaining(now))
        return Attempt(False, int(round(wait)))


def default_token_path() -> Path:
    base = os.environ.get("XDG_STATE_HOME") or os.path.join(os.path.expanduser("~"), ".local", "state")
    return Path(base) / "polaris" / "remote-devices.json"


def write_private_json(path, data):
    """Atomically replace ``path`` with a file readable only by the owner."""
    path = Path(path)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".polaris-")     # created 0600
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            os.fchmod(fh.fileno(), 0o600)
            json.dump(data, fh)
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


class TokenStore:
    """Paired devices; only SHA-256 hashes of the tokens are stored."""

    def __init__(self, path=None):
        self.path = Path(path) if path is not None else default_token_path()
        self._stamp = object()
        self._hashes = []

    def _load(self):
        try:
            st = os.stat(self.path)
            stamp = (st.st_ino, st.st_mtime_ns, st.st_size)
        except OSError:
            stamp = None
        if stamp == self._stamp:
            return
        hashes = []
        if stamp is not None:
            try:
                entries = json.loads(self.path.read_bytes()[: 1 << 16])["tokens"]
                hashes = [x for x in entries if isinstance(x, str) and len(x) == 64 and x.isascii()]
            except (OSError, ValueError, KeyError, TypeError, RecursionError):
                log.warning("ignoring unreadable %s", self.path)
        self._hashes, self._stamp = hashes, stamp

    @staticmethod
    def _hash(token):
        return hashlib.sha256(token.encode("utf-8")).hexdigest()

    def issue(self) -> str:
        self._load()
        token = secrets.token_urlsafe(32)
        hashes = (self._hashes + [self._hash(token)])[-MAX_DEVICES:]
        self.path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        write_private_json(self.path, {"tokens": hashes})
        self._stamp = object()
        return token

    def verify(self, token) -> bool:
        if not isinstance(token, str) or not 0 < len(token) <= 128 or not token.isascii():
            return False
        self._load()
        digest = self._hash(token)
        found = False
        for known in self._hashes:
            found |= hmac.compare_digest(digest, known)
        return found

    def forget_all(self):
        try:
            os.unlink(self.path)
        except FileNotFoundError:
            pass
        self._stamp = object()
