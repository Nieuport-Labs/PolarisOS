"""polaris-greet: logs an account in through the greetd IPC protocol.

Messages are JSON preceded by a 32-bit length in native byte order. The PIN comes
from standard input and is sent only in answer to a single secret prompt."""
import argparse
import json
import os
import resource
import socket
import struct
import sys

from . import client, sessions, validate
from .errors import Failure, reply

MAX_MESSAGE = 64 * 1024
MAX_PROMPTS = 8


class Greetd:
    def __init__(self, path, timeout):
        self.socket = socket.socket(socket.AF_UNIX)
        self.socket.settimeout(timeout)
        try:
            self.socket.connect(path)
        except (OSError, TypeError, ValueError):
            self.socket.close()
            raise Failure("greetd") from None

    def _read(self, size):
        data = bytearray()
        while len(data) < size:
            chunk = self.socket.recv(size - len(data))
            if not chunk:
                raise Failure("protocol")
            data += chunk
        return bytes(data)

    def request(self, **message):
        data = json.dumps(message).encode()
        try:
            self.socket.sendall(struct.pack("=I", len(data)) + data)
            size = struct.unpack("=I", self._read(4))[0]
            if not 0 < size <= MAX_MESSAGE:
                raise Failure("protocol")
            answer = json.loads(self._read(size))
        except OSError:
            raise Failure("greetd") from None
        except (ValueError, RecursionError):
            raise Failure("protocol") from None
        if not isinstance(answer, dict) or answer.get("type") not in (
                "success", "error", "auth_message"):
            raise Failure("protocol")
        return answer

    def close(self):
        self.socket.close()


def _ask(accounts, **request):
    answer = accounts(request)
    if not answer.get("ok"):
        raise Failure(answer.get("error", "unavailable"),
                      **({"retry_after": answer["retry_after"]}
                         if "retry_after" in answer else {}))
    return answer


def _authenticate(greetd, user, pin):
    """Drives the conversation until greetd accepts. pin is None without a PIN."""
    answer = greetd.request(type="create_session", username=user)
    asked = False
    for _ in range(MAX_PROMPTS):
        if answer["type"] == "success":
            if pin is not None and not asked:
                raise Failure("protocol")  # a PIN account opened without its PIN
            return
        if answer["type"] == "error":
            raise Failure("bad_pin" if answer.get("error_type") == "auth_error"
                          else "greetd")
        kind = answer.get("auth_message_type")
        if kind == "secret" and pin is not None and not asked:
            asked = True
            answer = greetd.request(type="post_auth_message_response", response=pin)
        elif kind in ("info", "error"):
            answer = greetd.request(type="post_auth_message_response")
        else:
            raise Failure("protocol")
    raise Failure("protocol")


def login(user, pin, session, socket_path, accounts=client.call, timeout=60):
    """Returns {"ok": true, "id", "session"} or an error reply. After success the
    greeter must exit; greetd then starts the session."""
    try:
        info = _ask(accounts, op="login_info", id=user)
        if info["locked_for"]:
            raise Failure("locked", retry_after=info["locked_for"])
        if not info["has_pin"]:
            pin = None
        elif not pin:
            raise Failure("pin_required")
        elif not validate.PIN_RE.fullmatch(pin):
            raise Failure("bad_pin_format")

        available = {s["id"]: s for s in _ask(accounts, op="sessions")["sessions"]
                     if s["supported"]}
        chosen = session if session is not None else info["session"]
        if chosen not in available:
            if session is not None or sessions.DEFAULT not in available:
                raise Failure("bad_session")
            chosen = sessions.DEFAULT

        greetd = Greetd(socket_path, timeout)
        try:
            try:
                _authenticate(greetd, user, pin)
                # Remember the choice now: greetd waits for us to exit afterwards.
                accounts({"op": "set_session", "id": user, "session": chosen})
                started = greetd.request(
                    type="start_session", cmd=["polaris-session-run", chosen],
                    env=[f"{k}={v}" for k, v in
                         sessions.environment(available[chosen]).items()])
                if started["type"] != "success":
                    raise Failure("greetd")
            except Failure:
                try:
                    greetd.request(type="cancel_session")
                except Failure:
                    pass
                raise
        finally:
            greetd.close()
    except Failure as failure:
        if failure.code == "bad_pin":
            after = accounts({"op": "login_info", "id": user})
            if after.get("locked_for"):
                return reply("locked", retry_after=after["locked_for"])
            return reply("bad_pin", **({"attempts_left": after["attempts_left"]}
                                       if "attempts_left" in after else {}))
        return reply(failure.code, **failure.extra)
    except (KeyError, TypeError):
        return reply("protocol")
    return {"ok": True, "id": user, "session": chosen}


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        # argparse would echo stray arguments, which could be a mistyped PIN.
        self.print_usage(sys.stderr)
        self.exit(2, "polaris-greet: neplatné argumenty (PIN patří na standardní vstup)\n")


def main(argv=None):
    parser = _Parser(prog="polaris-greet",
                     description="Přihlášení přes greetd. PIN se čte ze standardního vstupu.")
    commands = parser.add_subparsers(dest="command", required=True, parser_class=_Parser)
    command = commands.add_parser("login")
    command.add_argument("user")
    command.add_argument("--session")
    arguments = parser.parse_args(argv)
    try:
        resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    except (OSError, ValueError):
        pass
    path = os.environ.get("GREETD_SOCK")
    if not path:
        result = reply("greetd")
    else:
        pin = sys.stdin.readline(64).rstrip("\n")
        result = login(arguments.user, pin, arguments.session, path, client.call)
    print(json.dumps(result, ensure_ascii=False))
    return 0 if result["ok"] else 1
