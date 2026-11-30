"""Command line interface (see docs/MEDIA.md)."""
import argparse
import getpass
import json
import sys

from .util import MediaError, tr

USAGE = ("polaris-media connect URL | add --type jellyfin|emby|plex --url URL | "
         "login ID [--user NAME] [--token] | plex-link | list | remove ID | refresh | continue | play ID")
SECRET_LIMIT = 4096


class Parser(argparse.ArgumentParser):
    def error(self, message):
        # argparse quotes the arguments: a password typed there must not be echoed.
        raise MediaError("Chybné použití, viz polaris-media --help.",
                         "Wrong usage, see polaris-media --help.")


def parser():
    main_parser = Parser(prog="polaris-media", usage=USAGE, allow_abbrev=False)
    sub = main_parser.add_subparsers(dest="command", required=True, parser_class=Parser)

    def command(name):
        return sub.add_parser(name, allow_abbrev=False)

    connect = command("connect")
    connect.add_argument("url")
    connect.add_argument("--type", choices=("jellyfin", "emby"))
    connect.add_argument("--user")
    connect.add_argument("--name")
    connect.add_argument("--ca-file")
    add = command("add")
    add.add_argument("--type", required=True, choices=("jellyfin", "emby", "plex"))
    add.add_argument("--url", required=True)
    add.add_argument("--name")
    add.add_argument("--ca-file")
    login = command("login")
    login.add_argument("id")
    login.add_argument("--user")
    login.add_argument("--user-id")
    login.add_argument("--token", action="store_true", help="read a token, not a password")
    command("plex-link").add_argument("--json", action="store_true")
    command("list").add_argument("--json", action="store_true")
    command("remove").add_argument("id")
    refresh = command("refresh")
    refresh.add_argument("--quiet", action="store_true")
    refresh.add_argument("--lock-fd", type=int, help=argparse.SUPPRESS)
    cont = command("continue")
    cont.add_argument("--json", action="store_true")
    cont.add_argument("--no-refresh", action="store_true")
    play = command("play")
    play.add_argument("id")
    play.add_argument("--json", action="store_true")
    return main_parser


def read_secret(use_token):
    """The password or token from standard input; never from the command line."""
    if sys.stdin.isatty():
        try:
            value = getpass.getpass("Token: " if use_token else tr("Heslo: ", "Password: "))
        except EOFError:
            raise MediaError("Zadávání bylo přerušeno.", "The input was cancelled.") from None
    else:
        value = sys.stdin.readline(SECRET_LIMIT + 2).rstrip("\r\n")
    if len(value) > SECRET_LIMIT:
        raise MediaError("Zadaný údaj je příliš dlouhý.", "The input is too long.")
    return value.strip() if use_token else value


def emit(value):
    print(json.dumps(value, ensure_ascii=False), flush=True)


def show_continue(args):
    from . import background, feed
    answer, due = feed.build()
    if due and not args.no_refresh:
        answer["refreshing"] = background.start_background()
    else:
        answer["refreshing"] = background.running()
    if args.json:
        emit(answer)
        return
    for item in answer["items"]:
        print(f"{item['id']}\t{item['title']}\t{item['subtitle']}\t"
              f"{round(item['progress'] * 100)} %")
    for server in answer["servers"]:
        if server["error"]:
            print(f"{server['id']}: {server['error']}", file=sys.stderr)


def ask_user():
    if not sys.stdin.isatty():
        raise MediaError("Bez terminálu zadejte uživatele volbou --user.",
                         "Without a terminal, name the user with --user.")
    print(tr("Uživatelské jméno: ", "User name: "), end="", file=sys.stderr, flush=True)
    name = sys.stdin.readline(257).strip()
    if not name:
        raise MediaError("Nebylo zadáno uživatelské jméno.", "No user name was entered.")
    return name


def connect_server(args):
    """Add (or find) the server, sign in with a name and password, fetch the list."""
    from . import accounts, feed, refresh
    server_id = accounts.connect(args.url, args.type, args.name, args.ca_file)
    user = args.user or ask_user()
    password = read_secret(False)
    try:
        accounts.login(server_id, password, False, user)
    except MediaError as e:
        raise e.during("Přihlášení selhalo", "Sign-in failed") from None
    refresh.refresh()
    answer = feed.build()[0]
    state = next((s for s in answer["servers"] if s["id"] == server_id), None)
    if not state or state["state"] != "ok":
        reason = state["error"] if state else ""
        raise MediaError(f"Přihlášení se zdařilo, ale načtení seznamu selhalo: {reason}",
                         f"Signed in, but fetching the list failed: {reason}")
    number = sum(item["server"] == server_id for item in answer["items"])
    print(tr(f"Přihlášeno ({server_id}), rozkoukaných titulů: {number}. "
             "Seznam vypíše polaris-media continue.",
             f"Signed in ({server_id}), titles in progress: {number}. "
             "List them with polaris-media continue."))


def link_plex(args):
    from . import accounts

    def show(code, url, seconds):
        if args.json:
            emit({"event": "code", "code": code, "url": url, "expiresIn": seconds})
        else:
            print(tr(f"Otevřete {url} a zadejte kód {code}.",
                     f"Open {url} and enter the code {code}."), flush=True)

    servers = accounts.plex_link(show)
    if args.json:
        emit({"event": "linked", "servers": servers})
    else:
        for server in servers:
            print(f"{server['id']}\t{server['name']}")


def run(argv):
    args = parser().parse_args(argv)
    # Modules are imported per command so that `continue` starts quickly.
    if args.command == "continue":
        show_continue(args)
    elif args.command == "refresh":
        from . import feed, refresh
        refresh.refresh(args.lock_fd)
        if not args.quiet:
            for server in feed.build()[0]["servers"]:
                print(f"{server['id']}\t{server['state']}\t{server['error']}".rstrip())
    elif args.command == "play":
        from . import play
        result = play.play(args.id)
        if args.json:
            emit(result)
    elif args.command == "connect":
        connect_server(args)
    elif args.command == "plex-link":
        link_plex(args)
    else:
        from . import accounts
        if args.command == "add":
            print(accounts.add(args.type, args.url, args.name, args.ca_file))
        elif args.command == "login":
            accounts.login(args.id, read_secret(args.token), args.token, args.user,
                           args.user_id)
        elif args.command == "remove":
            accounts.remove(args.id)
        else:
            servers = accounts.listing()
            if args.json:
                emit(servers)
            else:
                for s in servers:
                    state = s["user"] if s["signedIn"] else tr("nepřihlášen", "signed out")
                    print(f"{s['id']}\t{s['name']}\t{s['url']}\t{state}".rstrip())


def main(argv=None):
    for stream, errors in ((sys.stdout, "replace"), (sys.stderr, "backslashreplace")):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors=errors)
    try:
        run(sys.argv[1:] if argv is None else argv)
    except MediaError as e:
        print(" ".join(str(e).split()), file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        return 130
    except OSError as e:
        print(tr(f"Soubor nebo systémový prostředek není dostupný ({e.strerror}).",
                 f"A file or system resource is unavailable ({e.strerror})."), file=sys.stderr)
        return 1
    except Exception as e:  # one sentence, never a traceback or data which may hold secrets
        print(tr(f"Neočekávaná chyba ({type(e).__name__}).",
                 f"Unexpected error ({type(e).__name__})."), file=sys.stderr)
        return 1
    return 0
