"""add / login / list / remove, secrets and error sentences."""
import json
import stat

import pytest

from conftest import every_file, set_language
from fake_servers import MediaBrowser, Plex, PlexTV


def secrets_absent(result, *secrets):
    for secret in secrets:
        assert secret not in result.out and secret not in result.err


def private_file(env):
    return env / "config" / "polaris" / "media.json"


@pytest.mark.parametrize("kind", ["jellyfin", "emby"])
def test_password_login_stores_only_the_token(env, run, servers, kind):
    fake = servers(MediaBrowser, kind)
    added = run("add", "--type", kind, "--url", fake.url + "/")
    server_id = added.out.strip()
    assert added.code == 0 and server_id == f"{kind}-1"
    login = run("login", server_id, "--user", "alice", stdin=fake.password + "\n")
    assert login.code == 0, login.err
    secrets_absent(login, fake.token, fake.password)
    assert stat.S_IMODE(private_file(env).stat().st_mode) == 0o600
    for path in every_file(env):
        data = path.read_bytes()
        assert fake.password.encode() not in data
        if path != private_file(env):
            assert fake.token.encode() not in data
    listed = run("list", "--json")
    assert listed.json() == [{
        "id": server_id, "type": kind, "name": f"My {kind}", "url": fake.url,
        "user": "alice", "signedIn": True, "secure": False}]
    secrets_absent(listed, fake.token)
    secrets_absent(run("list"), fake.token)


def test_token_file_permissions_are_repaired(env, run, signed_in):
    signed_in()
    private_file(env).chmod(0o644)
    run("list", "--json")
    assert stat.S_IMODE(private_file(env).stat().st_mode) == 0o600


def test_second_server_of_same_type_gets_own_id(run, servers):
    fake = servers(MediaBrowser, "jellyfin")
    other = servers(MediaBrowser, "jellyfin")
    other.server_id = "x"
    assert run("add", "--type", "jellyfin", "--url", fake.url).out.strip() == "jellyfin-1"
    assert run("add", "--type", "jellyfin", "--url", other.url,
               "--name", "Chata").out.strip() == "jellyfin-2"
    assert [s["name"] for s in run("list", "--json").json()] == ["My jellyfin", "Chata"]


def test_same_address_is_not_added_twice(run, servers):
    fake = servers(MediaBrowser, "jellyfin")
    run("add", "--type", "jellyfin", "--url", fake.url)
    again = run("add", "--type", "jellyfin", "--url", fake.url)
    assert again.code == 1 and len(run("list", "--json").json()) == 1


@pytest.mark.parametrize("url", [
    "file:///etc/passwd", "ftp://host", "javascript:alert(1)", "http://user:pw@host",
    "http://host/?q=1", "http://host/#x", "http://ho st", "", "http://host:99999"])
def test_bad_addresses_are_refused(run, url):
    result = run("add", "--type", "jellyfin", "--url", url)
    assert result.code == 1
    assert run("list", "--json").json() == []
    assert len(result.err.strip().splitlines()) == 1


def test_add_requires_a_reachable_server(run):
    result = run("add", "--type", "jellyfin", "--url", "http://127.0.0.1:9")
    assert result.code == 1 and "nedostupný" in result.err


def test_emby_is_not_accepted_as_jellyfin(run, servers):
    fake = servers(MediaBrowser, "emby")
    fake.prefix = ""
    fake.route("GET", "/System/Info/Public", lambda r: (200, {"Id": "abc", "ServerName": "x"}))
    assert run("add", "--type", "jellyfin", "--url", fake.url).code == 1


@pytest.mark.parametrize("language, word", [("cs", "heslo"), ("en", "password")])
def test_wrong_password_is_one_sentence_in_ui_language(env, run, servers, language, word):
    set_language(env, language)
    fake = servers(MediaBrowser, "jellyfin")
    server_id = run("add", "--type", "jellyfin", "--url", fake.url).out.strip()
    result = run("login", server_id, "--user", "alice", stdin="nope-SECRET\n")
    assert result.code == 1 and word in result.err
    assert len(result.err.strip().splitlines()) == 1
    secrets_absent(result, "nope-SECRET")
    assert run("list", "--json").json()[0]["signedIn"] is False


@pytest.mark.parametrize("argv", [
    ["login", "jellyfin-1", "--password", "x"],
    ["login", "jellyfin-1", "--token", "abc-SECRET"],
    ["login", "jellyfin-1", "--user", "alice", "hunter2-SECRET"],
])
def test_secrets_are_not_accepted_as_arguments(run, signed_in, argv):
    signed_in()
    result = run(*argv)
    assert result.code == 1
    secrets_absent(result, "abc-SECRET", "hunter2-SECRET")


@pytest.mark.parametrize("kind, extra", [
    ("jellyfin", []), ("emby", ["--user", "alice"]), ("emby", ["--user-id", "user1"])])
def test_token_login(env, run, servers, kind, extra):
    fake = servers(MediaBrowser, kind)
    server_id = run("add", "--type", kind, "--url", fake.url).out.strip()
    result = run("login", server_id, "--token", *extra, stdin=fake.token + "\n")
    assert result.code == 0, result.err
    secrets_absent(result, fake.token)
    assert run("list", "--json").json()[0]["signedIn"] is True


def test_emby_token_without_user_is_refused(run, servers):
    fake = servers(MediaBrowser, "emby")
    server_id = run("add", "--type", "emby", "--url", fake.url).out.strip()
    result = run("login", server_id, "--token", stdin=fake.token + "\n")
    assert result.code == 1 and "--user" in result.err


@pytest.mark.parametrize("token", ["wrong", "has space", "inject\"quote", ""])
def test_bad_token_is_refused(run, servers, token):
    fake = servers(MediaBrowser, "jellyfin")
    server_id = run("add", "--type", "jellyfin", "--url", fake.url).out.strip()
    result = run("login", server_id, "--token", stdin=token + "\n")
    assert result.code == 1
    assert run("list", "--json").json()[0]["signedIn"] is False


def test_remove_deletes_token_and_cache(env, run, signed_in):
    fake, server_id = signed_in()
    assert run("refresh").code == 0
    assert list((env / "cache").rglob(f"{server_id}*"))
    assert run("remove", server_id).code == 0
    assert run("list", "--json").json() == []
    assert not list((env / "cache").rglob(f"{server_id}*"))
    for path in every_file(env):
        assert fake.token.encode() not in path.read_bytes()
    assert any(r.path == "/Sessions/Logout" for r in fake.requests)
    assert run("continue", "--json", "--no-refresh").json()["items"] == []


def test_remove_unknown_server(run):
    assert run("remove", "nope").code == 1


def test_broken_configuration_is_not_overwritten(env, run, servers):
    path = private_file(env)
    path.parent.mkdir(parents=True)
    path.write_text("{not json")
    fake = servers(MediaBrowser, "jellyfin")
    assert run("add", "--type", "jellyfin", "--url", fake.url).code == 1
    assert path.read_text() == "{not json"
    assert run("continue", "--json", "--no-refresh").code == 0


# ------------------------------------------------------------------ plex.tv

def use_plex_tv(monkeypatch, tv):
    monkeypatch.setenv("POLARIS_PLEX_TV_URL", tv.url)
    monkeypatch.setenv("POLARIS_PLEX_CLIENTS_URL", tv.url)


def test_plex_pin_linking(env, run, servers, monkeypatch):
    server = servers(Plex)
    tv = servers(PlexTV, [(server, None)], polls=2)
    use_plex_tv(monkeypatch, tv)
    result = run("plex-link", "--json")
    assert result.code == 0, result.err
    events = [json.loads(line) for line in result.out.splitlines()]
    assert events[0] == {"event": "code", "code": "WXYZ", "url": "https://plex.tv/link",
                         "expiresIn": 900}
    assert events[1] == {"event": "linked",
                         "servers": [{"id": "plex-1", "name": "Living room"}]}
    secrets_absent(result, tv.account, server.token)
    assert stat.S_IMODE(private_file(env).stat().st_mode) == 0o600
    pin = next(r for r in tv.requests if r.method == "POST")
    assert pin.headers["X-Plex-Product"] == "PolarisOS" and "strong" not in pin.query
    # the account token never reaches the media server
    assert all(tv.account not in str(r.headers) for r in server.requests)
    assert run("refresh").code == 0
    assert len(run("continue", "--json", "--no-refresh").json()["items"]) == 1

    # linking again updates the same record
    tv.polls = 0
    assert run("plex-link", "--json").code == 0
    assert len(run("list", "--json").json()) == 1

    assert run("remove", "plex-1").code == 0
    assert tv.account not in private_file(env).read_text()


def test_plex_link_text_output(run, servers, monkeypatch):
    tv = servers(PlexTV, [(servers(Plex), None)])
    use_plex_tv(monkeypatch, tv)
    result = run("plex-link")
    assert "WXYZ" in result.out and "plex.tv/link" in result.out


def test_plex_link_skips_impostor_and_prefers_local(run, servers, monkeypatch):
    server = servers(Plex)
    impostor = servers(Plex, machine="f" * 40)
    connections = [
        {"uri": server.url + "/", "local": False, "relay": True, "protocol": "http"},
        {"uri": impostor.url, "local": True, "relay": False, "protocol": "http"},
        {"uri": "file:///etc/passwd", "local": True, "relay": False},
        {"uri": server.url, "local": False, "relay": False, "protocol": "http"},
    ]
    # plain http is only tried for local addresses
    connections[3]["local"] = True
    tv = servers(PlexTV, [(server, connections)], polls=0)
    use_plex_tv(monkeypatch, tv)
    assert run("plex-link", "--json").code == 0
    assert run("list", "--json").json()[0]["url"] == server.url
    assert all(server.token not in str(r.headers) for r in impostor.requests)


def test_plex_addresses_plain_http_only_directly_in_the_local_network():
    from polaris_media import plex

    def entry(uri, local=False, relay=False):
        return {"uri": uri, "local": local, "relay": relay}

    assert plex.candidates([
        entry("http://203.0.113.7:32400"), entry("http://relay.example", True, True),
        entry("https://relay.example", relay=True), entry("https://remote.example"),
        entry("http://192.168.1.2:32400", True), entry("https://local.example", True),
        entry("ftp://x", True), entry("https://user:pw@x", True), "junk",
    ]) == ["https://local.example", "http://192.168.1.2:32400", "https://remote.example",
           "https://relay.example"]


def test_plex_link_expires(run, servers, monkeypatch):
    tv = servers(PlexTV, [], polls=10_000)
    tv.route("POST", "/api/v2/pins",
             lambda r: (201, {"id": 4242, "code": "WXYZ", "expiresIn": 1}))
    use_plex_tv(monkeypatch, tv)
    monkeypatch.setenv("POLARIS_PLEX_POLL", "0.2")
    result = run("plex-link", "--json")
    assert result.code == 1 and "vypršel" in result.err


def test_plex_link_offline(run):
    result = run("plex-link", "--json")
    assert result.code == 1 and len(result.err.strip().splitlines()) == 1


def test_manual_token_replaces_the_linked_account(env, run, servers, monkeypatch):
    server = servers(Plex)
    tv = servers(PlexTV, [(server, None)], polls=0)
    use_plex_tv(monkeypatch, tv)
    run("plex-link", "--json")
    assert run("login", "plex-1", "--token", stdin=server.token).code == 0
    assert tv.account not in private_file(env).read_text()


def test_moved_linked_plex_server_is_found_again(run, servers, monkeypatch):
    old = servers(Plex)
    tv = servers(PlexTV, [(old, None)], polls=0)
    use_plex_tv(monkeypatch, tv)
    run("plex-link", "--json")
    old.stop()
    new = servers(Plex)
    tv.servers = [(new, None)]
    assert run("refresh").code == 0
    assert run("list", "--json").json()[0]["url"] == new.url
    assert run("continue", "--json", "--no-refresh").json()["servers"][0]["state"] == "ok"


def test_password_is_not_sent_to_a_different_server(run, servers):
    jelly = servers(MediaBrowser)
    server_id = run("add", "--type", "jellyfin", "--url", jelly.url).out.strip()
    jelly.route("GET", "/System/Info/Public", lambda r: (
        200, {"Id": "somebodyelse", "ProductName": "Jellyfin Server"}))
    result = run("login", server_id, "--user", "alice", stdin=jelly.password)
    assert result.code == 1
    assert not any(r.method == "POST" for r in jelly.requests)


def test_plex_token_login(run, plex):
    plex()
    assert run("list", "--json").json()[0]["signedIn"] is True
