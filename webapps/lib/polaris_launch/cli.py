"""Command line interface (see docs/INTERFACES.md)."""
import argparse
import json
import sys

from . import catalog, engines, launcher, manage, plugins
from .util import LaunchError, tr, valid_id

USAGE = "polaris-launch <id> | list --json | recent --json | add | remove | set-url | install | uninstall | plugin | engine"
COMMANDS = ("list", "recent", "add", "remove", "set-url", "install", "uninstall", "plugin", "engine")


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise LaunchError(tr(f"Chybné použití ({message}).", f"Wrong usage ({message})."))


def find(app_id):
    app = catalog.load().get(app_id) if valid_id(app_id) else None
    if app is None:
        raise LaunchError(tr(f"Neznámá aplikace {app_id!r}.", f"Unknown app {app_id!r}."))
    return app


def run(argv):
    if argv and argv[0] not in COMMANDS and argv[0] not in ("-h", "--help"):
        if len(argv) != 1:
            raise LaunchError(tr(f"Chybné použití ({USAGE}).", f"Wrong usage ({USAGE})."))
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
    for name in ("remove", "uninstall"):
        sub.add_parser(name).add_argument("id")
    installing = sub.add_parser("install")
    installing.add_argument("id")
    installing.add_argument("--progress", action="store_true")
    plugin = sub.add_parser("plugin").add_subparsers(dest="action", required=True,
                                                     parser_class=Parser)
    new = plugin.add_parser("new")
    new.add_argument("id")
    new.add_argument("--name", required=True)
    new.add_argument("--url")
    new.add_argument("--flatpak")
    new.add_argument("--dir", default=".")
    plugin.add_parser("validate").add_argument("path")
    pack = plugin.add_parser("pack")
    pack.add_argument("path")
    pack.add_argument("--output")
    inst = plugin.add_parser("install")
    inst.add_argument("path")
    inst.add_argument("--trust", action="store_true")
    inst.add_argument("--replace", action="store_true")
    engine = sub.add_parser("engine").add_subparsers(dest="action", required=True,
                                                     parser_class=Parser)
    engine.add_parser("status").add_argument("--json", action="store_true")
    for name in ("install", "uninstall"):
        engine.add_parser(name).add_argument("name")
    args = parser.parse_args(argv)

    if args.command == "engine":
        if args.action != "status":
            getattr(engines, args.action)(args.name)
        elif args.json:
            print(json.dumps(engines.status()))
        else:
            for name, state in engines.status().items():
                print(f"{name}\t{state['source'] or '-'}\t{state['version']}")
    elif args.command == "list":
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
    elif args.command == "plugin":
        if args.action == "new":
            print(plugins.new(args.id, args.name, args.url, args.flatpak, args.dir))
        elif args.action == "validate":
            manifest = plugins.validate(args.path)
            print(f"OK: {manifest['id']} {manifest['version']} ({manifest['kind']})")
        elif args.action == "pack":
            print(plugins.pack(args.path, args.output))
        else:
            print(plugins.install(args.path, args.trust, args.replace))
    elif args.command == "add":
        print(manage.add(args.name, args.url, args.color))
    elif args.command == "set-url":
        manage.set_url(find(args.id), args.url)
    elif args.command == "install":
        report = (lambda percent: print(f"progress {percent}", flush=True)) if args.progress else None
        manage.install(find(args.id), report)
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
        print(" ".join(tr(f"Neočekávaná chyba: {e}.", f"Unexpected error: {e}.").split()), file=sys.stderr)
        return 1
    return 0
