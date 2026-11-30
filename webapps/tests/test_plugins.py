"""Application packages ("plugins"): format, validation, install, pack, scaffold."""
import json
import zipfile


def package(root, app_id="demo", files=None, **changes):
    """A valid web app package in `root/<app_id>`."""
    directory = root / app_id
    directory.mkdir(parents=True)
    manifest = {"schema": 1, "id": app_id, "version": "1.0.0", "name": "Demo", "kind": "web",
                "web": {"url": "https://demo.example/tv"}}
    manifest.update(changes)
    (directory / "polaris-app.json").write_text(json.dumps(manifest))
    for name, content in (files or {}).items():
        (directory / name).write_text(content)
    return directory


def listing(env, **extra):
    return {a["id"]: a for a in json.loads(env.ok("list", "--json", **extra))}


def installed_dir(env, app_id="demo"):
    return env.data / "polaris" / "apps" / app_id


def test_valid_package_passes_validation(env):
    out = env.ok("plugin", "validate", str(package(env.tmp / "src")))
    assert "demo" in out


def test_validation_names_every_problem(env):
    src = package(env.tmp / "src", schema=2, name="", web={"url": "ftp://x"}, icon="../up.png")
    r = env.run("plugin", "validate", str(src))
    assert r.returncode == 1
    for word in ("schema", "name", "web.url", "icon"):
        assert word in r.stderr


def test_folder_name_must_match_id(env):
    src = package(env.tmp / "src")
    src.rename(src.parent / "other")
    r = env.run("plugin", "validate", str(src.parent / "other"))
    # a source folder may be called anything ...
    assert r.returncode == 0
    # ... but a catalog folder must be named like the id
    (env.catalog / "other").mkdir()
    (env.catalog / "other" / "polaris-app.json").write_text(
        (src.parent / "other" / "polaris-app.json").read_text())
    assert listing(env) == {}


def test_reserved_ids_are_refused(env):
    for app_id in ("shell", "list", "plugin"):
        r = env.run("plugin", "validate", str(package(env.tmp / app_id, app_id)))
        assert r.returncode == 1, app_id


def test_referenced_files_must_be_plain_local_files(env):
    secret = env.tmp / "secret.txt"
    secret.write_text("x")
    src = package(env.tmp / "src", icon="icon.svg")
    assert env.run("plugin", "validate", str(src)).returncode == 1  # missing
    (src / "icon.svg").symlink_to(secret)
    assert env.run("plugin", "validate", str(src)).returncode == 1  # symlink


def test_install_copies_only_declared_files(env):
    src = package(env.tmp / "src", icon="icon.svg", files={"icon.svg": "<svg/>", "notes.txt": "private"})
    env.ok("plugin", "install", str(src))
    target = installed_dir(env)
    assert sorted(p.name for p in target.iterdir()) == ["icon.svg", "polaris-app.json"]
    app = listing(env)["demo"]
    assert app["custom"] is True
    assert app["icon"] == str(target / "icon.svg")
    assert app["version"] == "1.0.0"


def test_scripts_styles_and_native_commands_need_trust(env):
    cases = [
        package(env.tmp / "a", "a", files={"tv.js": "1"},
                web={"url": "https://a.example/", "scripts": ["tv.js"]}),
        package(env.tmp / "b", "b", files={"tv.css": "a{}"},
                web={"url": "https://b.example/", "styles": ["tv.css"]}),
        package(env.tmp / "c", "c", kind="native", native={"command": ["mpv"]}),
    ]
    for src in cases:
        r = env.run("plugin", "install", str(src))
        assert r.returncode == 1 and "--trust" in r.stderr, src.name
        assert not installed_dir(env, src.name).exists()
        env.ok("plugin", "install", str(src), "--trust")
        assert installed_dir(env, src.name).is_dir()


def test_install_does_not_silently_replace(env):
    env.manifest("demo")  # ships with the system
    src = package(env.tmp / "src")
    r = env.run("plugin", "install", str(src))
    assert r.returncode == 1 and "--replace" in r.stderr
    env.ok("plugin", "install", str(src), "--replace")
    assert listing(env)["demo"]["web"]["url"] == "https://demo.example/tv"
    env.ok("remove", "demo")  # removing the override brings the system app back
    assert listing(env)["demo"]["web"]["url"] == "https://demo.example/"


def test_pack_then_install_from_zip(env):
    src = package(env.tmp / "src", icon="icon.svg", files={"icon.svg": "<svg/>"})
    archive = env.tmp / "demo.polarisapp.zip"
    env.ok("plugin", "pack", str(src), "--output", str(archive))
    env.ok("plugin", "install", str(archive))
    assert listing(env)["demo"]["name"] == "Demo"


def test_hostile_archives_are_refused(env):
    manifest = (package(env.tmp / "src") / "polaris-app.json").read_text()
    for number, name in enumerate(("../evil", "/etc/evil", "a/b/c", "demo/../../evil")):
        archive = env.tmp / f"{number}.zip"
        with zipfile.ZipFile(archive, "w") as z:
            z.writestr("polaris-app.json", manifest)
            z.writestr(name, "x")
        assert env.run("plugin", "install", str(archive)).returncode == 1, name
    big = env.tmp / "big.zip"
    with zipfile.ZipFile(big, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("polaris-app.json", manifest)
        z.writestr("blob", b"0" * (20 * 1024 * 1024))
    assert env.run("plugin", "install", str(big)).returncode == 1
    assert not installed_dir(env).exists()
    assert not (env.tmp / "evil").exists()


def test_new_creates_a_package_that_validates(env):
    env.ok("plugin", "new", "my-tv", "--name", "Moje TV", "--url", "https://tv.example/",
           "--dir", str(env.tmp / "work"))
    src = env.tmp / "work" / "my-tv"
    env.ok("plugin", "validate", str(src))
    env.ok("plugin", "new", "mpv-app", "--name", "Video", "--flatpak", "io.mpv.Mpv",
           "--dir", str(env.tmp / "work"))
    env.ok("plugin", "validate", str(env.tmp / "work" / "mpv-app"))
    again = env.run("plugin", "new", "my-tv", "--name", "x", "--url", "https://x.example/",
                    "--dir", str(env.tmp / "work"))
    assert again.returncode == 1  # never overwrite somebody's work


def test_add_creates_a_package(env):
    app_id = env.ok("add", "--name", "Moje", "--url", "http://127.0.0.1:1/").strip()
    manifest = json.loads((installed_dir(env, app_id) / "polaris-app.json").read_text())
    assert manifest["schema"] == 1
    env.ok("plugin", "validate", str(installed_dir(env, app_id)))
    env.ok("remove", app_id)
    assert not installed_dir(env, app_id).exists()


def test_web_window_has_a_fixed_app_id_and_plugin_files_are_injected(env):
    env.fake("chromium")
    src = package(env.tmp / "src", files={"tv.js": "console.log(1)", "tv.css": "a{}"},
                  web={"url": "https://demo.example:8443/tv", "scripts": ["tv.js"], "styles": ["tv.css"]})
    env.ok("plugin", "install", str(src), "--trust")
    env.ok("demo")
    argv = env.spawns()[0]["argv"]
    assert "--class=polaris-demo" in argv
    extension = env.data / "polaris" / "extensions" / "demo"
    entry = json.loads((extension / "manifest.json").read_text())["content_scripts"][-1]
    assert entry["matches"] == ["https://demo.example/*", "https://*.demo.example/*"]
    assert (extension / entry["js"][0]).read_text() == "console.log(1)"
    assert (extension / entry["css"][0]).read_text() == "a{}"
    assert "world" not in entry and "all_frames" not in entry


def test_messages_follow_the_interface_language(env):
    r = env.run("nothing-here")
    assert "Neznámá" in r.stderr
    env.user_config({"ui": {"language": "en"}})
    r = env.run("nothing-here")
    assert "Unknown" in r.stderr
