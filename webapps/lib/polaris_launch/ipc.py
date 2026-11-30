"""Client of the compositor IPC (one JSON object per line over a Unix socket)."""
import json
import os
import socket


def socket_path():
    path = os.environ.get("POLARIS_SOCKET")
    if path:
        return path
    runtime = os.environ.get("XDG_RUNTIME_DIR")
    return os.path.join(runtime, "polaris-compositor.sock") if runtime else None


def request(command, **params):
    """Return the reply, or None if the compositor is unavailable or refuses."""
    path = socket_path()
    if not path:
        return None
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as s:
            s.settimeout(2.0)
            s.connect(path)
            s.sendall((json.dumps({"cmd": command, **params}) + "\n").encode())
            with s.makefile("rb") as f:
                while True:
                    line = f.readline(1 << 20)
                    if not line:
                        return None
                    reply = json.loads(line)
                    if "event" not in reply:
                        return reply if reply.get("ok") is True else None
    except (OSError, ValueError, TypeError, AttributeError):
        return None


def windows():
    """List of window dicts, or None if the compositor cannot be asked."""
    reply = request("list_windows")
    if reply is None or not isinstance(reply.get("windows"), list):
        return None
    return [w for w in reply["windows"] if isinstance(w, dict)]
