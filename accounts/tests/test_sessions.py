import json
import os
import subprocess
import tomllib

import pytest

from fakes import write_session
from polaris_accounts import cli, greetd_config, session_ctl, session_run, sessions
from polaris_accounts.system import RealSystem, SystemError_


def test_listing(env):
    wayland = env.paths.wayland_dirs[0]
    write_session(wayland, "hidden", "Name=H\nExec=sh\nHidden=true\n")
    write_session(wayland, "nodisplay", "Name=N\nExec=sh\nNoDisplay=true\n")
    write_session(wayland, "missing", "Name=M\nExec=sh\nTryExec=/nonexistent/x\n")
    write_session(wayland, "noexec", "Name=E\n")
    write_session(wayland, "bad name", "Name=B\nExec=sh\n")
    write_session(wayland, "badquote", 'Name=Q\nExec=sh "unterminated\n')
    write_session(wayland, "hyprland",
                  "Name=Hyprland\nName[cs]=Dlaždice\nComment[cs]=Správce oken\n"
                  "Exec=sh\n\n[Desktop Action x]\nName=Other\nExec=reboot\n")
    with open(os.path.join(wayland, "binary.desktop"), "wb") as f:
        f.write(b"\xff\xfe\x00")
    found = sessions.listing(env.paths)
    assert [s["id"] for s in found] == ["polaris", "hyprland", "plasma", "openbox"]
    assert found[0] == {"id": "polaris", "name": "PolarisOS", "comment": "",
                        "type": "wayland", "supported": True, "reason": "",
                        "overscan": True, "default": True, "desktop_names": ["Polaris"]}
    assert found[1]["name"] == "Dlaždice" and found[1]["comment"] == "Správce oken"
    assert not any(s["overscan"] for s in found[1:])
    assert found[-1]["type"] == "x11" and not found[-1]["supported"] and found[-1]["reason"]


@pytest.mark.parametrize("line,argv", [
    ("startplasma-wayland", ["startplasma-wayland"]),
    ('env "A B=c d" prog --x', ["env", "A B=c d", "prog", "--x"]),
    ('prog "a\\\\$b" %U %f --y=%c 100%%', ["prog", "a$b", "--y=", "100%"]),
    ("prog ; reboot", ["prog", ";", "reboot"]),
    ("", None), ('"x', None), ("%U", None),
])
def test_exec_parsing(line, argv):
    assert sessions.parse_exec(line) == argv


def test_session_run_execs_without_shell(env):
    ran = []
    session_run.run("plasma", env.paths, lambda f, a, e: ran.append((f, a, e)),
                    {"PATH": os.environ["PATH"]})
    file, argv, environ = ran[0]
    assert argv == ["sh", "-c", "true"] and file == "sh"
    assert environ["XDG_SESSION_TYPE"] == "wayland"
    assert environ["XDG_SESSION_DESKTOP"] == "plasma"


@pytest.mark.parametrize("ident", ["nope", "openbox", "../polaris", ""])
def test_session_run_falls_back_to_polaris(env, ident):
    ran = []
    session_run.run(ident, env.paths, lambda f, a, e: ran.append(e), {})
    assert ran[0]["XDG_SESSION_DESKTOP"] == "polaris"
    assert ran[0]["XDG_CURRENT_DESKTOP"] == "Polaris"


def test_session_run_falls_back_when_exec_fails(env):
    tried = []

    def execute(file, argv, environ):
        tried.append(environ["XDG_SESSION_DESKTOP"])
        if len(tried) == 1:
            raise OSError("gone")

    session_run.run("plasma", env.paths, execute, {})
    assert tried == ["plasma", "polaris"]


def test_session_run_nothing_to_start(env):
    os.unlink(os.path.join(env.paths.wayland_dirs[0], "polaris.desktop"))
    with pytest.raises(SystemExit):
        session_run.run("nope", env.paths, lambda *a: None, {})


def test_logout_and_switch():
    ran = []

    def runner(argv, **kwargs):
        ran.append(argv)
        return subprocess.CompletedProcess(argv, 0)

    for command in ("logout", "switch"):
        assert session_ctl.main([command], {"XDG_SESSION_ID": "c3"}, runner) == 0
    assert ran == [["/usr/bin/loginctl", "terminate-session", "c3"]] * 2


@pytest.mark.parametrize("value", [None, "", "1 2", "-a", "../1"])
def test_logout_without_session(value, capsys):
    environ = {} if value is None else {"XDG_SESSION_ID": value}
    assert session_ctl.main(["logout"], environ, lambda *a, **k: 1 / 0) == 1
    assert capsys.readouterr().err


# --- greetd configuration -------------------------------------------------

def config(env):
    return tomllib.loads(greetd_config.render(env.service))


def test_config_without_autologin(family):
    parsed = config(family)
    assert parsed["general"]["service"] == "polaris-login"
    assert parsed["default_session"]["user"] == "greeter"
    assert parsed["default_session"]["service"] == "greetd"
    assert "initial_session" not in parsed


def test_config_with_autologin(family):
    family.ok(0, op="set_session", id="anna", session="plasma")
    family.ok(0, op="set_autologin", id="anna")
    assert config(family)["initial_session"] == {
        "user": "anna", "command": "/usr/bin/polaris-session-run plasma"}


@pytest.mark.parametrize("value", [
    '{"autologin": "root"}', '{"autologin": "greeter"}', '{"autologin": "ghost"}',
    '{"autologin": "a\\"\\n[default_session]\\nuser=\\"root"}', "junk", "[]",
])
def test_config_ignores_bad_autologin(family, value):
    with open(family.paths.login, "w") as f:
        f.write(value)
    parsed = config(family)
    assert "initial_session" not in parsed
    assert parsed["default_session"]["user"] == "greeter"


def test_config_written_atomically(family, tmp_path):
    target = tmp_path / "run" / "greetd.toml"
    greetd_config.write(family.service, str(target))
    assert tomllib.loads(target.read_text())
    assert os.stat(target).st_mode & 0o777 == 0o644


# --- real command lines ---------------------------------------------------

def test_real_commands_use_argument_arrays():
    ran = []

    def runner(argv, **kwargs):
        ran.append((argv, kwargs))
        return subprocess.CompletedProcess(argv, 0)

    system = RealSystem(runner)
    system.add_user("anna", ["polaris-users", "polaris-child"], 1005)
    system.delete_user("anna", True)
    system.delete_user("anna", False)
    system.set_group("anna", "polaris-admin", True)
    system.set_group("anna", "polaris-admin", False)
    assert [a for a, _ in ran] == [
        ["/usr/bin/useradd", "--create-home", "--user-group", "--shell", "/usr/bin/bash",
         "--key", "UID_MIN=1005", "--groups", "polaris-users,polaris-child", "--", "anna"],
        ["/usr/bin/userdel", "--remove", "--", "anna"],
        ["/usr/bin/userdel", "--", "anna"],
        ["/usr/bin/gpasswd", "--add", "anna", "polaris-admin"],
        ["/usr/bin/gpasswd", "--delete", "anna", "polaris-admin"],
    ]
    for _, kwargs in ran:
        assert not kwargs.get("shell")
        assert kwargs["env"] == {"PATH": "/usr/bin", "LC_ALL": "C"}


@pytest.mark.parametrize("name", ["", "-r", "a b", "Root", "a;b", "a\n", "x" * 33])
def test_real_system_refuses_odd_names(name):
    system = RealSystem(lambda *a, **k: pytest.fail("must not run"))
    with pytest.raises(SystemError_):
        system.add_user(name, [], 1000)
    with pytest.raises(SystemError_):
        system.delete_user(name, True)


def test_real_command_failure():
    system = RealSystem(lambda argv, **k: subprocess.CompletedProcess(argv, 9))
    with pytest.raises(SystemError_):
        system.add_user("anna", [], 1000)


def test_real_active_detection():
    system = RealSystem()
    assert system.is_active(os.getuid()) is True
    assert system.is_active(54321) is False


# --- command line client --------------------------------------------------

def test_cli_reads_request_from_stdin(monkeypatch, capsys):
    import io
    seen = []
    monkeypatch.setattr(cli.client, "call",
                        lambda request, path=None: seen.append(request) or {"ok": True})
    monkeypatch.setattr("sys.stdin", io.StringIO('{"op":"set_pin","pin":"1111"}'))
    assert cli.main(["request"]) == 0
    assert cli.main(["list"]) == 0
    assert seen == [{"op": "set_pin", "pin": "1111"}, {"op": "list"}]
    monkeypatch.setattr("sys.stdin", io.StringIO("nonsense 2222"))
    capsys.readouterr()
    assert cli.main(["request"]) == 1
    out = capsys.readouterr().out
    assert json.loads(out)["error"] == "bad_request" and "2222" not in out
