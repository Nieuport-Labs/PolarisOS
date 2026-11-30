"""Typing arbitrary Unicode text (phone keyboard).

uinput only sends key *codes*, whose meaning depends on the active keyboard
layout, so it cannot produce "ř" or emoji reliably.  ``wtype`` uses the Wayland
virtual-keyboard protocol with its own keymap and works with any code point.
The text is passed on stdin, never on the command line.
"""
import asyncio
import os
import stat
import unicodedata

MAX_TEXT = 500


class TypingError(Exception):
    pass


def is_safe_text(text) -> bool:
    """Printable text only: no control characters, line separators or surrogates."""
    if not isinstance(text, str) or not 0 < len(text) <= MAX_TEXT:
        return False
    return not any(unicodedata.category(c) in ("Cc", "Cs", "Zl", "Zp") for c in text)


def _is_socket(path) -> bool:
    try:
        return stat.S_ISSOCK(os.stat(path).st_mode)
    except OSError:
        return False


def find_wayland_display(env=None):
    """WAYLAND_DISPLAY from the environment, else the newest socket in the runtime dir."""
    env = os.environ if env is None else env
    runtime = env.get("XDG_RUNTIME_DIR")
    name = env.get("WAYLAND_DISPLAY")
    if name and (not runtime or _is_socket(os.path.join(runtime, name))):
        return name
    if not runtime:
        return None
    try:
        names = [n for n in os.listdir(runtime) if n.startswith("wayland-") and not n.endswith(".lock")]
    except OSError:
        return None
    found = []
    for candidate in names:
        path = os.path.join(runtime, candidate)
        if _is_socket(path):
            found.append((os.stat(path).st_mtime, candidate))
    return max(found)[1] if found else None


class WtypeTyper:
    def __init__(self, binary="wtype", env=None, timeout=10.0):
        self.binary = binary
        self.timeout = timeout
        self._env = env
        self._lock = asyncio.Lock()

    def _environment(self):
        if self._env is not None:
            return self._env
        env = dict(os.environ)
        display = find_wayland_display(env)
        if display is None:
            raise TypingError("no Wayland display found")
        env["WAYLAND_DISPLAY"] = display
        return env

    async def type_text(self, text: str):
        if not is_safe_text(text):
            raise TypingError("text rejected")
        env = self._environment()
        async with self._lock:
            try:
                proc = await asyncio.create_subprocess_exec(
                    self.binary, "-", env=env, stdin=asyncio.subprocess.PIPE,
                    stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.DEVNULL)
            except OSError as exc:
                raise TypingError(f"cannot run wtype: {exc.strerror}") from exc
            try:
                await asyncio.wait_for(proc.communicate(text.encode("utf-8")), self.timeout)
            except asyncio.TimeoutError as exc:
                raise TypingError("wtype timed out") from exc
            finally:
                if proc.returncode is None:
                    proc.kill()
                    await proc.wait()
            if proc.returncode != 0:
                raise TypingError(f"wtype failed with status {proc.returncode}")
