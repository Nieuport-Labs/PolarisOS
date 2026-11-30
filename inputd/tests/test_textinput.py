import os
import socket

import pytest

from polaris_inputd import textinput

from helpers import run


def test_clean_text_accepts_unicode_and_rejects_control_chars():
    s = "Příliš žluťoučký kůň úpěl ďábelské ódy – \U0001d11e \U0001f600 -- $(rm -rf /)"
    assert textinput.is_safe_text(s)
    for bad in ["a\nb", "a\x00", "\x1b[A", "a\tb", "x\x7f", "\ud800", "a\u2028b", "\x9b"]:
        assert not textinput.is_safe_text(bad), repr(bad)
    assert not textinput.is_safe_text("")
    assert not textinput.is_safe_text("x" * 501)
    assert not textinput.is_safe_text(5)


def fake_wtype(tmp_path, body):
    fake = tmp_path / "wtype"
    fake.write_text("#!/bin/sh\n" + body + "\n")
    fake.chmod(0o755)
    return str(fake)


def test_wtype_reads_text_from_stdin_never_argv(tmp_path):
    log = tmp_path / "log"
    binary = fake_wtype(tmp_path, f'echo "$@" > {log}.argv\ncat > {log}\necho "$WAYLAND_DISPLAY" > {log}.env')
    typer = textinput.WtypeTyper(binary=binary, env={"WAYLAND_DISPLAY": "wayland-9", "PATH": os.environ["PATH"]})
    run(typer.type_text("-k Escape žluť"))
    assert (tmp_path / "log.argv").read_text().strip() == "-"
    assert log.read_text(encoding="utf-8") == "-k Escape žluť"
    assert (tmp_path / "log.env").read_text().strip() == "wayland-9"


def test_errors_are_reported(tmp_path):
    env = {"WAYLAND_DISPLAY": "w"}
    with pytest.raises(textinput.TypingError):
        run(textinput.WtypeTyper(binary=str(tmp_path / "missing"), env=env).type_text("a"))
    binary = fake_wtype(tmp_path, "exit 1")
    with pytest.raises(textinput.TypingError):
        run(textinput.WtypeTyper(binary=binary, env=env).type_text("a"))
    with pytest.raises(textinput.TypingError):
        run(textinput.WtypeTyper(binary=binary, env=env).type_text("a\nb"))


def test_hanging_wtype_is_killed(tmp_path):
    binary = fake_wtype(tmp_path, "exec sleep 30")
    typer = textinput.WtypeTyper(binary=binary, env={"WAYLAND_DISPLAY": "w", "PATH": os.environ["PATH"]},
                                 timeout=0.3)
    with pytest.raises(textinput.TypingError, match="timed out"):
        run(typer.type_text("a"), timeout=5)


def make_socket(path):
    s = socket.socket(socket.AF_UNIX)
    s.bind(str(path))
    return s


def test_wayland_display_discovery(tmp_path):
    env = {"XDG_RUNTIME_DIR": str(tmp_path)}
    assert textinput.find_wayland_display(env) is None
    (tmp_path / "wayland-5.lock").write_text("")
    (tmp_path / "wayland-7").write_text("not a socket")
    a = make_socket(tmp_path / "wayland-0")
    assert textinput.find_wayland_display(env) == "wayland-0"
    b = make_socket(tmp_path / "wayland-1")
    os.utime(tmp_path / "wayland-0", (1, 1))
    assert textinput.find_wayland_display(env) == "wayland-1"
    assert textinput.find_wayland_display({**env, "WAYLAND_DISPLAY": "wayland-0"}) == "wayland-0"
    # a stale environment value falls back to discovery
    assert textinput.find_wayland_display({**env, "WAYLAND_DISPLAY": "wayland-42"}) == "wayland-1"
    a.close()
    b.close()
