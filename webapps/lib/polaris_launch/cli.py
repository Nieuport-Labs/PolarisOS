"""Command line interface (see docs/INTERFACES.md)."""
import argparse
import json
import sys

from . import catalog, launcher, manage
from .util import LaunchError, valid_id

USAGE = "polaris-launch <id> | list --json | recent --json | add | remove | set-url | install | uninstall"
COMMANDS = ("list", "recent", "add", "remove", "set-url", "install", "uninstall")


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise LaunchError(f"Chybné použití ({message}).")


def find(app_id):
    app = catalog.load().get(app_id) if valid_id(app_id) else None
    if app is None:
        raise LaunchError(f"Neznámá aplikace {app_id!r}.")
    return app


def run(argv):
    if argv and argv[0] not in COMMANDS and argv[0] not in ("-h", "--help"):
        if len(argv) != 1:
            raise LaunchError(f"Chybné použití ({USAGE}).")
        launcher.launch(find(argv[0]))
        return
    parser = Parser(prog="polaris-launch", usage=USAGE, allow_abbrev=False)
    sub = parser.add_subparsers(dest="command", required=True, parser_class=Parser)
    for name in ("list", "recent"):
        sub.add_parser(name).add_argument("--json", action="store_true")
    add = sub.add_parser("add")
    add.add_argument("--name", required=True)
    add.add_argument("--url", required=True)
    add.add_argument("--color")
    set_url = sub.add_parser("set-url")
    set_url.add_argument("id")
    set_url.add_argument("--url", required=True)
    for name in ("remove", "install", "uninstall"):
        sub.add_parser(name).add_argument("id")
    args = parser.parse_args(argv)

    if args.command == "list":
        apps = catalog.listing()
        if args.json:
            print(json.dumps(apps, ensure_ascii=False))
        else:
            for a in apps:
                print(f"{a['id']}\t{a['kind']}\t{a['name']}")
    elif args.command == "recent":
        entries = launcher.recent()
        if args.json:
            print(json.dumps(entries))
        else:
            for e in entries:
                print(f"{e['id']}\t{e['lastUsed']}")
    elif args.command == "add":
        print(manage.add(args.name, args.url, args.color))
    elif args.command == "set-url":
        manage.set_url(find(args.id), args.url)
    else:
        getattr(manage, args.command)(find(args.id))


def main(argv=None):
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8", errors="backslashreplace")
    try:
        run(sys.argv[1:] if argv is None else argv)
    except LaunchError as e:
        print(" ".join(str(e).split()), file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        return 130
    except Exception as e:  # one sentence for the shell, never a traceback
        print(" ".join(f"Neočekávaná chyba: {e}.".split()), file=sys.stderr)
        return 1
    return 0
