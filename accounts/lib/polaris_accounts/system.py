"""The Linux user database and the shadow tools. Argument arrays only, no shell,
fixed paths, fixed environment. Command output is never passed to clients."""
import grp
import os
import pwd
import re
import subprocess
from collections import namedtuple

UserInfo = namedtuple("UserInfo", "name uid gid home")
USERNAME_RE = re.compile(r"[a-z][a-z0-9_-]{0,31}")


class SystemError_(Exception):
    pass


def _info(entry):
    return UserInfo(entry.pw_name, entry.pw_uid, entry.pw_gid, entry.pw_dir)


class RealSystem:
    def __init__(self, runner=subprocess.run):
        self.runner = runner

    def lookup_user(self, name):
        try:
            return _info(pwd.getpwnam(name))
        except (KeyError, ValueError, UnicodeError):
            return None

    def user_by_uid(self, uid):
        try:
            return _info(pwd.getpwuid(uid))
        except (KeyError, OverflowError):
            return None

    def name_taken(self, name):
        try:
            grp.getgrnam(name)
            return True
        except KeyError:
            return self.lookup_user(name) is not None

    def group_members(self, group):
        """Supplementary members, read from the group database right now (not from
        the credentials of a running process)."""
        try:
            return set(grp.getgrnam(group).gr_mem)
        except KeyError:
            return set()

    def _run(self, tool, *arguments):
        name = arguments[-2] if tool == "gpasswd" else arguments[-1]
        if not USERNAME_RE.fullmatch(name):
            raise SystemError_("refusing unusual user name")
        try:
            done = self.runner(
                [f"/usr/bin/{tool}", *arguments], env={"PATH": "/usr/bin", "LC_ALL": "C"},
                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL, timeout=120, check=False)
        except (OSError, subprocess.SubprocessError):
            raise SystemError_(f"{tool} did not run") from None
        if done.returncode != 0:
            raise SystemError_(f"{tool} exit code {done.returncode}")

    def add_user(self, name, groups, uid_min):
        """New user with a locked password ("!"): su, sudo, ssh and console login
        cannot use it. The only way in is the polaris-login PAM service."""
        self._run("useradd", "--create-home", "--user-group", "--shell", "/usr/bin/bash",
                  "--key", f"UID_MIN={uid_min}", "--groups", ",".join(groups), "--", name)

    def delete_user(self, name, remove_home):
        # Without --force: userdel refuses while the user still has processes.
        self._run("userdel", *(["--remove"] if remove_home else []), "--", name)

    def set_group(self, name, group, member):
        self._run("gpasswd", "--add" if member else "--delete", name, group)

    def is_active(self, uid):
        """Whether any process runs under this uid."""
        for entry in os.listdir("/proc"):
            if not entry.isdigit():
                continue
            try:
                with open(f"/proc/{entry}/status", "rb") as f:
                    for line in f:
                        if line.startswith(b"Uid:"):
                            if str(uid).encode() in line.split()[1:]:
                                return True
                            break
            except OSError:
                continue
        return False
