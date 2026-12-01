"""Generates /run/polaris/greetd.toml before greetd starts (once per boot).

The only variable parts are the autologin account and its session, both checked
against a strict pattern and the real account list. Any doubt means no autologin."""
import logging
import os
import sys

from . import sessions, store
from .paths import GREETD_CONFIG, Paths
from .service import Service

BASE = """\
# Vytvořeno programem polaris-greetd-config při startu. Needitovat.
[terminal]
vt = 1

[general]
# PAM služba pro přihlášení z obrazovky účtů
service = "polaris-login"

[default_session]
command = "/usr/bin/polaris-greeter-session"
user = "greeter"
service = "greetd"
"""


def render(service):
    text = BASE
    try:
        ident = service.autologin()
        if ident:
            chosen = service._session_of(service.managed(ident))
            if not sessions.ID_RE.fullmatch(chosen):
                chosen = sessions.DEFAULT
            # greetd 0.10 opens this session with the [general] service too, without
            # authenticating: polaris-login has to allow pam_setcred alone.
            text += (f'\n[initial_session]\nuser = "{ident}"\n'
                     f'command = "/usr/bin/polaris-session-run {chosen}"\n')
    except Exception as error:  # the login screen must come up whatever happens
        logging.getLogger("polaris.accounts").error(
            "autologin skipped: %s", type(error).__name__)
    return text


def write(service, path):
    os.makedirs(os.path.dirname(path), mode=0o755, exist_ok=True)
    store.write_atomic(path, render(service).encode(), 0o644)


def main():
    from .system import RealSystem
    try:
        write(Service(Paths(), RealSystem()), GREETD_CONFIG)
    except Exception as error:
        print(f"polaris-greetd-config: {type(error).__name__}, bez automatického přihlášení",
              file=sys.stderr)
        os.makedirs(os.path.dirname(GREETD_CONFIG), mode=0o755, exist_ok=True)
        store.write_atomic(GREETD_CONFIG, BASE.encode(), 0o644)
    return 0
