"""PIN hashes and brute-force protection.

The PIN is not the Unix password: it is a scrypt hash in the root-only account
record and is checked only by the polaris-login PAM service and by this service.
A short PIN cannot be protected by hashing alone, so every check goes through the
Limiter, whose state survives reboots."""
import contextlib
import fcntl
import hashlib
import hmac
import json
import math
import os
import secrets
from collections import namedtuple

from . import store, validate

SCRYPT_N, SCRYPT_R, SCRYPT_P = 2 ** 14, 8, 1

FREE_ATTEMPTS = 5
FIRST_LOCK, MAX_LOCK = 30, 900
FORGET_AFTER = 12 * 3600

Result = namedtuple("Result", "status retry_after")


def _scrypt(pin, salt, n):
    return hashlib.scrypt(pin.encode(), salt=salt, n=n, r=SCRYPT_R, p=SCRYPT_P,
                          maxmem=256 * 1024 * 1024, dklen=32)


def hash_pin(pin):
    salt = secrets.token_bytes(16)
    return {"algo": "scrypt", "n": SCRYPT_N, "r": SCRYPT_R, "p": SCRYPT_P,
            "salt": salt.hex(), "hash": _scrypt(pin, salt, SCRYPT_N).hex()}


def verify_pin(pin, stored):
    try:
        if (stored["algo"] != "scrypt" or stored["r"] != SCRYPT_R or stored["p"] != SCRYPT_P
                or stored["n"] not in (2 ** 14, 2 ** 15, 2 ** 16, 2 ** 17)):
            return False
        salt, expected = bytes.fromhex(stored["salt"]), bytes.fromhex(stored["hash"])
        if len(salt) < 16 or len(expected) != 32:
            return False
        return hmac.compare_digest(_scrypt(pin, salt, stored["n"]), expected)
    except (KeyError, TypeError, ValueError):
        return False


def _lock_length(failures):
    if failures < FREE_ATTEMPTS:
        return 0
    return min(FIRST_LOCK * 2 ** min(failures - FREE_ATTEMPTS, 16), MAX_LOCK)


class Limiter:
    """Five free attempts, then pauses of 30 s doubling up to 15 min."""

    def __init__(self, directory, clock):
        self.directory, self.clock = directory, clock

    def _path(self, name, suffix):
        validate.account_id(name)
        return os.path.join(self.directory, name + suffix)

    @contextlib.contextmanager
    def _locked(self, name):
        """Serialises the service and the PAM helper per account."""
        fd = os.open(self._path(name, ".lock"), os.O_WRONLY | os.O_CREAT, 0o600)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX)
            yield
        finally:
            os.close(fd)

    def _save(self, name, state):
        store.write_json(self._path(name, ".json"), state, 0o600)

    def _load(self, name):
        now = self.clock()
        clean = {"failures": 0, "last": now, "locked_until": 0}
        try:
            with open(self._path(name, ".json"), "rb") as f:
                raw = f.read(4096)
        except FileNotFoundError:
            return clean
        try:
            value = json.loads(raw)
            state = {"failures": int(value["failures"]), "last": float(value["last"]),
                     "locked_until": float(value["locked_until"])}
            if state["failures"] < 0 or not all(map(math.isfinite, state.values())):
                raise ValueError
        except (ValueError, TypeError, KeyError, OverflowError, RecursionError):
            # Damaged state fails closed, but only for one first-level pause.
            state = {"failures": FREE_ATTEMPTS, "last": now,
                     "locked_until": now + FIRST_LOCK}
            self._save(name, state)
            return state
        length = _lock_length(state["failures"])
        if state["locked_until"] - now > length:  # the clock was moved back
            state.update(last=now, locked_until=now + length)
            self._save(name, state)
        if now >= state["locked_until"] and now - state["last"] > FORGET_AFTER:
            return clean
        return state

    def status(self, name):
        """(seconds still locked, attempts left before the next pause)."""
        with self._locked(name):
            state = self._load(name)
        wait = max(0, math.ceil(state["locked_until"] - self.clock()))
        left = 0 if wait else max(1, FREE_ATTEMPTS - state["failures"])
        return wait, left

    def attempt(self, name, check):
        """Runs check() unless locked. The failure is written down before the check,
        so cutting the power or killing the process does not give a free guess."""
        with self._locked(name):
            state = self._load(name)
            now = self.clock()
            if state["locked_until"] > now:
                return Result("locked", math.ceil(state["locked_until"] - now))
            failures = state["failures"] + 1
            length = _lock_length(failures)
            self._save(name, {"failures": failures, "last": now,
                              "locked_until": now + length if length else 0})
            if check():
                self._remove(name)
                return Result("ok", 0)
            return Result("bad", length)

    def _remove(self, name):
        try:
            os.unlink(self._path(name, ".json"))
        except FileNotFoundError:
            pass

    def reset(self, name):
        with self._locked(name):
            self._remove(name)
