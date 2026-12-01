"""File locations. Root-run programs always use the defaults: nothing here reads
the environment. Tests build their own Paths."""
import os
from dataclasses import dataclass

SOCKET = "/run/polaris/accounts.sock"
GREETD_CONFIG = "/run/polaris/greetd.toml"


@dataclass(frozen=True)
class Paths:
    state: str = "/var/lib/polaris"
    home_base: str = "/home"
    wayland_dirs: tuple = ("/usr/local/share/wayland-sessions",
                           "/usr/share/wayland-sessions")
    x_dirs: tuple = ("/usr/local/share/xsessions", "/usr/share/xsessions")

    def _in_state(self, name):
        return os.path.join(self.state, name)

    accounts = property(lambda self: self._in_state("accounts"))
    auth = property(lambda self: self._in_state("auth"))
    avatars = property(lambda self: self._in_state("avatars"))
    surround = property(lambda self: self._in_state("surround"))
    device = property(lambda self: self._in_state("device.json"))
    login = property(lambda self: self._in_state("login.json"))
    uids = property(lambda self: self._in_state("uids.json"))
    initialized = property(lambda self: self._in_state("initialized"))
    removed_homes = property(
        lambda self: os.path.join(self.home_base, ".polaris-removed"))
