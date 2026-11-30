"""`connect`: the one command a user runs to add a server, sign in and fetch."""
import getpass
import io
import os
import pty
import select
import sys
import time

import pytest

from conftest import MEDIA, set_language
from fake_servers import MediaBrowser


class Terminal(io.StringIO):
    def isatty(self):
        return True


@pytest.fixture
def typing(monkeypatch):
    """A terminal on which the user types a name and a password."""
    from polaris_media import cli
    prompts = []

    def call(capsys, argv, name, password):
        monkeypatch.setattr(sys, "stdin", Terminal(name + "\n"))

        def ask(prompt="", stream=None):
            prompts.append(prompt)
            return password

        monkeypatch.setattr(getpass, "getpass", ask)
        capsys.readouterr()
        code = cli.main(argv)
        out = capsys.readouterr()
        return code, out.out, out.err

    call.prompts = prompts
    return call


@pytest.mark.parametrize("kind", ["emby", "jellyfin"])
def test_connect_prompts_signs_in_and_fetches(run, servers, typing, capsys, kind):
    fake = servers(MediaBrowser, kind)
    code, out, err = typing(capsys, ["connect", fake.url], "alice", fake.password)
    assert code == 0, err
    assert len(typing.prompts) == 1
    assert fake.password not in out + err and fake.token not in out + err
    assert f"{kind}-1" in out and "2" in out
    assert run("list", "--json").json()[0]["type"] == kind
    assert len(run("continue", "--json", "--no-refresh").json()["items"]) == 2


def test_connect_again_reuses_the_server(run, servers, typing, capsys):
    fake = servers(MediaBrowser, "emby")
    code, _, err = typing(capsys, ["connect", fake.url], "alice", "wrong-SECRET")
    assert code == 1 and "401" in err and "wrong-SECRET" not in err
    assert len(err.strip().splitlines()) == 1
    code, _, err = typing(capsys, ["connect", fake.url + "/"], "alice", fake.password)
    assert code == 0, err
    assert [s["id"] for s in run("list", "--json").json()] == ["emby-1"]


def test_cancelled_password_prompt(run, servers, monkeypatch):
    fake = servers(MediaBrowser, "emby")

    def cancelled(prompt="", stream=None):
        raise EOFError

    monkeypatch.setattr(getpass, "getpass", cancelled)
    from polaris_media import cli
    monkeypatch.setattr(sys, "stdin", Terminal(""))
    assert cli.main(["connect", fake.url, "--user", "alice"]) == 1
    assert not any(r.method == "POST" for r in fake.requests)


def test_connect_without_terminal(run, servers):
    fake = servers(MediaBrowser, "emby")
    assert run("connect", fake.url, stdin=fake.password).code == 1  # nobody to ask
    assert run("connect", fake.url, "--user", "alice", stdin=fake.password + "\n").code == 0


def test_connect_reports_a_failed_first_fetch(run, servers):
    fake = servers(MediaBrowser, "emby")
    fake.route("GET", "/emby/Users/user1/Items/Resume", lambda r: (500, b"x"))
    result = run("connect", fake.url, "--user", "alice", stdin=fake.password)
    assert result.code == 1 and "500" in result.err and fake.token not in result.err


def test_connect_names_the_step_and_status(env, run, servers):
    set_language(env, "en")
    fake = servers(MediaBrowser, "emby")
    fake.route("POST", "/emby/Users/AuthenticateByName", lambda r: (503, b"secret body"))
    result = run("connect", fake.url, "--user", "alice", stdin="pw-SECRET")
    assert result.code == 1
    assert "503" in result.err and "Sign-in" in result.err
    assert "SECRET" not in result.err and "secret body" not in result.err


def test_connect_unreachable_or_foreign_address(run, servers):
    result = run("connect", "http://127.0.0.1:9", "--user", "a", stdin="x")
    assert result.code == 1 and "nedostupn" in result.err
    nothing = servers(MediaBrowser, "emby")
    nothing.routes.clear()
    result = run("connect", nothing.url, "--user", "a", stdin="x")
    assert result.code == 1 and "404" in result.err


def test_real_terminal_does_not_echo_the_password(run, servers):
    fake = servers(MediaBrowser, "emby")
    pid, terminal = pty.fork()
    if pid == 0:
        program = str(MEDIA / "bin" / "polaris-media")
        os.execv(sys.executable, [sys.executable, program, "connect", fake.url])
    screen = bytearray()

    def read_until(marker):
        deadline = time.monotonic() + 15
        while marker not in screen and time.monotonic() < deadline:
            if select.select([terminal], [], [], 0.1)[0]:
                try:
                    chunk = os.read(terminal, 1024)
                except OSError:
                    break
                if not chunk:
                    break
                screen.extend(chunk)
        assert marker in screen, screen.decode(errors="replace")

    read_until("jméno: ".encode())
    os.write(terminal, b"alice\n")
    read_until(b"Heslo: ")
    time.sleep(0.2)  # getpass switches echo off before printing its prompt
    os.write(terminal, fake.password.encode() + b"\n")
    read_until(b"polaris-media continue.")
    assert os.waitstatus_to_exitcode(os.waitpid(pid, 0)[1]) == 0
    assert fake.password.encode() not in screen and fake.token.encode() not in screen
    assert len(run("continue", "--json", "--no-refresh").json()["items"]) == 2
