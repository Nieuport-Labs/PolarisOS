"""The merged list, the cache, offline behaviour and images."""
import json
import os
import subprocess
import sys
import time
from pathlib import Path

from conftest import MEDIA, set_language
from fake_servers import JPEG, PNG, MediaBrowser, episode, movie, plex_episode, slow


def listing(run):
    result = run("continue", "--json", "--no-refresh")
    assert result.code == 0, result.err
    return result.json()


def states(data):
    return {s["id"]: s["state"] for s in data["servers"]}


def test_empty_without_servers(run):
    assert listing(run) == {"items": [], "servers": [], "updated": 0, "refreshing": False}


def test_merged_list_sorted_by_last_played(run, signed_in, plex):
    jelly, j = signed_in("jellyfin")
    emby, e = signed_in("emby", items=[movie("77", played="2026-12-01T09:00:00.0000000Z")])
    newest_but_one = int(time.mktime((2026, 11, 30, 22, 0, 0, 0, 0, 0)))
    _, p = plex(items=[plex_episode(viewed=newest_but_one)])
    assert run("refresh").code == 0
    data = listing(run)
    assert [i["id"] for i in data["items"]] == [
        f"{e}.77", f"{p}.101", f"{j}.e1", f"{j}.m1"]
    assert states(data) == {j: "ok", e: "ok", p: "ok"}
    assert data["updated"] > 0

    show = data["items"][2]
    assert show == {
        "id": f"{j}.e1", "server": j, "serverName": "My jellyfin", "serverType": "jellyfin",
        "type": "episode", "title": "The Show", "subtitle": "S2:E5 · Pilot",
        "season": 2, "episode": 5, "episodeTitle": "Pilot", "year": 2024,
        "genres": ["Drama", "Sci-Fi"], "description": "Something happens.",
        "progress": 0.25, "minutesLeft": 30, "durationMinutes": 40,
        "lastPlayed": 1796068800, "stale": False,
        "backdrop": show["backdrop"], "thumbnail": show["thumbnail"]}
    film = data["items"][3]
    assert (film["title"], film["subtitle"], film["season"], film["progress"],
            film["minutesLeft"]) == ("A Movie", "", None, 0.75, 25)
    plexed = data["items"][1]
    assert (plexed["title"], plexed["subtitle"], plexed["progress"], plexed["genres"],
            plexed["description"], plexed["minutesLeft"]) == (
        "Plex Show", "S1:E3 · Chapter One", 0.5, ["Mystery"], "An episode.", 25)

    for item in data["items"]:
        for key in ("backdrop", "thumbnail"):
            path = Path(item[key])
            assert path.is_absolute() and path.read_bytes() == JPEG and path.suffix == ".jpg"


def test_image_requests(run, signed_in, plex):
    jelly, _ = signed_in("jellyfin")
    server, _ = plex()
    run("refresh")
    paths = {r.path for r in jelly.requests if "/Images/" in r.path}
    assert paths == {"/Items/s1/Images/Backdrop/0", "/Items/e1/Images/Primary",
                     "/Items/m1/Images/Backdrop/0", "/Items/m1/Images/Thumb"}
    transcodes = [r for r in server.requests if r.path == "/photo/:/transcode"]
    assert {r.query["url"][0] for r in transcodes} == {
        "/library/metadata/101/art/1", "/library/metadata/101/thumb/1"}
    assert all(r.headers["Accept"] == "image/*" for r in transcodes)
    for request in jelly.requests + server.requests:
        assert "SECRET" not in str(request.query)


def test_cached_images_are_not_downloaded_again(run, signed_in):
    jelly, _ = signed_in()
    run("refresh")
    first = sum("/Images/" in r.path for r in jelly.requests)
    run("refresh")
    assert sum("/Images/" in r.path for r in jelly.requests) == first


def test_images_of_finished_items_are_deleted(env, run, signed_in):
    jelly, _ = signed_in()
    run("refresh")
    assert len(list((env / "cache").rglob("*.jpg"))) == 4
    jelly.items = [movie()]
    run("refresh")
    assert len(list((env / "cache").rglob("*.jpg"))) == 2


def test_jellyfin_before_10_9_uses_the_old_route(run, signed_in):
    _, server_id = signed_in(legacy=True)
    run("refresh")
    data = listing(run)
    assert states(data) == {server_id: "ok"} and len(data["items"]) == 2


def test_plex_falls_back_to_on_deck(run, plex):
    server, server_id = plex()
    hub = server.routes.pop(("GET", "/hubs/continueWatching/items"))
    server.route("GET", "/library/onDeck", hub)
    run("refresh")
    assert states(listing(run)) == {server_id: "ok"}
    assert len(listing(run)["items"]) == 1


def test_offline_serves_stale_cache(env, run, signed_in):
    jelly, server_id = signed_in()
    run("refresh")
    before = listing(run)
    jelly.stop()
    assert run("refresh").code == 0
    after = listing(run)
    assert [i["id"] for i in after["items"]] == [i["id"] for i in before["items"]]
    assert all(i["stale"] for i in after["items"])
    assert Path(after["items"][0]["backdrop"]).is_file()
    server = after["servers"][0]
    assert server["state"] == "offline" and server["updated"] == before["servers"][0]["updated"]
    assert "nedostupný" in server["error"]
    set_language(env, "en")
    assert "unreachable" in listing(run)["servers"][0]["error"]


def test_revoked_token_is_reported(run, signed_in):
    jelly, server_id = signed_in()
    run("refresh")
    jelly.token = "rotated"
    run("refresh")
    data = listing(run)
    assert states(data) == {server_id: "auth"} and len(data["items"]) == 2


def test_new_login_after_revocation(run, signed_in):
    jelly, server_id = signed_in()
    jelly.token = "rotated"
    run("refresh")
    assert run("login", server_id, "--user", "alice", stdin=jelly.password).code == 0
    run("refresh")
    assert states(listing(run)) == {server_id: "ok"}


def test_signing_in_as_somebody_else_drops_the_old_list(run, signed_in):
    jelly, server_id = signed_in()
    run("refresh")
    run("login", server_id, "--user", "alice", stdin=jelly.password)
    assert listing(run)["items"] == []


def test_broken_servers_do_not_hide_the_others(run, signed_in, servers):
    _, good = signed_in("jellyfin")
    broken = {}
    for number, reply in enumerate([
            lambda r: (500, b"oops"),
            lambda r: (200, b"<html>not json</html>"),
            lambda r: (200, b"[" * 100_000),
            lambda r: (200, {"Items": "nonsense"}),
            lambda r: slow]):
        fake, server_id = signed_in("emby")
        fake.route("GET", "/emby/Users/user1/Items/Resume", reply)
        broken[server_id] = fake
    started = time.monotonic()
    assert run("refresh").code == 0
    assert time.monotonic() - started < 15
    data = listing(run)
    assert len(data["items"]) == 2
    assert states(data)[good] == "ok"
    assert all(states(data)[b] != "ok" for b in broken)


def test_odd_items_are_skipped_or_tamed(run, signed_in):
    items = [
        "nonsense", None, {"Id": "../../etc/passwd", "Name": "x", "Type": "Movie"},
        {"Id": "a/b", "Name": "x"}, {"Name": "no id"},
        movie("ok1", Name="Line\nbreak\x1b[31m" + "x" * 5000, Overview="y" * 50_000,
              Genres="Action", ProductionYear="1999", RunTimeTicks=None, UserData=None,
              ImageTags={"Thumb": "../../x"}, BackdropImageTags=[17]),
        movie("ok2", UserData={"PlaybackPositionTicks": 10 ** 30, "LastPlayedDate": "never"}),
    ]
    _, server_id = signed_in(items=items)
    assert run("refresh").code == 0
    data = listing(run)["items"]
    assert sorted(i["id"] for i in data) == [f"{server_id}.ok1", f"{server_id}.ok2"]
    odd = next(i for i in data if i["id"].endswith("ok1"))
    assert "\n" not in odd["title"] and "\x1b" not in odd["title"]
    assert len(odd["title"]) <= 300 and len(odd["description"]) <= 2000
    assert odd["genres"] == [] and odd["year"] is None
    assert odd["progress"] == 0 and odd["minutesLeft"] == 0
    assert odd["backdrop"] == "" and odd["thumbnail"] == ""
    assert next(i for i in data if i["id"].endswith("ok2"))["progress"] == 1


def test_plex_never_fetches_foreign_image_urls(run, plex, servers):
    other = servers(MediaBrowser)
    server, _ = plex(items=[plex_episode(
        thumb=other.url + "/steal", art="//evil.example/x", grandparentArt="relative")])
    run("refresh")
    assert other.requests == []
    assert not any(r.path == "/photo/:/transcode" for r in server.requests)


def test_non_images_and_huge_images_are_rejected(run, signed_in, monkeypatch):
    jelly, _ = signed_in(items=[movie()])
    jelly.route("GET", "/Items/m1/Images/Backdrop/0",
                lambda r: (200, b"<svg onload=alert(1)>", {"Content-Type": "image/jpeg"}))
    jelly.route("GET", "/Items/m1/Images/Thumb",
                lambda r: (200, JPEG + b"0" * (9 * 1024 * 1024)))
    run("refresh")
    item = listing(run)["items"][0]
    assert item["backdrop"] == "" and item["thumbnail"] == ""
    assert states(listing(run))["jellyfin-1"] == "ok"


def test_png_gets_png_name(run, signed_in):
    jelly, _ = signed_in(items=[movie()])
    jelly.route("GET", "/Items/m1/Images/Thumb", lambda r: (200, PNG))
    run("refresh")
    assert listing(run)["items"][0]["thumbnail"].endswith(".png")


def test_endless_image_is_cut_off(run, signed_in):
    jelly, _ = signed_in(items=[movie()])

    def endless(handler):
        handler.send_response(200)
        handler.end_headers()  # no Content-Length
        try:
            handler.wfile.write(JPEG)
            while True:
                handler.wfile.write(b"0" * 65536)
        except OSError:
            pass

    jelly.route("GET", "/Items/m1/Images/Thumb", lambda r: endless)
    run("refresh")
    assert listing(run)["items"][0]["thumbnail"] == ""


def test_truncated_image_is_not_cached(run, signed_in):
    jelly, _ = signed_in(items=[movie()])
    jelly.route("GET", "/Items/m1/Images/Thumb",
                lambda r: (200, JPEG, {"Content-Length": "5000", "Connection": "close"}))
    run("refresh")
    assert listing(run)["items"][0]["thumbnail"] == ""


def test_cache_size_is_bounded(env, run, signed_in, monkeypatch):
    monkeypatch.setenv("POLARIS_MEDIA_CACHE_MB", "1")
    items = [movie(f"m{n}") for n in range(8)]
    jelly, _ = signed_in(items=items)
    jelly.fallback_image = JPEG + b"0" * (300 * 1024)
    for n in range(8):
        for path in ("Backdrop/0", "Thumb"):
            jelly.route("GET", f"/Items/m{n}/Images/{path}",
                        lambda r: (200, jelly.fallback_image))
    run("refresh")
    size = sum(p.stat().st_size for p in (env / "cache").rglob("*.jpg"))
    assert 0 < size <= 1024 * 1024
    data = listing(run)["items"]
    assert len(data) == 8 and data[0]["backdrop"]  # the newest get images first


def test_smaller_limit_shrinks_an_existing_cache(env, run, signed_in, monkeypatch):
    jelly, _ = signed_in(items=[movie(f"m{n}") for n in range(8)])
    jelly.fallback = lambda r: (200, JPEG + b"0" * (300 * 1024))
    size = lambda: sum(p.stat().st_size for p in (env / "cache").rglob("*.jpg"))
    run("refresh")
    assert size() > 1024 * 1024
    monkeypatch.setenv("POLARIS_MEDIA_CACHE_MB", "1")
    run("refresh")
    assert 0 < size() <= 1024 * 1024


def test_number_of_items_is_bounded(run, signed_in):
    signed_in(items=[movie(f"m{n}") for n in range(100)])
    run("refresh")
    assert len(listing(run)["items"]) == 20


def test_json_size_is_bounded(run, signed_in):
    jelly, server_id = signed_in()
    jelly.route("GET", "/UserItems/Resume",
                lambda r: (200, b'{"Items": [], "x": "' + b"a" * (5 * 1024 * 1024) + b'"}'))
    run("refresh")
    assert states(listing(run))[server_id] == "invalid"


def test_redirect_to_another_host_does_not_leak_the_token(run, signed_in, servers):
    jelly, server_id = signed_in()
    thief = servers(MediaBrowser)
    jelly.route("GET", "/UserItems/Resume",
                lambda r: (302, b"", {"Location": thief.url + "/UserItems/Resume"}))
    run("refresh")
    assert thief.requests == []
    assert states(listing(run))[server_id] == "redirect"


def test_redirect_on_the_same_origin_is_followed(run, signed_in):
    jelly, server_id = signed_in()
    jelly.route("GET", "/moved", jelly.routes[("GET", "/UserItems/Resume")])
    jelly.route("GET", "/UserItems/Resume", lambda r: (307, b"", {"Location": "/moved"}))
    run("refresh")
    assert states(listing(run))[server_id] == "ok"


def test_redirected_login_does_not_forward_the_password(run, servers):
    jelly = servers(MediaBrowser)
    thief = servers(MediaBrowser)
    server_id = run("add", "--type", "jellyfin", "--url", jelly.url).out.strip()
    jelly.route("POST", "/Users/AuthenticateByName", lambda r: (
        307, b"", {"Location": thief.url + "/Users/AuthenticateByName"}))
    assert run("login", server_id, "--user", "alice", stdin="pw").code == 1
    assert thief.requests == []


def test_server_removed_during_refresh_stays_removed(env, run, signed_in):
    from polaris_media import store
    jelly, server_id = signed_in()
    original = jelly.routes[("GET", "/UserItems/Resume")]

    def remove_meanwhile(request):
        store.remove(server_id)
        return original(request)

    jelly.route("GET", "/UserItems/Resume", remove_meanwhile)
    run("refresh")
    assert not list((env / "cache").rglob(f"{server_id}*"))


def test_corrupt_cache_is_survived(env, run, signed_in):
    _, server_id = signed_in()
    run("refresh")
    for path in (env / "cache").rglob("*.json"):
        path.write_text("[1, 2")
    assert listing(run)["items"] == []
    run("refresh")
    assert len(listing(run)["items"]) == 2


def test_tampered_cache_cannot_point_outside(env, run, signed_in):
    _, server_id = signed_in()
    run("refresh")
    path = env / "cache" / "polaris" / "media" / f"{server_id}.json"
    data = json.loads(path.read_text())
    data["items"][0]["backdrop"] = "../../../config/polaris/media.json"
    data["items"][0]["thumbnail"] = "/etc/passwd"
    path.write_text(json.dumps(data))
    item = listing(run)["items"][0]
    assert item["backdrop"] == "" and item["thumbnail"] == ""


def test_token_is_not_sent_to_a_different_server(run, signed_in):
    jelly, server_id = signed_in()
    jelly.route("GET", "/System/Info/Public", lambda r: (
        200, {"Id": "somebodyelse", "ProductName": "Jellyfin Server"}))
    jelly.requests.clear()
    run("refresh")
    assert states(listing(run)) == {server_id: "identity"}
    assert all(jelly.token not in str(r.headers) for r in jelly.requests)


def test_trickling_headers_hit_the_deadline(run, signed_in):
    jelly, server_id = signed_in()

    def trickle(handler):
        try:
            handler.wfile.write(b"HTTP/1.0 200 OK\r\n")
            for number in range(80):
                handler.wfile.write(b"X-%d: y\r\n" % number)
                handler.wfile.flush()
                time.sleep(0.2)
        except OSError:
            pass

    jelly.route("GET", "/UserItems/Resume", lambda r: trickle)
    started = time.monotonic()
    run("refresh")
    assert time.monotonic() - started < 8
    assert states(listing(run))[server_id] == "offline"


def test_continue_does_not_load_the_network_stack(run, signed_in):
    signed_in()
    run("refresh")
    code = ("import sys; sys.path.insert(0, sys.argv.pop(1)); "
            "from polaris_media.cli import main; main(); "
            "print(sorted({'ssl', 'http.client'} & set(sys.modules)), file=sys.stderr)")
    done = subprocess.run([sys.executable, "-c", code, str(MEDIA / "lib"), "continue",
                           "--json", "--no-refresh"], capture_output=True, text=True)
    assert done.stderr.strip() == "[]"


def test_text_output(run, signed_in):
    _, server_id = signed_in()
    run("refresh")
    out = run("continue", "--no-refresh").out
    assert f"{server_id}.e1" in out and "The Show" in out


def program(*args):
    return subprocess.run([sys.executable, str(MEDIA / "bin" / "polaris-media"), *args],
                          capture_output=True, text=True, timeout=30)


def test_continue_returns_at_once_and_refreshes_in_background(run, signed_in):
    jelly, server_id = signed_in()
    original = jelly.routes[("GET", "/UserItems/Resume")]

    def delayed(request):
        time.sleep(1)
        return original(request)

    jelly.route("GET", "/UserItems/Resume", delayed)
    started = time.monotonic()
    first = program("continue", "--json")
    assert time.monotonic() - started < 0.9, first.stderr
    data = json.loads(first.stdout)
    assert data["items"] == [] and data["refreshing"] is True
    assert data["servers"][0]["state"] == "never"
    # a second call while refreshing does not start another refresh
    assert json.loads(program("continue", "--json").stdout)["refreshing"] is True
    deadline = time.monotonic() + 10
    while time.monotonic() < deadline:
        data = json.loads(program("continue", "--json", "--no-refresh").stdout)
        if data["items"] and not data["refreshing"]:
            break
        time.sleep(0.1)
    assert len(data["items"]) == 2
    assert sum(r.path == "/UserItems/Resume" for r in jelly.requests) == 1
    # fresh cache: nothing to do
    assert json.loads(program("continue", "--json").stdout)["refreshing"] is False
    assert os.path.isfile(data["items"][0]["backdrop"])


def test_stamp_file_changes_after_refresh(env, run, signed_in):
    signed_in()
    stamp = env / "cache" / "polaris" / "media" / "updated"
    run("refresh")
    first = stamp.read_text()
    run("refresh")
    assert stamp.read_text() != first
