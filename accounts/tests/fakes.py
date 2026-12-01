"""In-memory stand-in for the Linux user database, and image/session builders."""
import os
import shutil
import struct
import zlib

from polaris_accounts.paths import Paths
from polaris_accounts.service import Service
from polaris_accounts.system import SystemError_, UserInfo

GREETER_UID = 966
STRANGER_UID = 4000


class FakeSystem:
    def __init__(self, home_base):
        self.home_base = home_base
        self.users = {
            "root": UserInfo("root", 0, 0, "/root"),
            "greeter": UserInfo("greeter", GREETER_UID, GREETER_UID, "/"),
            "polaris": UserInfo("polaris", STRANGER_UID, STRANGER_UID, "/home/polaris"),
        }
        self.groups = {"root": set(), "wheel": set(), "greeter": set(), "polaris": set(),
                       "polaris-users": set(), "polaris-admin": set(), "polaris-child": set()}
        self.active = set()
        self.fail = set()
        self.calls = []

    def lookup_user(self, name):
        return self.users.get(name)

    def user_by_uid(self, uid):
        return next((u for u in self.users.values() if u.uid == uid), None)

    def name_taken(self, name):
        return name in self.users or name in self.groups

    def group_members(self, group):
        return set(self.groups.get(group, set()))

    def add_user(self, name, groups, uid_min):
        self.calls.append(("add_user", name, tuple(groups), uid_min))
        if "add_user" in self.fail:
            raise SystemError_("useradd failed")
        assert not self.name_taken(name)
        used = [u.uid for u in self.users.values() if uid_min <= u.uid < 4000]
        uid = max(used) + 1 if used else uid_min
        home = os.path.join(self.home_base, name)
        os.makedirs(home)
        self.users[name] = UserInfo(name, uid, uid, home)
        self.groups[name] = set()
        for group in groups:
            self.groups[group].add(name)

    def delete_user(self, name, remove_home):
        self.calls.append(("delete_user", name, remove_home))
        if "delete_user" in self.fail:
            raise SystemError_("userdel failed")
        user = self.users.pop(name)
        self.groups.pop(name, None)
        for members in self.groups.values():
            members.discard(name)
        if remove_home:
            shutil.rmtree(user.home)

    def set_group(self, name, group, member):
        self.calls.append(("set_group", name, group, member))
        if "set_group" in self.fail:
            raise SystemError_("gpasswd failed")
        (self.groups[group].add if member else self.groups[group].discard)(name)

    def is_active(self, uid):
        return uid in self.active


class Clock:
    def __init__(self):
        self.now = 1_000_000.0

    def __call__(self):
        return self.now


def write_session(directory, ident, body):
    os.makedirs(directory, exist_ok=True)
    with open(os.path.join(directory, ident + ".desktop"), "w", encoding="utf-8") as f:
        f.write("[Desktop Entry]\n" + body)


class Env:
    def __init__(self, tmp_path):
        self.root = str(tmp_path)
        home = os.path.join(self.root, "home")
        os.makedirs(home)
        self.paths = Paths(
            state=os.path.join(self.root, "state"),
            home_base=home,
            wayland_dirs=(os.path.join(self.root, "wayland-sessions"),),
            x_dirs=(os.path.join(self.root, "xsessions"),),
        )
        write_session(self.paths.wayland_dirs[0], "polaris",
                      "Name=PolarisOS\nExec=sh\nDesktopNames=Polaris\n")
        write_session(self.paths.wayland_dirs[0], "plasma",
                      "Name=KDE Plasma\nExec=sh -c true\n")
        write_session(self.paths.x_dirs[0], "openbox", "Name=Openbox\nExec=sh\n")
        self.system = FakeSystem(home)
        self.clock = Clock()
        self.service = Service(self.paths, self.system, clock=self.clock)

    def call(self, uid, **request):
        return self.service.handle(uid, request)

    def ok(self, uid, **request):
        response = self.call(uid, **request)
        assert response["ok"], response
        return response

    def err(self, uid, code, **request):
        response = self.call(uid, **request)
        assert not response["ok"], response
        assert response["error"] == code, response
        assert response["message"]
        return response

    def uid(self, name):
        return self.system.users[name].uid

    def account(self, ident, uid=0):
        return next(a for a in self.ok(uid, op="list")["accounts"] if a["id"] == ident)


def png(width=8, height=8):
    def chunk(kind, data):
        return (struct.pack(">I", len(data)) + kind + data
                + struct.pack(">I", zlib.crc32(kind + data)))

    header = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    pixels = zlib.compress(b"".join(b"\0" + b"\0" * 3 * min(width, 64)
                                    for _ in range(min(height, 64))))
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header) + chunk(b"IDAT", pixels)
            + chunk(b"IEND", b""))


def jpeg(width=8, height=8):
    sof = struct.pack(">BHHB", 8, height, width, 1) + b"\x01\x11\x00"
    return (b"\xff\xd8" + b"\xff\xc0" + struct.pack(">H", len(sof) + 2) + sof
            + b"\xff\xda\x00\x08\x01\x01\x00\x00\x3f\x00" + b"\x00" + b"\xff\xd9")
