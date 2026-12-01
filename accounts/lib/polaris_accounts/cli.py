"""polaris-accounts: the account service from the command line (and for the shell).

Requests with a PIN go in through standard input ("request"), never as arguments."""
import argparse
import json
import sys

from . import client
from .errors import reply

QUICK = {"list": "list", "sessions": "sessions", "device": "device_get"}
MAX_INPUT = 6 * 1024 * 1024


def main(argv=None):
    parser = argparse.ArgumentParser(prog="polaris-accounts")
    parser.add_argument("command", choices=(*QUICK, "request"),
                        help="request: JSON požadavek ze standardního vstupu")
    parser.add_argument("--socket")
    arguments = parser.parse_args(argv)
    if arguments.command in QUICK:
        request = {"op": QUICK[arguments.command]}
    else:
        try:
            request = json.loads(sys.stdin.read(MAX_INPUT))
        except (ValueError, RecursionError):
            request = None
    if not isinstance(request, dict):
        answer = reply("bad_request")
    elif arguments.socket:
        answer = client.call(request, arguments.socket)
    else:
        answer = client.call(request)
    print(json.dumps(answer, ensure_ascii=False))
    return 0 if answer["ok"] else 1
