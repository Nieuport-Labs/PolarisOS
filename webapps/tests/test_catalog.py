import json
from pathlib import Path

from conftest import ROOT


def listing(env):
    return {a["id"]: a for a in json.loads(env.ok("list", "--json"))}


def test_user_manifest_overrides_system_by_id(env):
    env.manifest("netflix", name="System")
    env.manifest("netflix", directory=env.data / "polaris" / "apps", name="Mine")
    apps = listing(env)
    assert apps["netflix"]["name"] == "Mine"
    assert apps["netflix"]["custom"] is False


def test_user_only_manifest_is_custom(env):
    env.manifest("mine", directory=env.data / "polaris" / "apps")
    assert listing(env)["mine"]["custom"] is True


def test_catalog_dirs_are_colon_separated(env):
    other = env.tmp / "other"
    env.manifest("a")
    env.manifest("b", directory=other)
    out = env.ok("list", "--json", POLARIS_CATALOG_DIRS=f"{env.catalog}:{other}")
    assert {a["id"] for a in json.loads(out)} == {"a", "b"}


def test_broken_and_hostile_manifests_are_skipped(env):
    env.manifest("good")

    def broken(folder, content):
        (env.catalog / folder).mkdir()
        text = content if isinstance(content, str) else json.dumps({"schema": 1, "version": "1", **content})
        (env.catalog / folder / "polaris-app.json").write_text(text)

    web = {"url": "https://x.example"}
    broken("junk", "{not json")
    broken("list", "[1]")
    broken("evil", {"id": "../../etc", "name": "x", "kind": "web", "web": web})
    broken("badurl", {"id": "badurl", "name": "x", "kind": "web", "web": {"url": "file:///etc/passwd"}})
    broken("flag", {"id": "flag", "name": "x", "kind": "flatpak", "flatpak": {"appId": "--system"}})
    broken("types", {"id": "types", "name": "x", "kind": "web", "web": {"url": 5}})
    (env.catalog / "empty").mkdir()
    (env.catalog / "stray.json").write_text("{}")
    assert set(listing(env)) == {"good"}


def test_ordering_uses_order_then_name(env):
    env.manifest("b", order=1)
    env.manifest("a", order=2)
    assert [a["id"] for a in json.loads(env.ok("list", "--json"))] == ["b", "a"]


def test_installed_flags(env):
    env.fake("present")
    env.manifest("nat", kind="native", native={"command": ["present"], "package": "p"})
    env.manifest("gone", kind="native", native={"command": ["absent"], "package": "p"})
    env.manifest("flat", kind="flatpak", flatpak={"appId": "org.example.App"})
    env.manifest("web")
    apps = listing(env)
    assert apps["nat"]["installed"] and apps["web"]["installed"]
    assert not apps["gone"]["installed"] and not apps["flat"]["installed"]
    (env.data / "flatpak" / "app" / "org.example.App" / "current").mkdir(parents=True)
    assert listing(env)["flat"]["installed"]


def test_configurable_server_url(env):
    env.fake("chromium")
    env.manifest("jf", web={"url": "", "inputMode": "pointer", "configurableUrl": True})
    assert listing(env)["jf"]["needsSetup"] is True
    r = env.run("jf")
    assert r.returncode != 0 and "set-url" in r.stderr
    assert env.run("set-url", "jf", "--url", "javascript:alert(1)").returncode != 0
    env.ok("set-url", "jf", "--url", "http://192.168.1.10:8096")
    app = listing(env)["jf"]
    assert app["needsSetup"] is False and app["web"]["url"] == "http://192.168.1.10:8096"
    env.ok("jf")
    assert env.spawns()[0]["argv"][-1] == "http://192.168.1.10:8096"


def test_set_url_refused_for_fixed_apps(env):
    env.manifest("netflix")
    assert env.run("set-url", "netflix", "--url", "https://evil.example").returncode != 0


def test_shipped_catalog_is_valid(env):
    out = env.ok("list", "--json", POLARIS_CATALOG_DIRS=str(ROOT / "apps"))
    apps = {a["id"]: a for a in json.loads(out)}
    folders = [f for f in (ROOT / "apps").iterdir() if f.is_dir()]
    assert len(apps) == len(folders)
    for f in folders:
        env.ok("plugin", "validate", str(f))
        assert json.loads((f / "polaris-app.json").read_text())["id"] == f.name
    wanted = {"netflix", "youtube", "disneyplus", "max", "primevideo", "appletv", "skyshowtime",
              "twitch", "spotify", "geforcenow", "emby", "jellyfin", "plex", "steam",
              "moonlight", "steamlink", "bazaar", "browser"}
    assert wanted <= set(apps)
    yt = apps["youtube"]["web"]
    assert yt["url"] == "https://www.youtube.com/tv" and "SMART-TV" in yt["userAgent"]
    assert yt["spatialNav"] is False
    squares = {"bazaar": "png", "browser": "svg", "emby": "png", "emby-theater": "png",
               "moonlight": "png", "steamlink": "png", "terminal": "svg"}
    for ident, app in apps.items():
        icon = ROOT / "apps" / ident / f"logo.{squares.get(ident, 'svg')}"
        assert app["icon"] == str(icon) and icon.is_file(), ident
        assert app.get("tile") == (None if ident in squares else "light"), ident
    # applications of the services themselves come first, their websites stay available
    for ident in ("geforcenow", "spotify", "plex-htpc"):
        assert apps[ident]["kind"] == "flatpak", ident
    assert apps["geforcenow"]["flatpak"]["remote"] == "GeForceNOW"
    assert apps["geforcenow-web"]["kind"] == apps["spotify-web"]["kind"] == "web"
    assert "-gamepadui" in apps["steam"]["native"]["command"]


def test_tile_style_is_validated(env, tmp_path):
    folder = tmp_path / "demo"
    folder.mkdir()
    manifest = {"schema": 1, "id": "demo", "version": "1", "name": "Demo", "kind": "web",
                "web": {"url": "https://example.org"}}
    for value, valid in ((None, True), ("light", True), ("color", True), ("white", False), (1, False)):
        data = dict(manifest) if value is None else dict(manifest, tile=value)
        (folder / "polaris-app.json").write_text(json.dumps(data))
        assert (env.run("plugin", "validate", str(folder)).returncode == 0) == valid, value
