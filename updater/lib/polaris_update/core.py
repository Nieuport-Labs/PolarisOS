"""Updating an installed PolarisOS.

A release of PolarisOS is a version of the package "polaris" together with a date of the
Arch Linux archive: the system always moves to a set of packages which was built and
tried together. Only pacman changes the system; nothing here touches home folders, the
accounts or the network settings.

    <repository>/polaris-release.json   {"version": "0.4.1", "snapshot": "2026/12/05"}
"""
import json
import os
import re
import shutil
import urllib.request

RELEASE = "/usr/share/polaris/release.json"
REPOSITORY = "/etc/pacman.d/polaris-repo"  # "Server = <url>", included by pacman.conf
MIRRORLIST = "/etc/pacman.d/mirrorlist"
ARCHIVE = "https://archive.archlinux.org/repos/{}/$repo/os/$arch"
VERSION_RE = re.compile(r"[0-9]{1,4}\.[0-9]{1,4}\.[0-9]{1,4}")
SNAPSHOT_RE = re.compile(r"20[0-9]{2}/(0[1-9]|1[0-2])/(0[1-9]|[12][0-9]|3[01])")
NEEDED_FREE = 3 * 10**9


class Failed(Exception):
    """`code` is what the interface translates."""

    def __init__(self, code, detail=""):
        super().__init__(detail or code)
        self.code = code


def release(value):
    """The release described by this object, checked."""
    if isinstance(value, dict):
        version, snapshot = value.get("version"), value.get("snapshot")
        if isinstance(version, str) and VERSION_RE.fullmatch(version) \
                and isinstance(snapshot, str) and SNAPSHOT_RE.fullmatch(snapshot):
            return {"version": version, "snapshot": snapshot}
    raise Failed("invalid", "the description of the release is not valid")


def order(r):
    return tuple(int(n) for n in r["version"].split(".")), r["snapshot"]


def installed(path=RELEASE):
    try:
        with open(path, encoding="utf-8") as f:
            return release(json.load(f))
    except (OSError, ValueError):
        raise Failed("invalid", f"{path} is missing or damaged") from None


def repository(path=REPOSITORY):
    try:
        with open(path, encoding="utf-8") as f:
            for line in f:
                key, _, value = line.partition("=")
                if key.strip() == "Server" and re.match(r"https?://", value.strip()):
                    return value.strip().rstrip("/")
    except OSError:
        pass
    raise Failed("no-repository", f"no update server is set in {path}")


def fetch(url):
    request = urllib.request.Request(url, headers={"User-Agent": "polaris-update"})
    try:
        with urllib.request.urlopen(request, timeout=20) as reply:
            return json.loads(reply.read(65536))
    except (OSError, ValueError) as e:
        raise Failed("offline", f"the update server cannot be read: {e}") from None


def check(release_path=RELEASE, repository_path=REPOSITORY, get=fetch):
    mine = installed(release_path)
    offered = release(get(repository(repository_path) + "/polaris-release.json"))
    return {**offered, "newer": order(offered) > order(mine)}


class Updater:
    """`run(argv, line=None)` runs a command, passing its output line by line to `line`."""

    def __init__(self, run, report, root="/", get=fetch):
        self.run = run
        self.report = report
        self.root = root
        self.get = get

    def path(self, absolute):
        return os.path.join(self.root, absolute.lstrip("/"))

    def apply(self):
        self.report("check", 0)
        offer = check(self.path(RELEASE), self.path(REPOSITORY), self.get)
        if not offer["newer"]:
            raise Failed("current", "the system is up to date")
        if shutil.disk_usage(self.root).free < NEEDED_FREE:
            raise Failed("space", "less than 3 GB of the disk is free")
        if os.path.exists(self.path("/var/lib/pacman/db.lck")):
            raise Failed("locked", "another installation of packages is running")

        mirrors = self.path(MIRRORLIST)
        with open(mirrors, encoding="utf-8") as f:
            old = f.read()
        self._write(mirrors, f"# PolarisOS {offer['version']}\n"
                             f"Server = {ARCHIVE.format(offer['snapshot'])}\n")
        changing = False
        try:
            self.report("download", 5)
            self.run(["pacman", "-Syy", "--noconfirm"])
            # newer packages may be signed with keys only a newer keyring knows
            self.run(["pacman", "-S", "--noconfirm", "--needed", "archlinux-keyring"])
            self.run(["pacman", "-Su", "--noconfirm", "--downloadonly"])
            total = [0]
            self.run(["pacman", "-Qu"], line=lambda _: total.__setitem__(0, total[0] + 1),
                     may_fail=True)
            done = [0]

            def line(text):
                if re.search(r"\b(upgrading|installing|reinstalling|downgrading) ", text):
                    done[0] += 1
                    self.report("install", 30 + min(65, done[0] * 65 // max(1, total[0])))

            self.report("install", 30)
            changing = True
            self.run(["pacman", "-Su", "--noconfirm"], line=line)
        except Exception:
            if not changing:  # nothing was installed: stay on the old set of packages
                self._write(mirrors, old)
            raise
        self.run(["sync"])
        self.report("done", 100)

    @staticmethod
    def _write(path, text):
        with open(path + ".new", "w", encoding="utf-8") as f:
            f.write(text)
        os.chmod(path + ".new", 0o644)
        os.replace(path + ".new", path)
