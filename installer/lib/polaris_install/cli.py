"""polaris-install: disks, start, status (anybody) and run (root, from the unit)."""
import argparse
import fcntl
import json
import os
import re
import subprocess
import sys
import time

from . import disks, install

STATE = "/run/polaris-install"
STATUS = f"{STATE}/status.json"
ID_RE = re.compile(r"[a-z0-9]{1,32}-[0-9]{1,20}")


class CommandError(Exception):
    pass


def run(argv, input=None, progress=None):
    """Output of the command; its last line of errors when it fails."""
    print("+ " + " ".join(argv), file=sys.stderr, flush=True)
    if progress is None:
        done = subprocess.run(argv, input=input, capture_output=True, text=True,
                              errors="replace")
        output, errors, code = done.stdout, done.stderr, done.returncode
    else:
        child = subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                 stderr=subprocess.STDOUT, text=True, errors="replace")
        tail = []
        for line in child.stdout:
            if line.strip().isdigit():
                progress(min(int(line), 100))
            elif line.strip():
                tail = [*tail[-20:], line]
        output, errors, code = "", "".join(tail), child.wait()
    if code != 0:
        print(errors, file=sys.stderr, flush=True)
        lines = [line.strip() for line in errors.splitlines() if line.strip()]
        raise CommandError(f"{argv[0]}: {lines[-1] if lines else f'exit code {code}'}")
    return output


def live():
    return os.path.isdir("/run/archiso")


def write_status(value, path=STATUS):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(value, f)
    os.chmod(tmp, 0o644)
    os.replace(tmp, path)


def read_status(path=STATUS):
    try:
        with open(path, encoding="utf-8") as f:
            value = json.load(f)
    except (OSError, ValueError):
        return {"state": "idle"}
    return value if isinstance(value, dict) else {"state": "idle"}


def perform(disk_id, runner=run, state=STATE):
    """The whole installation, reporting into the status file."""
    os.makedirs(state, mode=0o755, exist_ok=True)
    os.chmod(state, 0o755)
    status = os.path.join(state, "status.json")
    with open(os.path.join(state, "lock"), "w") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            print("an installation is already running", file=sys.stderr)
            return 1
        now = {"state": "running", "run": time.time_ns(), "disk": disk_id,
               "step": "prepare", "percent": 0, "error": "", "message": ""}

        def report(step, percent):
            now.update(step=step, percent=percent, state="done" if step == "done" else "running")
            write_status(now, status)

        try:
            install.Installer(runner, report).install(disk_id)
        except Exception as e:  # noqa: BLE001 - everything ends in the status file
            now.update(state="failed", error=getattr(e, "code", "command"), message=str(e))
            write_status(now, status)
            print(f"installation failed: {e}", file=sys.stderr)
            return 1
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(prog="polaris-install", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    listing = commands.add_parser("disks", help="the disks of this computer")
    listing.add_argument("--json", action="store_true")
    commands.add_parser("status", help="how far the installation is")
    for name, text in (("start", "ask the system service to install"),
                       ("run", "install now (root); ERASES the disk")):
        commands.add_parser(name, help=text).add_argument("disk", help="id from 'disks'")
    args = parser.parse_args(argv)

    if args.command == "status":
        print(json.dumps(read_status()))
        return 0
    if args.command == "disks":
        result = {"live": live(), "disks": [], "error": ""}
        if result["live"]:
            try:
                result["disks"] = disks.listing(run)
            except (disks.Refused, CommandError, OSError, ValueError) as e:
                result["error"] = getattr(e, "code", "command")
        print(json.dumps(result))
        return 0
    if not ID_RE.fullmatch(args.disk):
        print("not a disk id", file=sys.stderr)
        return 2
    if not live():
        print("only the live system can install", file=sys.stderr)
        return 1
    if args.command == "start":
        try:
            disks.choose(run, args.disk)
            run(["systemctl", "start", "--no-block", "--no-ask-password",
                 f"polaris-install@{args.disk}.service"])
        except (disks.Refused, CommandError) as e:
            print(e, file=sys.stderr)
            return 1
        return 0
    if os.geteuid() != 0:
        print("run needs root", file=sys.stderr)
        return 1
    return perform(args.disk)
