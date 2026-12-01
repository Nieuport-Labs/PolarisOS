"""polaris-update: status, check, start, apps (anybody) and apply (root, from the unit)."""
import argparse
import fcntl
import json
import os
import shutil
import subprocess
import sys
import time

from . import core

STATE = "/run/polaris-update"


class CommandError(Exception):
    pass


def run(argv, line=None, may_fail=False):
    print("+ " + " ".join(argv), file=sys.stderr, flush=True)
    child = subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                             stderr=subprocess.STDOUT, text=True, errors="replace",
                             env={**os.environ, "LC_ALL": "C.UTF-8"})
    tail = []
    for text in child.stdout:
        print(text, end="", file=sys.stderr, flush=True)
        if text.strip():
            tail = [*tail[-20:], text.strip()]
            if line:
                line(text)
    code = child.wait()
    if code != 0 and not may_fail:
        errors = [t for t in tail if t.startswith("error:")]
        raise CommandError(f"{argv[0]}: {(errors or tail or [f'exit code {code}'])[-1]}")
    return code


def live():
    return os.path.isdir("/run/archiso")


def read_status(state=STATE):
    try:
        with open(os.path.join(state, "status.json"), encoding="utf-8") as f:
            value = json.load(f)
    except (OSError, ValueError):
        return {"state": "idle"}
    return value if isinstance(value, dict) else {"state": "idle"}


def perform(updater_factory=core.Updater, runner=run, state=STATE):
    os.makedirs(state, mode=0o755, exist_ok=True)
    os.chmod(state, 0o755)
    status = os.path.join(state, "status.json")
    with open(os.path.join(state, "lock"), "w") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            print("an update is already running", file=sys.stderr)
            return 1
        now = {"state": "running", "run": time.time_ns(), "step": "check", "percent": 0,
               "error": "", "message": ""}

        def write():
            with open(status + ".tmp", "w", encoding="utf-8") as f:
                json.dump(now, f)
            os.chmod(status + ".tmp", 0o644)
            os.replace(status + ".tmp", status)

        def report(step, percent):
            now.update(step=step, percent=percent, state="done" if step == "done" else "running")
            write()

        try:
            updater_factory(runner, report).apply()
        except Exception as e:  # noqa: BLE001 - everything ends in the status file
            now.update(state="failed", error=getattr(e, "code", "command"), message=str(e))
            write()
            print(f"update failed: {e}", file=sys.stderr)
            return 1
    return 0


def update_apps(runner=run):
    """The signed in user's own applications; needs no rights."""
    commands = []
    if shutil.which("flatpak"):
        commands.append(["flatpak", "update", "--user", "--noninteractive", "-y"])
    own_brave = os.path.join(os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share"),
                             "polaris", "browsers", "brave", "brave")
    if os.path.isfile(own_brave):
        commands.append(["polaris-launch", "engine", "install", "brave"])
    for argv in commands:
        runner(argv)


def main(argv=None):
    parser = argparse.ArgumentParser(prog="polaris-update", description=__doc__)
    parser.add_argument("command", choices=("status", "check", "start", "apps", "apply"))
    command = parser.parse_args(argv).command

    if command == "status":
        value = read_status()
        try:
            mine = core.installed()
        except core.Failed:
            mine = {"version": "", "snapshot": ""}
        print(json.dumps({**value, "installed": not live() and mine["version"] != "",
                          "version": mine["version"]}))
        return 0
    try:
        if command == "apps":
            update_apps()
            return 0
        if live():
            print("the live system is updated by a new image", file=sys.stderr)
            return 1
        if command == "check":
            print(json.dumps(core.check()))
        elif command == "start":
            run(["systemctl", "start", "--no-block", "--no-ask-password",
                 "polaris-update.service"])
        elif os.geteuid() != 0:
            print("apply needs root", file=sys.stderr)
            return 1
        else:
            return perform()
    except (core.Failed, CommandError, OSError) as e:
        print(e, file=sys.stderr)
        return 1
    return 0
