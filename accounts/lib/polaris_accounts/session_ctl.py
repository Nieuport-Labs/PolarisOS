"""polaris-session-ctl logout|switch: ends the caller's own login session.

greetd runs one session at a time on one terminal, so switching accounts is a
logout: open applications are closed and the account picker appears."""
import argparse
import os
import re
import subprocess
import sys

SESSION_RE = re.compile(r"[A-Za-z0-9]{1,32}")


def main(argv=None, environ=None, runner=subprocess.run):
    parser = argparse.ArgumentParser(prog="polaris-session-ctl")
    parser.add_argument("command", choices=("logout", "switch"))
    parser.parse_args(argv)
    environ = os.environ if environ is None else environ
    session = environ.get("XDG_SESSION_ID", "")
    if not SESSION_RE.fullmatch(session):
        print("Tady neběží žádná přihlášená relace.", file=sys.stderr)
        return 1
    try:
        done = runner(["/usr/bin/loginctl", "terminate-session", session], check=False)
    except OSError:
        done = None
    if done is None or done.returncode != 0:
        print("Odhlášení se nepodařilo.", file=sys.stderr)
        return 1
    return 0
