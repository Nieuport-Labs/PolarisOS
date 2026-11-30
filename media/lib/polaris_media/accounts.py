"""Adding, signing in and removing servers."""
import ssl

from . import mediabrowser, plex, store
from .util import TOKEN_RE, MediaError, clean_url, text, write_atomic


def backend(server):
    return plex if server["type"] == "plex" else mediabrowser


def _read_certificate(path):
    try:
        with open(path, "rb") as f:
            data = f.read(256 * 1024)
        ssl.create_default_context().load_verify_locations(cadata=data.decode("ascii"))
    except (OSError, ValueError):  # ssl.SSLError is an OSError
        raise MediaError("Soubor s certifikátem nelze načíst (očekává se formát PEM).",
                         "The certificate file cannot be read (PEM is expected).") from None
    return data


def _bad_address():
    return MediaError(
        "Adresa serveru musí být http(s)://server[:port] bez jména, hesla a parametrů.",
        "The server address must be http(s)://server[:port] without credentials "
        "or parameters.")


def add(kind, url, name=None, certificate=None):
    base = clean_url(url)
    if not base:
        raise _bad_address()
    pem = _read_certificate(certificate) if certificate else None
    store.client_id()  # fails early if the configuration is damaged
    with store.locked("add"):
        data = store.load(strict=True)
        server_id = store.new_id(data, kind)
        server = {"id": server_id, "type": kind, "url": base, "ca": bool(pem)}
        if pem:
            write_atomic(store.ca_path(server_id), pem)
        try:
            info = backend(server).probe(server)
            if any(s["type"] == kind and s["url"] == server["url"] for s in data["servers"]):
                raise MediaError("Tento server už je přidaný.", "This server is already added.")
            server.update(info, name=text(name, 80) or info["name"] or kind.title(),
                          generation=store.new_generation())
            with store.editing() as current:
                server["id"] = server_id
                current["servers"].append(server)
        except BaseException:
            store.ca_path(server_id).unlink(missing_ok=True)
            raise
    return server_id


def detect(url, certificate=None):
    """"emby" or "jellyfin", asked without any credentials."""
    base = clean_url(url)
    if not base:
        raise _bad_address()
    if certificate:
        _read_certificate(certificate)
    for kind in ("emby", "jellyfin"):
        trial = {"id": f"{kind}-0", "type": kind, "url": base}
        try:
            mediabrowser.probe(trial, ca_file=certificate)
            return kind
        except MediaError as e:
            # "Not that kind here" is worth a second question; a dead server is not.
            if e.code in ("offline", "tls", "redirect") or kind == "jellyfin":
                raise


def connect(url, kind=None, name=None, certificate=None):
    """The id of the server at `url`: the configured one, or a newly added one."""
    try:
        kind = kind or detect(url, certificate)
        base = clean_url(url)
        for server in store.load(strict=True)["servers"]:
            if server["type"] == kind and server["url"] in (base, _upgraded(base)):
                return server["id"]
        return add(kind, url, name, certificate)
    except MediaError as e:
        raise e.during("Připojení k serveru selhalo",
                       "Connecting to the server failed") from None


def _upgraded(url):
    return "https:" + url[5:] if url and url.startswith("http:") else url


def _signed_in(server_id, changes):
    with store.editing() as data:
        server = store.find(data, server_id)
        if server is None:
            raise MediaError("Takový server není nastavený.", "No such server is configured.")
        server.update(changes, generation=store.new_generation())
        store.forget_unused_account(data)
        store.drop_cache(server_id)  # it may be somebody else's list


def login(server_id, secret, use_token, user=None, user_id=None):
    server = store.get(server_id)
    handler = backend(server)
    # Never hand a credential to whoever happens to answer at an old address.
    # The probe also learns that the server has moved to https before we send it.
    if handler.probe(server)["serverId"] != server.get("serverId"):
        raise MediaError.of("identity")
    if use_token:
        if not TOKEN_RE.fullmatch(secret):
            raise MediaError("Token je prázdný nebo obsahuje nepovolené znaky.",
                             "The token is empty or contains forbidden characters.")
        account = handler.login_token(server, secret, user, user_id)
    elif server["type"] == "plex":
        raise MediaError("Plex se přihlašuje příkazem polaris-media plex-link (nebo --token).",
                         "Sign in to Plex with polaris-media plex-link (or --token).")
    else:
        if not user:
            raise MediaError("Zadejte uživatele volbou --user.", "Name the user with --user.")
        account = handler.login_password(server, user, secret)
    _signed_in(server_id, {**account, "url": server["url"], "plexLinked": False})


def plex_link(show_code):
    """Sign in with a code and add (or update) every server of the account."""
    store.client_id()
    account_token = plex.link(show_code)
    found = plex.resources(account_token)
    if not found:
        raise MediaError("V účtu Plex nebyl nalezen žádný server.",
                         "No server was found in the Plex account.")
    for entry in found:
        trial = {"id": "plex-0", "type": "plex", "serverId": entry["serverId"]}
        entry["url"] = plex.choose_url(trial, entry["urls"]) or entry["urls"][0]
    linked = []
    with store.locked("add"), store.editing() as data:
        data["plexAccount"] = {"token": account_token}
        for entry in found:
            server = next((s for s in data["servers"] if s["type"] == "plex"
                           and s.get("serverId") == entry["serverId"]), None)
            if server is None:
                server = {"id": store.new_id(data, "plex"), "type": "plex",
                          "name": entry["name"], "ca": False, "version": ""}
                data["servers"].append(server)
            server.update(serverId=entry["serverId"], url=entry["url"], token=entry["token"],
                          tokenSource="link", userId="", user="", plexLinked=True,
                          generation=store.new_generation())
            store.drop_cache(server["id"])
            linked.append({"id": server["id"], "name": server["name"]})
    return linked


def rediscover(server):
    """A linked Plex server moved (new IP, new plex.direct name): find it again."""
    account = store.load().get("plexAccount")
    if not server.get("plexLinked") or not isinstance(account, dict) \
            or not TOKEN_RE.fullmatch(str(account.get("token"))):
        return None
    try:
        entry = next((e for e in plex.resources(account["token"])
                      if e["serverId"] == server.get("serverId")), None)
    except MediaError:
        return None
    if not entry:
        return None
    changes = {"token": entry["token"]}
    url = plex.choose_url(server, entry["urls"])
    if not url:
        return None
    changes["url"] = url
    if all(server.get(k) == v for k, v in changes.items()):
        return None
    with store.editing() as data:
        current = store.find(data, server["id"])
        if not current or current.get("generation") != server.get("generation"):
            return None
        current.update(changes)
    return {**server, **changes}


def remove(server_id):
    server = store.get(server_id)
    if store.signed_in(server) and server["type"] != "plex":
        try:
            if backend(server).probe(dict(server))["serverId"] == server.get("serverId"):
                backend(server).logout(server)
        except MediaError:
            pass  # the token is forgotten here either way
    store.remove(server_id)


def listing():
    return [{"id": s["id"], "type": s["type"], "name": str(s.get("name", "")), "url": s["url"],
             "user": str(s.get("user", "")), "signedIn": store.signed_in(s),
             "secure": s["url"].startswith("https:")} for s in store.load()["servers"]]

