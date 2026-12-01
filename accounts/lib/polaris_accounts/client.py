"""Unprivileged client of the account service."""
import json
import os
import socket

from .errors import reply
from .paths import SOCKET

MAX_REPLY = 1 << 20


def call(request, path=None, timeout=150.0):
    """Sends one request. Always returns a reply dictionary, never raises."""
    path = path or os.environ.get("POLARIS_ACCOUNTS_SOCKET") or SOCKET
    try:
        payload = json.dumps(request).encode() + b"\n"
        with socket.socket(socket.AF_UNIX) as s:
            s.settimeout(timeout)
            s.connect(path)
            try:
                s.sendall(payload)
            except BrokenPipeError:
                pass  # the service may have refused early: read why
            data = bytearray()
            while not data.endswith(b"\n") and len(data) <= MAX_REPLY:
                chunk = s.recv(65536)
                if not chunk:
                    break
                data += chunk
        answer = json.loads(data)
        if not isinstance(answer, dict) or not isinstance(answer.get("ok"), bool):
            raise ValueError
        return answer
    except (OSError, ValueError, TypeError, RecursionError):
        return reply("unavailable")
