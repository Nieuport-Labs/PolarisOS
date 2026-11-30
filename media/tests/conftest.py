import io
import json
import os
import sys
from pathlib import Path

import pytest

MEDIA = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(MEDIA / "lib"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.dont_write_bytecode = True

import fake_servers  # noqa: E402


class Result:
    def __init__(self, code, out, err):
        self.code, self.out, self.err = code, out, err

    def json(self):
        return json.loads(self.out)


@pytest.fixture(autouse=True)
def env(tmp_path, monkeypatch):
    """A private home for every test."""
    for name in ("CONFIG", "CACHE", "DATA", "STATE"):
        monkeypatch.setenv(f"XDG_{name}_HOME", str(tmp_path / name.lower()))
    runtime = tmp_path / "run"
    runtime.mkdir(mode=0o700)
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(runtime))
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("POLARIS_MEDIA_TIMEOUT", "2")
    monkeypatch.setenv("POLARIS_PLEX_TV_URL", "http://127.0.0.1:9")
    monkeypatch.setenv("POLARIS_PLEX_CLIENTS_URL", "http://127.0.0.1:9")
    monkeypatch.setenv("POLARIS_PLEX_POLL", "0.02")
    for name in ("POLARIS_SOCKET", "POLARIS_MEDIA_CACHE_MB", "POLARIS_CATALOG_DIRS",
                 "POLARIS_SHARE_DIR", "POLARIS_WEBAPPS_LIB", "WAYLAND_DISPLAY"):
        monkeypatch.delenv(name, raising=False)
    return tmp_path


@pytest.fixture
def run(monkeypatch, capsys):
    from polaris_media import cli

    def call(*argv, stdin=""):
        capsys.readouterr()
        monkeypatch.setattr(sys, "stdin", io.StringIO(stdin))
        code = cli.main([str(a) for a in argv])
        out = capsys.readouterr()
        return Result(code, out.out, out.err)

    return call


@pytest.fixture
def servers():
    made = []

    def make(cls, *args, **kwargs):
        server = cls(*args, **kwargs)
        made.append(server)
        return server

    yield make
    for server in made:
        server.stop()


@pytest.fixture
def signed_in(run, servers):
    """Add and sign in to a fake Emby/Jellyfin server; returns (fake, id)."""

    def make(kind="jellyfin", **kwargs):
        fake = servers(fake_servers.MediaBrowser, kind, **kwargs)
        added = run("add", "--type", kind, "--url", fake.url)
        assert added.code == 0, added.err
        server_id = added.out.strip()
        login = run("login", server_id, "--user", "alice", stdin=fake.password + "\n")
        assert login.code == 0, login.err
        return fake, server_id

    return make


@pytest.fixture
def plex(run, servers):
    def make(**kwargs):
        fake = servers(fake_servers.Plex, **kwargs)
        added = run("add", "--type", "plex", "--url", fake.url)
        assert added.code == 0, added.err
        server_id = added.out.strip()
        login = run("login", server_id, "--token", stdin=fake.token + "\n")
        assert login.code == 0, login.err
        return fake, server_id

    return make


def every_file(root):
    for base, _, names in os.walk(root):
        for name in names:
            yield Path(base) / name


def set_language(env, language):
    path = env / "config" / "polaris" / "config.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"ui": {"language": language}}))
