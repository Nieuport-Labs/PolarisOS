"""State under /var/lib/polaris. Every write is atomic (temp file, fsync, rename).

accounts/ and auth/ are readable by root only; device.json, login.json, avatars/
and surround/ are world readable."""
import json
import os
import secrets
import tempfile

from . import validate
from .errors import Failure

DEFAULT_DEVICE = {
    "version": 1,
    "overscan": {"top": 0, "right": 0, "bottom": 0, "left": 0},
    "surround": {"mode": "black", "color": "#2a1d14", "image": ""},
}


def write_atomic(path, data, mode):
    directory = os.path.dirname(path)
    handle, temporary = tempfile.mkstemp(dir=directory, prefix=".tmp-")
    try:
        with os.fdopen(handle, "wb") as f:
            os.fchmod(f.fileno(), mode)
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        os.replace(temporary, path)
    except BaseException:
        if os.path.exists(temporary):
            os.unlink(temporary)
        raise
    fd = os.open(directory, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def write_json(path, value, mode):
    write_atomic(path, (json.dumps(value, indent=1) + "\n").encode(), mode)


def read_json(path):
    """The object stored in path, or None when it is missing or unusable."""
    try:
        with open(path, "rb") as f:
            value = json.loads(f.read(1 << 20))
    except (OSError, ValueError, RecursionError):
        return None
    return value if isinstance(value, dict) else None


def make_dir(path, mode):
    os.makedirs(path, exist_ok=True)
    os.chmod(path, mode)


class Store:
    def __init__(self, paths):
        self.paths = paths

    def prepare(self):
        make_dir(self.paths.state, 0o755)
        make_dir(self.paths.accounts, 0o700)
        make_dir(self.paths.auth, 0o700)
        make_dir(self.paths.avatars, 0o755)
        make_dir(self.paths.surround, 0o755)

    # --- accounts ---------------------------------------------------------

    def _account_path(self, ident):
        validate.account_id(ident)
        return os.path.join(self.paths.accounts, ident + ".json")

    def has_records(self):
        """Whether any account file exists, readable or not."""
        try:
            return any(n.endswith(".json") for n in os.listdir(self.paths.accounts))
        except FileNotFoundError:
            return False

    def account_ids(self):
        try:
            names = os.listdir(self.paths.accounts)
        except FileNotFoundError:
            return []
        return sorted(n[:-5] for n in names
                      if n.endswith(".json") and validate.ID_RE.fullmatch(n[:-5]))

    def load_account(self, ident):
        """A structurally complete record, or None. A record without the "pin" key
        is damaged, so that damage can never turn into "no PIN"."""
        record = read_json(self._account_path(ident))
        if (record is None or record.get("id") != ident
                or type(record.get("uid")) is not int
                or not isinstance(record.get("name"), str)
                or "pin" not in record
                or not (record["pin"] is None or isinstance(record["pin"], dict))):
            return None
        return record

    def save_account(self, record):
        write_json(self._account_path(record["id"]), record, 0o600)

    def remove_account(self, ident):
        try:
            os.unlink(self._account_path(ident))
        except FileNotFoundError:
            pass

    def mark_initialized(self):
        write_atomic(self.paths.initialized, b"", 0o644)

    def is_first_run(self):
        return not os.path.lexists(self.paths.initialized) and not self.has_records()

    # --- images -----------------------------------------------------------

    def add_image(self, directory, prefix, data, extension):
        path = os.path.join(directory, f"{prefix}-{secrets.token_hex(8)}{extension}")
        write_atomic(path, data, 0o644)
        return path

    def remove_image(self, directory, path):
        """Deletes path only when it is a file directly inside directory."""
        if path and os.path.dirname(path) == directory:
            try:
                os.unlink(path)
            except OSError:
                pass

    # --- device-wide settings ---------------------------------------------

    def read_login(self):
        value = (read_json(self.paths.login) or {}).get("autologin")
        return value if isinstance(value, str) and validate.ID_RE.fullmatch(value) else None

    def write_login(self, ident):
        write_json(self.paths.login, {"autologin": ident}, 0o644)

    def last_uid(self):
        value = (read_json(self.paths.uids) or {}).get("last")
        return value if type(value) is int and 0 <= value < 60000 else 0

    def write_last_uid(self, uid):
        write_json(self.paths.uids, {"last": uid}, 0o600)

    def read_device(self):
        """device.json merged over the defaults; unknown keys are kept."""
        stored = read_json(self.paths.device) or {}
        device = {**stored, "version": 1}
        if device.get("language") not in validate.LANGUAGES:
            device.pop("language", None)  # optional: absent until somebody chooses
        for section, defaults in DEFAULT_DEVICE.items():
            if section == "version":
                continue
            given = stored.get(section)
            given = given if isinstance(given, dict) else {}
            device[section] = {**given}
            for key, default in defaults.items():
                value = given.get(key, default)
                if section == "overscan":
                    good = type(value) is int and 0 <= value <= validate.MARGIN_MAX
                elif key == "mode":
                    good = value in validate.SURROUND_MODES
                elif key == "color":
                    good = isinstance(value, str) and bool(validate.COLOR_RE.fullmatch(value))
                else:
                    good = isinstance(value, str)
                device[section][key] = value if good else default
        return device

    def write_device(self, device):
        try:
            write_json(self.paths.device, device, 0o644)
        except (ValueError, RecursionError):
            raise Failure("internal") from None
