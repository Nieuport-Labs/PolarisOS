"""Operations of the root service and who may call them.

handle(uid, request) is the only entry point; uid is the kernel-verified peer uid.
Every request is checked and carried out under one lock, so roles, "first run" and
"last administrator" cannot change between the check and the action."""
import logging
import os
import re
import stat
import threading
import time
import unicodedata

from . import auth, sessions, validate
from .errors import Failure, reply
from .store import Store, make_dir
from .system import SystemError_

log = logging.getLogger("polaris.accounts")

GREETER_USER = "greeter"
USERS, ADMINS, CHILDREN = "polaris-users", "polaris-admin", "polaris-child"
UID_MIN, UID_MAX = 1000, 60000
MAX_ACCOUNTS = 16
DEFAULT_COLOR = "#2f6fed"
RESERVED = ("root", "greeter", "nobody", "admin", "user")

# operation -> (required fields, optional fields)
OPERATIONS = {
    "list": ((), ()),
    "login_info": (("id",), ()),
    "sessions": ((), ()),
    "device_get": ((), ()),
    "create_first_admin": (("name",), ("pin", "color")),
    "create": (("name",), ("pin", "color", "admin", "child", "auth")),
    "rename": (("id", "name"), ("auth",)),
    "set_avatar": (("id",), ("color", "image", "auth")),
    "set_pin": (("id", "pin"), ("current_pin", "auth")),
    "set_role": (("id", "admin", "child"), ("auth",)),
    "delete": (("id", "delete_home"), ("auth",)),
    "unlock": (("id",), ("auth",)),
    "set_session": (("id", "session"), ()),
    "set_device": ((), ("overscan", "surround", "language")),
    "set_surround_image": (("image",), ()),
    "set_autologin": (("id",), ("auth",)),
}
PUBLIC = ("sessions", "device_get")


class Caller:
    def __init__(self, uid, role, ident=None):
        self.uid, self.role, self.id = uid, role, ident


class Service:
    def __init__(self, paths, system, clock=time.time):
        self.paths, self.system, self.clock = paths, system, clock
        self.store = Store(paths)
        self.store.prepare()
        self.limiter = auth.Limiter(paths.auth, clock)
        self.lock = threading.Lock()

    # --- identity ---------------------------------------------------------

    def managed(self, ident):
        """The record of a PolarisOS account that matches a real Linux user, or None.
        Anything else on the system is invisible and untouchable."""
        if not isinstance(ident, str) or not validate.ID_RE.fullmatch(ident):
            return None
        record = self.store.load_account(ident)
        user = self.system.lookup_user(ident)
        if (record is None or user is None or user.uid != record["uid"]
                or not UID_MIN <= user.uid <= UID_MAX
                or ident not in self.system.group_members(USERS)):
            return None
        return record

    def accounts(self):
        return [r for r in map(self.managed, self.store.account_ids()) if r]

    def is_admin(self, ident):
        return ident in self.system.group_members(ADMINS)

    def caller(self, uid):
        if uid == 0:
            return Caller(uid, "root")
        greeter = self.system.lookup_user(GREETER_USER)
        if greeter and uid == greeter.uid:
            return Caller(uid, "greeter")
        user = self.system.user_by_uid(uid)
        if user and self.managed(user.name):
            if self.is_admin(user.name):
                return Caller(uid, "admin", user.name)
            child = user.name in self.system.group_members(CHILDREN)
            return Caller(uid, "child" if child else "user", user.name)
        return Caller(uid, None)

    # --- dispatch ---------------------------------------------------------

    def handle(self, uid, request):
        operation = target = "-"
        try:
            if not isinstance(request, dict):
                raise Failure("bad_request")
            op = request.get("op")
            if not isinstance(op, str) or op not in OPERATIONS:
                raise Failure("bad_request")
            operation = op
            given = request.get("id")
            if isinstance(given, str) and validate.ID_RE.fullmatch(given):
                target = given
            with self.lock:
                caller = self.caller(uid)
                if caller.role is None and op not in PUBLIC:
                    raise Failure("forbidden")
                required, optional = OPERATIONS[op]
                fields = set(request) - {"op"}
                if not set(required) <= fields <= set(required) | set(optional):
                    raise Failure("bad_request")
                result = {"ok": True, **getattr(self, "op_" + op)(caller, request)}
        except Failure as failure:
            result = reply(failure.code, **failure.extra)
        except SystemError_ as error:
            log.error("op=%s system: %s", operation, error)  # tool name and code only
            result = reply("system")
        except Exception as error:  # never leak details: they may quote input
            trace = error.__traceback__
            while trace.tb_next:
                trace = trace.tb_next
            log.error("op=%s internal %s at %s:%d", operation, type(error).__name__,
                      os.path.basename(trace.tb_frame.f_code.co_filename), trace.tb_lineno)
            result = reply("internal")
        log.info("op=%s uid=%d target=%s result=%s", operation, uid, target,
                 "ok" if result["ok"] else result["error"])
        return result

    # --- authorisation ----------------------------------------------------

    def _check_pin(self, record, pin):
        """Rate-limited comparison of pin with the account's PIN."""
        pin = pin if isinstance(pin, str) and validate.PIN_RE.fullmatch(pin) else None
        if pin is None:
            raise Failure("bad_pin_format")
        result = self.limiter.attempt(
            record["id"], lambda: auth.verify_pin(pin, record["pin"]))
        if result.status == "locked" or (result.status == "bad" and result.retry_after):
            raise Failure("locked", retry_after=result.retry_after)
        if result.status != "ok":
            raise Failure("bad_pin", attempts_left=self.limiter.status(record["id"])[1])

    def _manage(self, caller, request):
        """Administrators and root may manage. The greeter (nobody is logged in)
        may only do what it could do by logging in as an administrator: it must
        name one and give that account's PIN, if there is one."""
        if "auth" in request and caller.role != "greeter":
            raise Failure("bad_request")
        if caller.role in ("root", "admin"):
            return
        if caller.role != "greeter":
            raise Failure("forbidden")
        given = request.get("auth")
        if given is None:
            raise Failure("admin_auth_required")
        if (not isinstance(given, dict) or not set(given) <= {"admin", "pin"}
                or "admin" not in given):
            raise Failure("bad_request")
        record = self.managed(given["admin"])
        if record is None or not self.is_admin(record["id"]):
            raise Failure("forbidden")
        if record["pin"] is not None:
            if given.get("pin") is None:
                raise Failure("admin_auth_required")
            self._check_pin(record, given["pin"])

    def _target(self, request):
        record = self.managed(validate.account_id(request["id"]))
        if record is None:
            raise Failure("not_found")
        return record

    def _self_or_manage(self, caller, request):
        """Returns (record, is_own_account)."""
        own = caller.id is not None and request["id"] == caller.id
        if own:
            if "auth" in request:
                raise Failure("bad_request")
        else:
            self._manage(caller, request)
        return self._target(request), own

    # --- views ------------------------------------------------------------

    def _session_of(self, record):
        chosen = record.get("session")
        if isinstance(chosen, str) and sessions.usable(self.paths, chosen):
            return chosen
        return sessions.DEFAULT

    def _view(self, record):
        ident = record["id"]
        has_pin = record["pin"] is not None
        return {
            "id": ident,
            "name": record["name"],
            "avatar": {"color": record.get("color", DEFAULT_COLOR),
                       "image": record.get("image", "")},
            "has_pin": has_pin,
            "pin_length": record.get("pin_length", 0) if has_pin else 0,
            "admin": self.is_admin(ident),
            "child": ident in self.system.group_members(CHILDREN),
            "session": self._session_of(record),
            "logged_in": self.system.is_active(record["uid"]),
            "locked_for": self.limiter.status(ident)[0],
        }

    def autologin(self):
        ident = self.store.read_login()
        return ident if ident and self.managed(ident) else None

    def op_list(self, caller, request):
        return {"accounts": [self._view(r) for r in self.accounts()],
                "first_run": self.store.is_first_run(),
                "autologin": self.autologin(),
                "you": {"role": caller.role, "id": caller.id}}

    def op_login_info(self, caller, request):
        if caller.role not in ("root", "greeter", "admin") and request["id"] != caller.id:
            raise Failure("forbidden")
        view = self._view(self._target(request))
        wait, left = self.limiter.status(view["id"])
        return {"id": view["id"], "has_pin": view["has_pin"],
                "pin_length": view["pin_length"], "session": view["session"],
                "locked_for": wait, "attempts_left": left}

    def op_sessions(self, caller, request):
        return {"sessions": sessions.listing(self.paths)}

    # --- accounts ---------------------------------------------------------

    def _unique_name(self, value, own=None):
        value = validate.name(value)

        def key(text):
            return unicodedata.normalize("NFKC", text).casefold()

        for ident in self.store.account_ids():
            record = self.store.load_account(ident)
            if record and ident != own and key(record["name"]) == key(value):
                raise Failure("name_taken")
        return value

    def _free_username(self, name):
        """A new Linux user name made from the display name. Clients never choose it."""
        plain = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode()
        base = re.sub(r"[^a-z0-9]", "", plain.lower()).lstrip("0123456789")[:24]
        if not base or base.startswith("polaris"):
            base = "user"
            candidates = [base]
        else:
            candidates = [] if base in RESERVED else [base]
        candidates += [f"{base}{n}" for n in range(2, 1000)]
        for candidate in candidates:
            if (not self.system.name_taken(candidate)
                    and not os.path.lexists(os.path.join(self.paths.home_base, candidate))
                    and not os.path.lexists(
                        os.path.join(self.paths.accounts, candidate + ".json"))):
                return candidate
        raise Failure("too_many")

    def _create(self, request, admin, child):
        name = self._unique_name(request["name"])
        pin = request.get("pin")
        if pin is not None:
            pin = validate.pin(pin)
        color = validate.color(request["color"]) if "color" in request else DEFAULT_COLOR
        if len(self.store.account_ids()) >= MAX_ACCOUNTS:
            raise Failure("too_many")
        ident = self._free_username(name)
        groups = [USERS] + ([ADMINS] if admin else []) + ([CHILDREN] if child else [])
        uid_min = max(UID_MIN, self.store.last_uid() + 1)  # never reuse a uid
        try:
            self.system.add_user(ident, groups, uid_min)
            user = self.system.lookup_user(ident)
            if user is None or not UID_MIN <= user.uid <= UID_MAX:
                raise SystemError_("new user not usable")
            self.store.write_last_uid(max(user.uid, self.store.last_uid()))
            self.limiter.reset(ident)
            # The record is written last: without it nobody can log in, so there is
            # no moment when a PIN-protected account would be open.
            self.store.save_account({
                "id": ident, "uid": user.uid, "name": name, "color": color, "image": "",
                "pin": None if pin is None else auth.hash_pin(pin),
                "pin_length": 0 if pin is None else len(pin),
                "session": sessions.DEFAULT})
        except BaseException:
            # Undo only what carries our group: never a user somebody else made.
            if (ident in self.system.group_members(USERS)
                    and self.system.lookup_user(ident)):
                try:
                    self.system.delete_user(ident, True)
                except SystemError_ as error:
                    log.error("rollback failed: %s", error)
            raise
        return {"account": self._view(self.store.load_account(ident))}

    def op_create_first_admin(self, caller, request):
        if caller.role not in ("root", "greeter"):
            raise Failure("not_first_run" if not self.store.is_first_run() else "forbidden")
        if not self.store.is_first_run():
            raise Failure("not_first_run")
        result = self._create(request, admin=True, child=False)
        self.store.mark_initialized()
        return result

    def op_create(self, caller, request):
        if self.store.is_first_run():
            raise Failure("first_run")
        self._manage(caller, request)
        admin = validate.boolean(request.get("admin", False))
        child = validate.boolean(request.get("child", False))
        if admin and child:
            raise Failure("bad_request")
        return self._create(request, admin, child)

    def op_rename(self, caller, request):
        record, _ = self._self_or_manage(caller, request)
        record["name"] = self._unique_name(request["name"], own=record["id"])
        self.store.save_account(record)
        return {"account": self._view(record)}

    def op_set_avatar(self, caller, request):
        record, _ = self._self_or_manage(caller, request)
        if "color" not in request and "image" not in request:
            raise Failure("bad_request")
        color = validate.color(request["color"]) if "color" in request else None
        old = record.get("image", "")
        new = None
        if request.get("image") is not None:
            new = validate.image(request["image"], validate.AVATAR_BYTES,
                                 validate.AVATAR_SIDE)
        if color:
            record["color"] = color
        if "image" in request:
            record["image"] = "" if new is None else self.store.add_image(
                self.paths.avatars, record["id"], *new)
        self.store.save_account(record)
        if "image" in request:
            self.store.remove_image(self.paths.avatars, old)
        return {"account": self._view(record)}

    def op_set_pin(self, caller, request):
        record, own = self._self_or_manage(caller, request)
        pin = request["pin"]
        if pin is not None:
            pin = validate.pin(pin)
        if own and record["pin"] is not None:
            if request.get("current_pin") is None:
                raise Failure("current_pin_required")
            self._check_pin(record, request["current_pin"])
        added = record["pin"] is None and pin is not None
        record["pin"] = None if pin is None else auth.hash_pin(pin)
        record["pin_length"] = 0 if pin is None else len(pin)
        # A newly protected account must not keep opening by itself after boot.
        if added and self.store.read_login() == record["id"]:
            self.store.write_login(None)
        self.store.save_account(record)
        self.limiter.reset(record["id"])
        return {"account": self._view(record)}

    def _last_admin(self, ident):
        return self.is_admin(ident) and not any(
            r["id"] != ident and self.is_admin(r["id"]) for r in self.accounts())

    def op_set_role(self, caller, request):
        self._manage(caller, request)
        record = self._target(request)
        ident = record["id"]
        admin = validate.boolean(request["admin"])
        child = validate.boolean(request["child"])
        if admin and child:
            raise Failure("bad_request")
        if not admin and self._last_admin(ident):
            raise Failure("last_admin")
        changes = [(group, wanted) for group, wanted in ((ADMINS, admin), (CHILDREN, child))
                   if (ident in self.system.group_members(group)) != wanted]
        # Restrictions first: if the second step fails, rights are not widened.
        changes.sort(key=lambda c: c not in ((ADMINS, False), (CHILDREN, True)))
        for group, wanted in changes:
            self.system.set_group(ident, group, wanted)
        return {"account": self._view(record)}

    def op_delete(self, caller, request):
        self._manage(caller, request)
        record = self._target(request)
        ident = record["id"]
        delete_home = validate.boolean(request["delete_home"])
        if caller.uid == record["uid"]:
            raise Failure("own_account")
        if self._last_admin(ident):
            raise Failure("last_admin")
        if self.system.is_active(record["uid"]):
            raise Failure("busy")
        home = os.path.join(self.paths.home_base, ident)
        if self.system.lookup_user(ident).home != home:
            raise SystemError_("unexpected home directory")
        try:
            has_home = stat.S_ISDIR(os.lstat(home).st_mode)
            if not has_home:
                raise SystemError_("home is not a directory")
        except FileNotFoundError:
            has_home = False
        if not delete_home:
            make_dir(self.paths.removed_homes, 0o700)
        result = {}
        try:
            self.system.delete_user(ident, delete_home)
        except SystemError_:
            if self.system.lookup_user(ident):
                raise
            result["warning"] = "home_not_removed"
        if has_home and not delete_home:
            # Out of reach of every other account, whatever uid it gets.
            stem = os.path.join(self.paths.removed_homes, f"{ident}-{int(self.clock())}")
            destination, n = stem, 1
            while os.path.lexists(destination):
                n += 1
                destination = f"{stem}-{n}"
            os.rename(home, destination)
            result["kept_home"] = destination
        if self.store.read_login() == ident:
            self.store.write_login(None)
        self.store.remove_account(ident)
        self.store.remove_image(self.paths.avatars, record.get("image", ""))
        self.limiter.reset(ident)
        return result

    def op_unlock(self, caller, request):
        self._manage(caller, request)
        self.limiter.reset(self._target(request)["id"])
        return {}

    def op_set_session(self, caller, request):
        if caller.role not in ("root", "greeter", "admin") and request["id"] != caller.id:
            raise Failure("forbidden")
        record = self._target(request)
        chosen = request["session"]
        if not isinstance(chosen, str) or not sessions.usable(self.paths, chosen):
            raise Failure("bad_session")
        record["session"] = chosen
        self.store.save_account(record)
        return {"account": self._view(record)}

    def op_set_autologin(self, caller, request):
        self._manage(caller, request)
        ident = None if request["id"] is None else self._target(request)["id"]
        self.store.write_login(ident)
        return {"autologin": ident}

    # --- device-wide settings ---------------------------------------------

    def op_device_get(self, caller, request):
        return {"device": self.store.read_device()}

    def _may_set_device(self, caller):
        if caller.role not in ("root", "greeter", "admin", "user"):
            raise Failure("forbidden")

    def op_set_device(self, caller, request):
        self._may_set_device(caller)
        if not ({"overscan", "surround", "language"} & set(request)):
            raise Failure("bad_request")
        device = self.store.read_device()
        if "language" in request:
            # shown by the login screen; a user's own setting wins in their session
            if request["language"] not in validate.LANGUAGES:
                raise Failure("bad_request")
            device["language"] = request["language"]
        if "overscan" in request:
            given = request["overscan"]
            if not isinstance(given, dict) or not given or not set(given) <= set(validate.SIDES):
                raise Failure("bad_request")
            if not all(type(v) is int and 0 <= v <= validate.MARGIN_MAX
                       for v in given.values()):
                raise Failure("bad_request")
            device["overscan"].update(given)
        if "surround" in request:
            given = request["surround"]
            if not isinstance(given, dict) or not given or not set(given) <= {"mode", "color"}:
                raise Failure("bad_request")
            if "mode" in given:
                if given["mode"] not in validate.SURROUND_MODES:
                    raise Failure("bad_request")
                device["surround"]["mode"] = given["mode"]
            if "color" in given:
                device["surround"]["color"] = validate.color(given["color"])
        self.store.write_device(device)
        return {"device": device}

    def op_set_surround_image(self, caller, request):
        self._may_set_device(caller)
        new = None
        if request["image"] is not None:
            new = validate.image(request["image"], validate.SURROUND_BYTES,
                                 validate.SURROUND_SIDE, allow_jpeg=False)
        device = self.store.read_device()
        old = device["surround"]["image"]
        device["surround"]["image"] = "" if new is None else self.store.add_image(
            self.paths.surround, "surround", *new)
        self.store.write_device(device)
        self.store.remove_image(self.paths.surround, old)
        return {"device": device}
