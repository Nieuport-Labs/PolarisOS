#!/usr/bin/env python3
"""Development stand-in for the account service and for greetd.

It runs the REAL service code of accounts/ against an in-memory user database, so
roles, PIN rules and the brute-force pause behave as on the device. The shell talks
to it through the real polaris-accounts and polaris-greet programs:

    fake-accounts.py DIR [--seed family|empty] [--as greeter|root|ID]
    export POLARIS_ACCOUNTS=.../accounts/bin/polaris-accounts
    export POLARIS_GREET=.../accounts/bin/polaris-greet
    export POLARIS_ACCOUNTS_SOCKET=DIR/accounts.sock GREETD_SOCK=DIR/greetd.sock
    export POLARIS_DEVICE_CONFIG=DIR/state/device.json

Seeded accounts: Jirka (administrator, PIN 1234), Anna (PIN 5678), Host (no PIN),
Děti (child, no PIN). Started sessions are written to DIR/greetd.log. DIR/as, when
present, names the caller and overrides --as. Prints "ready" when listening.
"""
import argparse
import json
import os
import socket
import struct
import sys
import threading

ROOT = os.path.join(os.path.dirname(os.path.realpath(__file__)), "..", "..", "accounts")
sys.dont_write_bytecode = True
sys.path[:0] = [os.path.join(ROOT, "lib"), os.path.join(ROOT, "tests")]

from fakes import GREETER_UID, FakeSystem, write_session  # noqa: E402
from polaris_accounts import pam, server  # noqa: E402
from polaris_accounts.paths import Paths  # noqa: E402
from polaris_accounts.service import Service  # noqa: E402

parser = argparse.ArgumentParser()
parser.add_argument("directory")
parser.add_argument("--seed", choices=("family", "empty"), default="family")
parser.add_argument("--as", dest="caller", default="greeter")
args = parser.parse_args()
base = os.path.abspath(args.directory)
home = os.path.join(base, "home")
os.makedirs(home, exist_ok=True)
paths = Paths(state=os.path.join(base, "state"), home_base=home,
              wayland_dirs=(os.path.join(base, "wayland-sessions"),),
              x_dirs=(os.path.join(base, "xsessions"),))
write_session(paths.wayland_dirs[0], "polaris",
              "Name=PolarisOS\nComment=TV rozhraní s ořezem obrazu\nExec=sh\nDesktopNames=Polaris\n")
write_session(paths.wayland_dirs[0], "plasma", "Name=Plasma (Wayland)\nComment=Klasická plocha\nExec=sh\n")
write_session(paths.x_dirs[0], "openbox", "Name=Openbox\nExec=sh\n")
system = FakeSystem(home)
service = Service(paths, system)

if args.seed == "family":
    def must(**request):
        answer = service.handle(0, request)
        assert answer["ok"], answer

    must(op="create_first_admin", name="Jirka", pin="1234", color="#2f6fed")
    must(op="create", name="Anna", pin="5678", color="#b0457a")
    must(op="create", name="Host", color="#b46a1f")
    must(op="create", name="Děti", child=True, color="#2c8a63")


def caller_uid(_connection=None):
    name = args.caller
    try:
        with open(os.path.join(base, "as")) as f:
            name = f.read().strip() or name
    except OSError:
        pass
    if name == "greeter":
        return GREETER_UID
    if name == "root":
        return 0
    return system.users[name].uid


server.peer_uid = caller_uid


def greetd_conversation(connection):
    user = None
    authenticated = False

    def receive(size):
        data = b""
        while len(data) < size:
            chunk = connection.recv(size - len(data))
            if not chunk:
                raise ConnectionError
            data += chunk
        return data

    def reply(**message):
        data = json.dumps(message).encode()
        connection.sendall(struct.pack("=I", len(data)) + data)

    def log(line):
        with open(os.path.join(base, "greetd.log"), "a", encoding="utf-8") as f:
            f.write(line + "\n")

    try:
        while True:
            request = json.loads(receive(struct.unpack("=I", receive(4))[0]))
            kind = request.get("type")
            if kind == "create_session":
                user = request["username"]
                record = service.managed(user)
                if record and record["pin"] is not None:
                    reply(type="auth_message", auth_message_type="secret", auth_message="PIN:")
                elif record:
                    authenticated = True
                    reply(type="success")
                else:
                    reply(type="error", error_type="auth_error", description="unknown")
            elif kind == "post_auth_message_response":
                # the same check pam_exec runs, including the pause after wrong guesses
                environment = {"PAM_SERVICE": pam.SERVICE, "PAM_TYPE": "auth", "PAM_USER": user}
                token = (request.get("response") or "").encode()
                if pam.check("pin", environment, token, service):
                    authenticated = True
                    reply(type="success")
                else:
                    reply(type="error", error_type="auth_error", description="denied")
            elif kind == "start_session" and authenticated:
                log(f"start {user} {' '.join(request.get('cmd', []))}")
                reply(type="success")
            elif kind == "cancel_session":
                reply(type="success")
            else:
                reply(type="error", error_type="error", description="unexpected")
    except (ConnectionError, OSError, ValueError, KeyError):
        pass
    finally:
        connection.close()


def listen(path):
    if os.path.exists(path):
        os.unlink(path)
    s = socket.socket(socket.AF_UNIX)
    s.bind(path)
    s.listen()
    return s


greetd = listen(os.path.join(base, "greetd.sock"))


def greetd_accept():
    while True:
        connection, _ = greetd.accept()
        threading.Thread(target=greetd_conversation, args=(connection,), daemon=True).start()


threading.Thread(target=greetd_accept, daemon=True).start()
address = os.path.join(base, "accounts.sock")
if os.path.exists(address):
    os.unlink(address)
accounts = server.Server(address, service, 10.0, True)
print("ready", flush=True)
accounts.serve_forever()
