"""polaris-session-run <id>: runs a session's Exec line (no shell), as the user.
Falls back to PolarisOS, so a removed or broken session does not lock anyone out."""
import os
import sys

from . import sessions
from .paths import Paths


def run(ident, paths, execute=os.execvpe, environ=None):
    environ = os.environ if environ is None else environ
    available = {s["id"]: s for s in sessions.load(paths) if s["supported"]}
    for candidate in dict.fromkeys((ident, sessions.DEFAULT)):
        session = available.get(candidate)
        if not session:
            continue
        environment = dict(environ)
        environment.pop("XDG_CURRENT_DESKTOP", None)
        environment.update(sessions.environment(session), DESKTOP_SESSION=candidate)
        try:
            execute(session["argv"][0], session["argv"], environment)
            return
        except OSError:
            print(f"polaris-session-run: prostředí {candidate} nelze spustit",
                  file=sys.stderr)
    sys.exit("polaris-session-run: není co spustit")


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    run(argv[0] if len(argv) == 1 else sessions.DEFAULT, Paths())
    return 0
