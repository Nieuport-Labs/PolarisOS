import base64
import http.server
import json
import threading
import time

import pytest

PNG = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR4nGP4z8DwHwAFAAH/iZk9HQAAAABJRU5ErkJggg==")


@pytest.fixture
def site():
    routes = {}

    class H(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            r = routes.get(self.path)
            if r is None:
                self.send_error(404)
                return
            if callable(r):
                return r(self)
            status, headers, body = r
            self.send_response(status)
            for k, v in headers.items():
                self.send_header(k, v)
            self.end_headers()
            try:
                self.wfile.write(body)
            except OSError:
                pass

        def log_message(self, *a):
            pass

    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
    srv.daemon_threads = True
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    srv.url = f"http://127.0.0.1:{srv.server_port}"
    srv.routes = routes
    yield srv
    srv.shutdown()


def apps(env):
    return {a["id"]: a for a in json.loads(env.ok("list", "--json"))}


def add(env, url, name="My Site", *more):
    return env.ok("add", "--name", name, "--url", url, *more).strip()


def added(env, url):
    id = add(env, url)
    return apps(env)[id]


def test_add_fetches_declared_icon(env, site):
    site.routes["/"] = (200, {"Content-Type": "text/html"},
                        b'<html><head><link rel="shortcut icon" href="/s.png" sizes="16x16">'
                        b'<link rel="apple-touch-icon" href="big.png" sizes="180x180"></head>')
    site.routes["/big.png"] = (200, {"Content-Type": "image/png"}, PNG)
    id = add(env, site.url + "/", "Příliš žluťoučký", "--color", "#123456")
    assert id == "prilis-zlutoucky"
    a = apps(env)[id]
    assert a["custom"] and a["category"] == "custom" and a["color"] == "#123456"
    assert a["web"]["url"] == site.url + "/" and a["web"]["inputMode"] == "pointer"
    assert a["icon"].startswith(str(env.data))
    with open(a["icon"], "rb") as f:
        assert f.read() == PNG


def test_add_falls_back_to_favicon_ico(env, site):
    site.routes["/favicon.ico"] = (200, {}, b"\x00\x00\x01\x00" + b"x" * 20)
    assert added(env, site.url + "/page")["icon"].endswith(".ico")


@pytest.mark.parametrize("body", [b"<html>not an image</html>", b"<svg onload=x></svg>",
                                  b"\x89PNG\r\n\x1a\n" + b"x" * (2 * 1024 * 1024)],
                         ids=["html", "svg", "huge"])
def test_add_rejects_bad_or_huge_icons(env, site, body):
    site.routes["/favicon.ico"] = (200, {}, body)
    assert added(env, site.url)["icon"] == ""


def test_add_ignores_non_http_icon_links_and_redirects(env, site):
    site.routes["/"] = (200, {}, b'<link rel="icon" href="file:///etc/passwd">')
    site.routes["/favicon.ico"] = (302, {"Location": "file:///etc/passwd"}, b"")
    assert added(env, site.url)["icon"] == ""


def test_add_slow_server_times_out(env, site):
    def slow(h):
        h.send_response(200)
        h.end_headers()
        try:
            for _ in range(100):
                h.wfile.write(b"x")
                h.wfile.flush()
                time.sleep(0.3)
        except OSError:
            pass
    site.routes["/"] = slow
    site.routes["/favicon.ico"] = slow
    start = time.time()
    id = add(env, site.url, "Slow")
    assert time.time() - start < 15
    assert apps(env)[id]["icon"] == ""


def test_public_site_may_not_point_at_private_addresses():
    from polaris_launch import icons
    assert icons.allowed("http://127.0.0.1/x", origin_private=True)
    assert not icons.allowed("http://127.0.0.1/x", origin_private=False)
    assert not icons.allowed("http://[::1]/x", origin_private=False)
    assert not icons.allowed("ftp://example.com/x", origin_private=True)


@pytest.mark.parametrize("url", ["file:///etc/passwd", "javascript:alert(1)", "ftp://x.example",
                                 "https://", "https://a b.example", "--proxy-server=x",
                                 "https://x.example/\nfoo", "https://x.example:99999/"])
def test_add_rejects_bad_urls(env, url):
    r = env.run("add", "--name", "x", "--url=" + url)
    assert r.returncode != 0 and "Traceback" not in r.stderr
    assert len(r.stderr.strip().splitlines()) == 1


def test_add_rejects_bad_name_and_color(env):
    assert env.run("add", "--name", "  ", "--url", "https://x.invalid").returncode != 0
    assert env.run("add", "--name", "x", "--url", "https://x.invalid", "--color", "red").returncode != 0


def test_usage_errors_are_one_sentence(env):
    for args in (["add", "--name", "x"], [], ["list", "--bogus"]):
        r = env.run(*args)
        assert r.returncode != 0 and len(r.stderr.strip().splitlines()) == 1, args


def test_add_ids_never_collide(env):
    env.manifest("netflix")
    a = add(env, "http://x.invalid", "Netflix")
    b = add(env, "http://x.invalid", "Netflix")
    c = add(env, "http://x.invalid", "../..")
    d = add(env, "http://x.invalid", "list")
    assert len({"netflix", a, b, c, d}) == 5 and c == "app" and d != "list"


def test_remove_custom_app_and_its_data(env):
    env.fake("chromium")
    id = add(env, "http://x.invalid", "Gone")
    env.ok(id, FAKE_SLEEP="0")
    env.spawns()
    time.sleep(0.5)
    prof = env.data / "polaris/profiles/chromium" / id
    assert prof.is_dir()
    env.ok("remove", id)
    assert id not in apps(env) and not prof.exists()
    assert not (env.data / "polaris/extensions" / id).exists()
    assert json.loads(env.ok("recent", "--json")) == []


def test_remove_refuses_system_apps_and_running_apps(env):
    env.fake("chromium")
    env.manifest("netflix")
    assert env.run("remove", "netflix").returncode != 0
    id = add(env, "http://x.invalid", "Busy")
    env.ok(id)
    env.spawns()
    assert env.run("remove", id).returncode != 0


def test_flatpak_install_uninstall(env):
    env.fake("flatpak", "#!/bin/sh\necho \"$@\" >> \"$FAKE_LOG.fp\"\n")
    env.manifest("sl", kind="flatpak", flatpak={"appId": "com.example.Link"})
    env.ok("install", "sl")
    calls = (env.tmp / "spawn.log.fp").read_text().splitlines()
    assert calls == [
        "remote-add --user --if-not-exists flathub https://dl.flathub.org/repo/flathub.flatpakrepo",
        "install --user --noninteractive -y flathub com.example.Link"]
    assert env.run("uninstall", "sl").returncode != 0  # not installed
    (env.data / "flatpak/app/com.example.Link/current").mkdir(parents=True)
    env.ok("uninstall", "sl")
    assert (env.tmp / "spawn.log.fp").read_text().splitlines()[-1] == \
        "uninstall --user --noninteractive -y com.example.Link"


def test_flatpak_from_a_known_further_repository(env):
    env.fake("flatpak", "#!/bin/sh\necho \"$@\" >> \"$FAKE_LOG.fp\"\n")
    env.manifest("gfn", kind="flatpak",
                 flatpak={"appId": "com.nvidia.geforcenow", "remote": "GeForceNOW"})
    env.ok("install", "gfn")
    calls = (env.tmp / "spawn.log.fp").read_text().splitlines()
    assert [c.split()[3] for c in calls[:2]] == ["flathub", "GeForceNOW"]
    assert calls[2] == "install --user --noninteractive -y GeForceNOW com.nvidia.geforcenow"
    # a package cannot name a repository of its own
    env.manifest("bad", kind="flatpak",
                 flatpak={"appId": "com.example.Link", "remote": "evil"})
    assert env.run("install", "bad").returncode != 0


def test_flatpak_failure_is_reported(env):
    env.fake("flatpak", "#!/bin/sh\necho 'error: no network' >&2\nexit 1\n")
    env.manifest("sl", kind="flatpak", flatpak={"appId": "com.example.Link"})
    r = env.run("install", "sl")
    assert r.returncode != 0 and "no network" in r.stderr and len(r.stderr.strip().splitlines()) == 1


def test_install_rejects_non_flatpak(env):
    env.manifest("w")
    env.manifest("n", kind="native", native={"command": ["x"], "package": "steam"})
    assert env.run("install", "w").returncode != 0
    r = env.run("install", "n")
    assert r.returncode != 0 and "steam" in r.stderr
