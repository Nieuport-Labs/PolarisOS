"""Downloading Brave into the user's home ("polaris-launch engine ...")."""
import hashlib
import io
import json
import threading
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from conftest import FAKE_BROWSER

NAME = "brave-browser-1.2.3-linux-amd64.zip"


def make_zip(extra=()):
    data = io.BytesIO()
    with zipfile.ZipFile(data, "w") as z:
        for name, content, mode in [("brave", FAKE_BROWSER, 0o755),
                                    ("resources.pak", "x", 0o644), *extra]:
            info = zipfile.ZipInfo(name)
            info.external_attr = (0o100000 | mode) << 16 if mode < 0o100000 else mode << 16
            z.writestr(info, content)
    return data.getvalue()


class Release:
    """A stand-in for the GitHub release API and its download."""

    def __init__(self):
        self.zip = make_zip()
        self.digest = None      # None = the right one
        self.size = None        # None = the right one
        self.tag = "v1.2.3"
        release = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_GET(self):
                if self.path == "/latest":
                    digest = release.digest or hashlib.sha256(release.zip).hexdigest()
                    body = json.dumps({"tag_name": release.tag, "assets": [
                        {"name": "brave-origin-1.2.3-linux-amd64.zip", "size": 1,
                         "digest": "sha256:" + "0" * 64,
                         "browser_download_url": release.url + "/wrong"},
                        {"name": NAME, "size": release.size or len(release.zip),
                         "digest": "sha256:" + digest,
                         "browser_download_url": f"{release.url}/{NAME}"}]}).encode()
                elif self.path == f"/{NAME}":
                    body = release.zip
                else:
                    self.send_error(404)
                    return
                self.send_response(200)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()


@pytest.fixture
def release():
    r = Release()
    yield r
    r.server.shutdown()


def install(env, release):
    return env.run("engine", "install", "brave", POLARIS_BRAVE_API=release.url + "/latest")


def status(env):
    return json.loads(env.ok("engine", "status", "--json"))


def home(env):
    return env.data / "polaris" / "browsers" / "brave"


def test_nothing_installed(env):
    assert status(env)["brave"] == {"installed": False, "source": "", "version": "",
                                    "progress": -1}


def test_install_puts_brave_into_the_home_directory(env, release):
    r = install(env, release)
    assert r.returncode == 0, r.stderr
    assert (home(env) / "brave").stat().st_mode & 0o111
    assert status(env)["brave"] == {"installed": True, "source": "user", "version": "1.2.3",
                                    "progress": -1}
    assert not list((env.data / "polaris" / "browsers").glob(".*"))  # nothing left behind


def test_downloaded_brave_is_preferred_automatically(env, release):
    env.fake("chromium")
    assert install(env, release).returncode == 0
    env.manifest("a")
    env.ok("a")
    assert env.spawns()[0]["argv"][0] == str(home(env) / "brave")


def test_chromium_can_still_be_chosen(env, release):
    env.fake("chromium")
    assert install(env, release).returncode == 0
    env.user_config({"browser": {"engine": "chromium"}})
    env.manifest("a")
    env.ok("a")
    assert env.spawns()[0]["argv"][0].endswith("/chromium")


def test_wrong_checksum_installs_nothing(env, release):
    release.digest = "1" * 64
    r = install(env, release)
    assert r.returncode == 1 and "SHA-256" in r.stderr
    assert not status(env)["brave"]["installed"]
    assert not list((env.data / "polaris" / "browsers").iterdir())


@pytest.mark.parametrize("name,mode", [("../escape", 0o644), ("/abs", 0o644),
                                       ("link", 0o120777)])
def test_unsafe_archive_entries_are_refused(env, release, name, mode):
    release.zip = make_zip([(name, "/etc/passwd", mode)])
    assert install(env, release).returncode == 1
    assert not status(env)["brave"]["installed"]
    assert not (env.data / "polaris" / "escape").exists()


def test_too_little_space_is_said_before_downloading(env, release):
    release.size = 10 ** 15
    r = install(env, release)
    assert r.returncode == 1 and ("místa" in r.stderr or "space" in r.stderr)


def test_installing_again_updates(env, release):
    assert install(env, release).returncode == 0
    release.tag = "v1.2.4"
    assert install(env, release).returncode == 0
    assert status(env)["brave"]["version"] == "1.2.4"


def test_failed_update_keeps_the_old_one(env, release):
    assert install(env, release).returncode == 0
    release.tag, release.digest = "v1.2.4", "1" * 64
    assert install(env, release).returncode == 1
    assert status(env)["brave"]["version"] == "1.2.3"


def test_uninstall_keeps_profiles(env, release):
    assert install(env, release).returncode == 0
    profile = env.data / "polaris" / "profiles" / "brave" / "a"
    profile.mkdir(parents=True)
    env.ok("engine", "uninstall", "brave")
    assert not status(env)["brave"]["installed"] and profile.is_dir()


def test_a_system_brave_is_reported_and_not_removed(env):
    env.fake("brave")
    assert status(env)["brave"]["source"] == "system"
    assert env.run("engine", "uninstall", "brave").returncode == 1


def test_unreachable_server_is_one_sentence(env):
    r = env.run("engine", "install", "brave", POLARIS_BRAVE_API="http://127.0.0.1:1/latest")
    assert r.returncode == 1
    assert len(r.stderr.strip().splitlines()) == 1 and "Traceback" not in r.stderr


def test_only_brave_can_be_downloaded(env):
    assert env.run("engine", "install", "netscape").returncode == 1
