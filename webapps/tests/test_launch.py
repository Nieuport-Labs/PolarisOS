import json
import os
import subprocess
import sys
import time

from conftest import BIN


def arg(argv, prefix):
    return [a for a in argv if a.startswith(prefix)]


def prefs(env, engine, id):
    return json.loads((env.data / "polaris/profiles" / engine / id / "Default/Preferences").read_text())


def ext_config(env, id):
    folder = env.data / "polaris/extensions" / id
    text = (folder / "config.js").read_text()
    return json.loads(text.split("=", 1)[1].strip().rstrip(";"))


def loaded(argv):
    found = arg(argv, "--load-extension=")
    return found[0].split("=", 1)[1].split(",") if found else []


def stop(env):
    env.kill_all()
    time.sleep(0.2)
    env.log.unlink()


def fake_ubol(env):
    d = env.tmp / "ubol"
    d.mkdir()
    (d / "manifest.json").write_text("{}")
    return d


def test_web_launch_flags_and_returns_immediately(env):
    env.fake("chromium")
    env.manifest("netflix")
    start = time.time()
    env.ok("netflix")
    assert time.time() - start < 10
    argv = env.spawns()[0]["argv"]
    assert argv[-2:] == ["--kiosk", "https://netflix.example/"]
    assert f"--user-data-dir={env.data}/polaris/profiles/chromium/netflix" in argv
    assert "--no-first-run" in argv and "--disable-component-update" not in argv
    features = arg(argv, "--enable-features=")
    assert len(features) == 1 and "AcceleratedVideoDecodeLinuxGL" in features[0]
    assert len(arg(argv, "--disable-features=")) == 1
    assert not arg(argv, "--ozone-platform") and not arg(argv, "--user-agent")


def test_pages_are_asked_for_their_dark_theme(env):
    env.fake("chromium")
    env.manifest("netflix")
    env.ok("netflix")
    assert "--force-dark-mode" in env.spawns()[0]["argv"]


def test_wayland_and_user_agent(env):
    env.fake("chromium")
    env.manifest("yt", web={"url": "https://yt.example/tv", "userAgent": "TV agent", "inputMode": "dpad"})
    env.ok("yt", WAYLAND_DISPLAY="wayland-1")
    argv = env.spawns()[0]["argv"]
    assert "--ozone-platform=wayland" in argv and "--user-agent=TV agent" in argv


def test_browser_mode_has_no_kiosk(env):
    env.fake("chromium")
    env.manifest("browser", web={"url": "https://start.example/", "inputMode": "pointer", "mode": "browser"})
    env.ok("browser")
    argv = env.spawns()[0]["argv"]
    assert "--kiosk" not in argv and argv[-1] == "https://start.example/"


def test_engine_selection(env):
    env.fake("chromium")
    env.fake("brave")
    env.manifest("a")
    env.ok("a")
    assert env.spawns()[0]["argv"][0].endswith("/brave")
    stop(env)
    env.user_config({"browser": {"engine": "chromium"}})
    env.manifest("b")
    env.ok("b")
    assert env.spawns()[0]["argv"][0].endswith("/chromium")


def test_missing_explicit_engine_falls_back_with_warning(env):
    env.fake("chromium")
    env.manifest("a")
    env.user_config({"browser": {"engine": "brave"}})
    r = env.run("a")
    assert r.returncode == 0 and "brave" in r.stderr.lower()
    assert env.spawns()[0]["argv"][0].endswith("/chromium")


def test_no_browser_is_one_sentence_error(env):
    env.manifest("a")
    r = env.run("a")
    assert r.returncode != 0 and len(r.stderr.strip().splitlines()) == 1


def test_bad_config_means_defaults(env):
    env.fake("chromium")
    env.manifest("a")
    for bad in ("{broken", "[]", '{"browser": 5}', '{"browser": {"engine": 7, "adblock": "no"}}'):
        env.user_config(bad)
        env.ok("a")
        assert env.spawns()
        stop(env)


def test_unknown_and_traversal_ids(env):
    env.fake("chromium")
    for bad in ("nothing", "../x", "a/b", ".hidden", "-x", ""):
        r = env.run(bad)
        assert r.returncode != 0, bad
        assert "Traceback" not in r.stderr
    assert env.run("remove", "../../x").returncode != 0
    assert not env.log.exists()


def test_extension_loaded_with_per_app_config(env):
    env.fake("chromium")
    env.manifest("a", web={"url": "https://a.example/", "inputMode": "pointer", "codecs": "h264"})
    env.ok("a")
    assert loaded(env.spawns()[0]["argv"]) == [f"{env.data}/polaris/extensions/a"]
    assert (env.data / "polaris/extensions/a/manifest.json").is_file()
    assert ext_config(env, "a") == {"app": "a", "inputMode": "pointer", "spatialNav": True,
                                    "backKey": True, "blockCodecs": ["av1", "vp9"],
                                    "startUrl": "https://a.example/"}


def test_codecs_follow_hardware_in_auto_mode(env):
    env.fake("chromium")
    env.fake("vainfo", "#!/bin/sh\necho '      VAProfileH264High   : VAEntrypointVLD'\n"
                       "echo '      VAProfileVP9Profile0 : VAEntrypointVLD'\n"
                       "echo '      VAProfileAV1Profile0 : VAEntrypointEncSlice'\n")
    env.manifest("a")
    env.manifest("b", web={"url": "https://b.example/", "inputMode": "dpad", "codecs": "all",
                           "spatialNav": False})
    env.ok("a")
    assert ext_config(env, "a")["blockCodecs"] == ["av1"]
    env.ok("b")
    assert ext_config(env, "b")["blockCodecs"] == []
    assert ext_config(env, "b")["spatialNav"] is False


def test_auto_codecs_without_vainfo_blocks_both(env):
    env.fake("chromium")
    env.manifest("a")
    env.ok("a")
    assert ext_config(env, "a")["blockCodecs"] == ["av1", "vp9"]


def test_native_input_mode_disables_navigation(env):
    env.fake("chromium")
    env.manifest("a", web={"url": "https://a.example/", "inputMode": "native"})
    env.ok("a")
    assert ext_config(env, "a")["spatialNav"] is False


def test_chromium_adblock_toggle_loads_ubol(env):
    env.fake("chromium")
    env.manifest("a")
    ubol = fake_ubol(env)
    env.ok("a", POLARIS_UBOL_DIR=str(ubol))
    copy = env.data / "polaris/extensions/a.ubol"
    assert str(copy) in loaded(env.spawns()[0]["argv"])
    assert (copy / "manifest.json").read_text() == "{}"
    stop(env)
    env.user_config({"browser": {"adblock": False}})
    env.ok("a", POLARIS_UBOL_DIR=str(ubol))
    assert str(copy) not in loaded(env.spawns()[0]["argv"])


def test_ubol_copy_is_writable_and_refreshed(env):
    env.fake("chromium")
    env.manifest("a")
    ubol = fake_ubol(env)
    (ubol / "manifest.json").chmod(0o444)
    ubol.chmod(0o555)
    extra = {"POLARIS_UBOL_DIR": str(ubol), "FAKE_SLEEP": "0"}
    env.ok("a", **extra)
    copy = env.data / "polaris/extensions/a.ubol"
    (copy / "_metadata").mkdir()  # the browser must be able to write here
    stop(env)
    env.ok("a", **extra)
    assert (copy / "_metadata").is_dir()  # unchanged source: kept
    ubol.chmod(0o755)
    (ubol / "manifest.json").chmod(0o644)
    (ubol / "manifest.json").write_text('{"version": "2"}')
    stop(env)
    env.ok("a", **extra)
    assert (copy / "manifest.json").read_text() == '{"version": "2"}'
    assert not (copy / "_metadata").exists()


def test_missing_ubol_warns_but_launches(env):
    env.fake("chromium")
    env.manifest("a")
    r = env.run("a", POLARIS_UBOL_DIR=str(env.tmp / "none"))
    assert r.returncode == 0 and "uBlock" in r.stderr
    assert env.spawns()


def shields(env, id="a"):
    p = prefs(env, "brave", id)
    return p.get("profile", {}).get("content_settings", {}).get("exceptions", {}).get("braveShields", {})


def test_brave_shields_toggle_is_written_to_profile(env):
    env.fake("brave")
    env.manifest("a")
    ubol = fake_ubol(env)
    extra = {"POLARIS_UBOL_DIR": str(ubol), "FAKE_SLEEP": "0"}
    env.ok("a", **extra)
    assert "*,*" not in shields(env)
    assert not any(e.endswith("a.ubol") for e in loaded(env.spawns()[0]["argv"]))
    local = json.loads((env.data / "polaris/profiles/brave/a/Local State").read_text())
    assert local["brave"]["widevine_opted_in"] is True

    for browser, want_ubol in (({"adblock": False}, False), ({"adblockProvider": "ublock"}, True)):
        stop(env)
        env.user_config({"browser": browser})
        env.ok("a", **extra)
        assert shields(env)["*,*"]["setting"] == 2
        assert any(e.endswith("a.ubol") for e in loaded(env.spawns()[0]["argv"])) is want_ubol

    stop(env)
    env.user_config({})
    env.ok("a", **extra)
    assert "*,*" not in shields(env)


def test_profile_seed_preserves_existing_and_respects_widevine_choice(env):
    env.fake("brave")
    env.manifest("a")
    prof = env.data / "polaris/profiles/brave/a"
    (prof / "Default").mkdir(parents=True)
    (prof / "Default/Preferences").write_text(json.dumps({"keep": 1, "profile": {"exit_type": "Crashed"}}))
    (prof / "Local State").write_text(json.dumps({"brave": {"widevine_opted_in": False}}))
    env.ok("a")
    p = prefs(env, "brave", "a")
    assert p["keep"] == 1 and p["profile"]["exit_type"] == "Normal"
    assert json.loads((prof / "Local State").read_text())["brave"]["widevine_opted_in"] is False


def gpu(env, *vendors):
    for i, v in enumerate(vendors):
        d = env.tmp / "drm" / f"card{i}" / "device"
        d.mkdir(parents=True)
        (d / "vendor").write_text(v + "\n")


def test_nvidia_only_gets_vaapi_workarounds(env):
    env.fake("chromium")
    env.manifest("a")
    gpu(env, "0x10de")
    env.ok("a")
    s = env.spawns()[0]
    assert "VaapiOnNvidiaGPUs" in arg(s["argv"], "--enable-features=")[0]
    assert s["env"] == {"LIBVA_DRIVER_NAME": "nvidia", "NVD_BACKEND": "direct"}


def test_hybrid_gpu_keeps_default_driver(env):
    env.fake("chromium")
    env.manifest("a")
    gpu(env, "0x8086", "0x10de")
    env.ok("a")
    assert env.spawns()[0]["env"] == {}


# --- single instance -------------------------------------------------------

def win(id, pid, app_id="x", home=False):
    return {"id": id, "pid": pid, "app_id": app_id, "title": "", "active": False, "home": home}


def test_second_launch_activates_existing_window(env, compositor):
    env.fake("chromium")
    env.manifest("a")
    env.ok("a")
    pid = env.spawns()[0]["pid"]
    compositor.windows = [win(1, 1, "polaris-shell", True), win(7, pid)]
    env.ok("a")
    assert compositor.activated() == [7]
    assert len(env.spawns(2, timeout=0.5)) == 1


def test_window_of_child_process_matches(env, compositor):
    env.fake("wrapper", "#!/bin/sh\npython3 -c 'import os,time,json;"
                        "open(os.environ[\"FAKE_LOG\"],\"a\").write(json.dumps({\"pid\":os.getpid()})+\"\\n\");"
                        "time.sleep(30)'\nexit 0\n")
    env.manifest("n", kind="native", native={"command": ["wrapper"], "package": "x"})
    env.ok("n")
    child = env.spawns()[0]["pid"]
    compositor.windows = [win(3, child)]
    env.ok("n")
    assert compositor.activated() == [3]
    assert len(env.spawns(2, timeout=0.5)) == 1


def test_app_id_match_for_native_started_elsewhere(env, compositor):
    env.fake("steam")
    env.manifest("steam", kind="native",
                 native={"command": ["steam"], "package": "steam", "appIds": ["steam"]})
    compositor.windows = [win(9, 4242, "steam")]
    env.ok("steam")
    assert compositor.activated() == [9]
    assert not env.log.exists()


def test_no_double_spawn_while_starting(env, compositor):
    env.fake("chromium")
    env.manifest("a")
    env.ok("a")
    env.spawns()
    env.ok("a")
    assert len(env.spawns(2, timeout=0.5)) == 1


def test_concurrent_launches_spawn_once(env):
    env.fake("chromium")
    env.manifest("a")
    procs = [subprocess.Popen([sys.executable, str(BIN), "a"], env=env.env) for _ in range(5)]
    assert [p.wait(30) for p in procs] == [0] * 5
    assert len(env.spawns(2, timeout=1)) == 1


def test_dead_process_is_relaunched(env):
    env.fake("chromium")
    env.manifest("a")
    env.ok("a")
    os.kill(env.spawns()[0]["pid"], 9)
    time.sleep(0.3)
    env.ok("a")
    assert len(env.spawns(2)) == 2


def test_windowless_old_process_is_poked_again(env, compositor):
    env.fake("chromium")
    env.manifest("a")
    env.ok("a")
    env.spawns()
    env.ok("a", POLARIS_STARTUP_GRACE="0")
    assert len(env.spawns(2)) == 2


def test_flatpak_and_native_launch_commands(env):
    env.fake("flatpak")
    env.fake("moonlight")
    env.manifest("sl", kind="flatpak", flatpak={"appId": "com.example.Link"})
    env.manifest("ml", kind="native",
                 native={"command": ["moonlight", "a b;rm -rf /"], "package": "moonlight-qt"})
    assert env.run("sl").returncode != 0  # not installed
    (env.data / "flatpak/app/com.example.Link/current").mkdir(parents=True)
    env.ok("sl")
    assert env.spawns()[0]["argv"][1:] == ["run", "com.example.Link"]
    env.ok("ml")
    assert env.spawns(2)[1]["argv"][1:] == ["a b;rm -rf /"]


def test_recent(env):
    env.fake("chromium")
    assert json.loads(env.ok("recent", "--json")) == []
    env.manifest("a")
    env.manifest("b")
    env.ok("a")
    time.sleep(1.1)
    env.ok("b")
    rec = json.loads(env.ok("recent", "--json"))
    assert [r["id"] for r in rec] == ["b", "a"]
    assert all(isinstance(r["lastUsed"], int) for r in rec)
    (env.state / "polaris/recent.json").write_text("garbage")
    assert json.loads(env.ok("recent", "--json")) == []


def media_config(env, id):
    folder = env.data / "polaris/extensions" / id
    file = folder / "media-config.js"
    if not file.exists():
        return None, folder
    return json.loads(file.read_text().split("=", 1)[1].strip().rstrip(";")), folder


def test_media_server_web_client_is_signed_in(env):
    env.fake("chromium")
    env.manifest("emby", web={"url": "http://tv.example:8096/web/", "userAgent": "",
                              "inputMode": "pointer"})
    server = {"id": "emby-1", "type": "emby", "name": "Home", "url": "http://tv.example:8096/emby",
              "serverId": "s1", "userId": "u1", "generation": "g1", "token": "secret",
              "tokenSource": "password"}
    folder = env.config / "polaris"
    folder.mkdir(exist_ok=True)
    (folder / "media.json").write_text(json.dumps({"servers": [server]}))
    env.ok("emby")
    config, ext = media_config(env, "emby")
    assert config == {"servers": [{
        "type": "emby", "url": "http://tv.example:8096", "name": "Home", "token": "secret",
        "userId": "u1", "serverId": "s1", "generation": "g1"}]}
    assert (ext / "media-config.js").stat().st_mode & 0o077 == 0
    entry = json.loads((ext / "manifest.json").read_text())["content_scripts"][-1]
    assert entry["matches"] == ["http://tv.example/*"]
    assert entry["js"] == ["media-config.js", "media.js"]
    assert not any("secret" in a for a in env.spawns()[0]["argv"])

    # a typed-in token may be an API key: it stays out of the browser; an old file goes
    stop(env)
    (folder / "media.json").write_text(json.dumps({"servers": [{**server, "tokenSource": "token"}]}))
    env.ok("emby")
    config, ext = media_config(env, "emby")
    assert config is None
    assert "media.js" not in (ext / "manifest.json").read_text()


def test_applications_start_in_the_home_folder(env):
    env.fake("foot", "#!/bin/sh\npwd > \"$FAKE_LOG.cwd\"\n")
    env.manifest("terminal", kind="native", native={"command": ["foot"], "package": "foot"})
    env.ok("terminal")
    file = env.tmp / "spawn.log.cwd"
    deadline = time.time() + 5
    while not (file.exists() and file.read_text()) and time.time() < deadline:
        time.sleep(0.05)
    assert file.read_text().strip() == str(env.tmp)
