"""play: the web client deep link, started through the real polaris_launch library."""
import json
import subprocess
import time
from pathlib import Path

import pytest

from conftest import MEDIA, set_language

WEBAPPS = MEDIA.parent / "webapps"


@pytest.fixture
def browser(env, monkeypatch):
    """A fake chromium which records its arguments; returns a function reading them."""
    bin_dir = env / "bin"
    bin_dir.mkdir()
    log = env / "argv"
    script = bin_dir / "chromium"
    script.write_text(f'#!/bin/sh\nprintf "%s\\n" "$@" > "{log}.tmp"\n'
                      f'mv "{log}.tmp" "{log}"\n')
    script.chmod(0o755)
    monkeypatch.setenv("PATH", f"{bin_dir}:/usr/bin")
    monkeypatch.setenv("POLARIS_WEBAPPS_LIB", str(WEBAPPS / "lib"))
    monkeypatch.setenv("POLARIS_CATALOG_DIRS", str(WEBAPPS / "apps"))

    def argv():
        deadline = time.monotonic() + 5
        while not log.exists() and time.monotonic() < deadline:
            time.sleep(0.02)
        lines = log.read_text().splitlines()
        log.unlink()
        return lines

    return argv


def test_jellyfin_deep_link(run, signed_in, browser):
    jelly, server_id = signed_in()
    run("refresh")
    result = run("play", f"{server_id}.e1", "--json")
    assert result.code == 0, result.err
    assert result.json() == {"app": "jellyfin", "opened": "details", "resumes": True}
    argv = browser()
    assert argv[-2:] == ["--kiosk", f"{jelly.url}/web/index.html#/details?id=e1"
                                    f"&serverId={jelly.server_id}"]
    assert "--class=polaris-jellyfin" in argv
    assert not any(jelly.token in a for a in argv)
    # the extension signs the web client in and presses "Resume" for this title
    extension = next(a for a in argv if a.startswith("--load-extension=")).split("=", 1)[1]
    text = Path(extension.split(",")[0], "media-config.js").read_text()
    config = json.loads(text.split("=", 1)[1].strip().rstrip(";"))
    assert config["play"]["item"] == "e1"
    assert config["servers"][0]["token"] == jelly.token


def test_old_jellyfin_deep_link(run, signed_in, browser):
    jelly, server_id = signed_in(legacy=True)
    run("refresh")
    assert run("play", f"{server_id}.m1").code == 0
    assert browser()[-1].startswith(f"{jelly.url}/web/index.html#!/details?id=m1&")


def test_emby_deep_link(run, signed_in, browser):
    emby, server_id = signed_in("emby")
    run("refresh")
    assert run("play", f"{server_id}.m1").code == 0
    argv = browser()
    assert argv[-1] == f"{emby.url}/web/index.html#!/item?id=m1&serverId={emby.server_id}"
    assert "--class=polaris-emby" in argv


def test_plex_deep_link_uses_the_catalog_web_client(run, plex, browser):
    server, server_id = plex()
    run("refresh")
    assert run("play", f"{server_id}.101").code == 0
    argv = browser()
    assert argv[-1] == (f"https://app.plex.tv/desktop/#!/server/{server.machine}/details"
                        "?key=%2Flibrary%2Fmetadata%2F101")
    assert "--class=polaris-plex" in argv


def test_play_records_recent_and_keeps_catalog(env, run, signed_in, browser):
    _, server_id = signed_in()
    run("refresh")
    run("play", f"{server_id}.m1")
    browser()
    recent = json.loads((env / "state" / "polaris" / "recent.json").read_text())
    assert "jellyfin" in recent
    assert not (env / "config" / "polaris" / "webapps.json").exists()


@pytest.mark.parametrize("item", [
    "jellyfin-1.nope", "nope.m1", "../../etc/passwd", "jellyfin-1.../x", "", "jellyfin-1",
    "jellyfin-1.m1.json"])
def test_unknown_or_hostile_id(run, signed_in, browser, item):
    signed_in()
    run("refresh")
    result = run("play", item)
    assert result.code == 1 and len(result.err.strip().splitlines()) == 1


def test_missing_launcher(run, signed_in, monkeypatch, env):
    _, server_id = signed_in()
    run("refresh")
    set_language(env, "en")
    monkeypatch.setenv("POLARIS_WEBAPPS_LIB", str(env / "nowhere"))
    result = run("play", f"{server_id}.m1")
    assert result.code == 1 and "polaris-launch" in result.err


def running_app(env, monkeypatch, closes):
    """A running jellyfin web app and a fake compositor."""
    from polaris_media import play
    ipc, process = play.launcher_modules()[2:4]
    child = subprocess.Popen(["sleep", "30"], start_new_session=True)
    process.record("jellyfin", child.pid)
    windows = [{"id": 5, "pid": child.pid, "app_id": "polaris-jellyfin", "home": False}]
    calls = []

    def request(command, **params):
        calls.append((command, params))
        if command == "close" and closes:
            child.kill()
            child.wait()
            windows.clear()
        return {"ok": True, "windows": list(windows)}

    monkeypatch.setattr(ipc, "request", request)
    monkeypatch.setenv("POLARIS_MEDIA_CLOSE_TIMEOUT", "0.5")
    return child, calls


def test_running_app_is_restarted_at_the_item(env, run, signed_in, browser, monkeypatch):
    _, server_id = signed_in()
    run("refresh")
    child, calls = running_app(env, monkeypatch, closes=True)
    result = run("play", f"{server_id}.m1")
    assert result.code == 0, result.err
    assert ("close", {"id": 5}) in calls
    assert "details?id=m1" in browser()[-1]


def test_running_app_which_will_not_close(env, run, signed_in, browser, monkeypatch):
    _, server_id = signed_in()
    run("refresh")
    child, calls = running_app(env, monkeypatch, closes=False)
    try:
        result = run("play", f"{server_id}.m1")
        assert result.code == 1 and "běží" in result.err
        assert ("activate", {"id": 5}) in calls
        assert not (env / "argv").exists()
    finally:
        child.kill()
        child.wait()
