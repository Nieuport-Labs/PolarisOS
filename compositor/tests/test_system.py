"""Start-up, shutdown, configuration, IPC robustness, hotplug, polarisctl."""

import json
import os
import stat
import subprocess
import time

import pytest

from conftest import (BLACK, BLUE, BUILD, Compositor, assert_clean, inner_rect,
                      overscan, wait_until)


@pytest.mark.parametrize("config", [
    "{ this is not json",
    "[1,2,3]",
    "",
    {"overscan": "huge", "surround": 5},
    {"overscan": {"top": "10", "left": None}, "surround": {"mode": 3, "color": "x"}},
])
def test_broken_config_gives_defaults(compositor, config):
    c = compositor(config=config)
    state = c.ipc.request("get_state")
    assert state["overscan"] == overscan()
    assert state["surround"] == {"mode": "black", "color": "#2a1d14", "image": ""}


def test_config_option_and_partial_config(compositor, tmp_path):
    path = tmp_path / "other.json"
    path.write_text(json.dumps({"overscan": {"top": 25}, "unknown": {"x": 1}}))
    c = compositor(args=["--config", str(path)])
    assert c.ipc.request("get_state")["overscan"] == overscan(top=25)
    # the compositor never writes the configuration
    c.ipc.request("set_overscan", top=99)
    assert json.loads(path.read_text())["overscan"] == {"top": 25}


def test_environment_of_the_shell(compositor):
    c = compositor(env={"DISPLAY": ":55"})
    env = c.child_env
    assert env["POLARIS_SOCKET"] == str(c.runtime / "polaris-compositor.sock")
    assert env["WAYLAND_DISPLAY"].startswith("wayland-")
    assert env["DISPLAY"] != ":55"
    mode = os.stat(env["POLARIS_SOCKET"]).st_mode
    assert stat.S_ISSOCK(mode) and stat.S_IMODE(mode) == 0o600


@pytest.mark.parametrize("script, status", [
    ("exit 0", 0), ("exit 3", 3), ("kill -KILL $$", 137),
])
def test_exits_with_the_shell(tmp_path, script, status):
    c = Compositor(tmp_path, shell=["sh", "-c", script])
    assert c.process.wait(15) == status
    assert not (c.runtime / "polaris-compositor.sock").exists()


def test_missing_shell_command(tmp_path):
    c = Compositor(tmp_path, shell=["/no/such/program"])
    assert c.process.wait(15) == 127


def test_exit_with_clients_running(compositor):
    c = compositor(config={"overscan": overscan(10, 10, 10, 10)})
    c.home()
    c.client("a", "ff0000", "--dialog", "100x100:ffff00",
             "--popup", "5,5,50x50:00ff00", "--cursor", "00ffff")
    c.client("bar", "000000", "--layer", "0x50:ffff00")
    x = c.spawn(BUILD / "tests/xclient")
    x.wait("mapped", timeout=30)
    c.pointer("move", "10", "10")
    # terminate the compositor first, while everything is still connected
    c.process.terminate()
    assert c.process.wait(10) == 0


def test_shell_is_stopped_with_the_compositor(compositor):
    c = compositor()

    def shell_pids():
        done = subprocess.run(["cat", f"/proc/{c.process.pid}/task/"
                               f"{c.process.pid}/children"],
                              capture_output=True, text=True)
        return [int(p) for p in done.stdout.split()]

    pids = wait_until(shell_pids)
    assert c.stop() == 0
    for pid in pids:
        wait_until(lambda: not os.path.exists(f"/proc/{pid}/exe"))


def test_second_instance_does_not_take_over(compositor):
    c = compositor()
    other = subprocess.run([str(BUILD / "polaris-compositor"), "--", "true"],
                           env=c.env, capture_output=True, timeout=15)
    assert other.returncode == 1
    assert c.ipc.request("get_state")["ok"]


def test_ipc_survives_nonsense(compositor):
    c = compositor()
    ipc = c.connect()
    for data in [b"nonsense\n", b"[]\n", b"{}\n", b'{"cmd": 5}\n', b"\xff\xfe\n"]:
        ipc.send_raw(data)
        assert ipc.read()["ok"] is False, data
    assert ipc.request("set_overscan", top="ten")["ok"] is False
    # several requests in one packet, and one split in two
    ipc.send_raw(b'{"cmd":"get_state"}\n{"cmd":"list_windows"}\n{"cmd":')
    assert "output" in ipc.read() and "windows" in ipc.read()
    ipc.send_raw(b'"get_state"}\n')
    assert ipc.read()["ok"]
    # an endless line gets the connection dropped, not the compositor
    flood = c.connect()
    try:
        flood.send_raw(b"x" * 300000)
        assert flood.file.readline() == b""
    except OSError:
        pass
    # a subscriber that vanishes, and one that never reads
    gone = c.connect()
    gone.request("subscribe")
    gone.close()
    lazy = c.connect()
    lazy.request("subscribe")
    for i in range(4000):
        assert c.ipc.request("set_overscan", top=i % 40)["ok"]
    assert c.ipc.request("get_state")["ok"]


def test_polarisctl(compositor):
    c = compositor()

    def ctl(*args):
        return subprocess.run([str(BUILD / "polarisctl"), *args], env=c.child_env,
                              capture_output=True, text=True, timeout=10)

    done = ctl("get_state")
    assert done.returncode == 0 and json.loads(done.stdout)["output"]["width"] == 1280
    done = ctl("set_overscan", "top=10", "left=20", "right=0", "bottom=0")
    assert json.loads(done.stdout)["overscan"] == overscan(10, 0, 0, 20)
    done = ctl("set_surround", "mode=color", "color=#123456")
    assert json.loads(done.stdout)["surround"]["color"] == "#123456"
    assert ctl("set_calibration", "enabled=true").returncode == 0
    done = ctl("activate", "id=42")
    assert done.returncode == 1 and json.loads(done.stdout)["ok"] is False
    assert ctl("activate", "42").returncode == 2
    assert ctl().returncode == 2

    events = subprocess.Popen([str(BUILD / "polarisctl"), "subscribe"],
                              env=c.child_env, stdout=subprocess.PIPE, text=True)
    assert json.loads(events.stdout.readline())["ok"]
    ctl("set_calibration", "enabled=false")
    assert json.loads(events.stdout.readline())["event"] == "state"
    assert c.stop() == 0
    assert events.wait(10) == 0

    done = ctl("get_state")
    assert done.returncode == 2 and done.stderr


def test_output_hotplug(compositor):
    margins = overscan(40, 20, 30, 60)
    c = compositor(config={"overscan": margins})
    shell = c.home()
    c.client("app", "ff0000")
    bar = c.client("bar", "000000", "--layer", "0x50:ffff00")
    c.pointer("move", "10", "10")

    assert c.ipc.request("debug_output_remove")["ok"]
    shell.wait("output removed")
    bar.wait("close layer")
    state = c.ipc.request("get_state")
    assert state["output"] == {"width": 0, "height": 0}
    assert len(state["windows"]) == 2
    # everything keeps working without a screen
    c.ipc.request("home")
    c.ipc.request("set_overscan", top=50)
    c.ipc.request("set_calibration", enabled=True)
    c.ipc.request("set_calibration", enabled=False)
    c.pointer("move", "10", "10")
    c.key("-k", "Down")

    assert c.ipc.request("debug_output_add", width=1920, height=1080)["ok"]
    rect = inner_rect(overscan(50, 20, 30, 60), 1920, 1080)
    shell.wait("output added")
    shell.wait(f"output mode {rect[2]} {rect[3]} logical {rect[2]} {rect[3]}")
    shell.wait(f"configure main {rect[2]} {rect[3]}.*")
    image = c.wait_screen(lambda s: s.framed_surface_at(rect, BLUE))
    assert (image.width, image.height) == (1920, 1080)
    assert image.outside_is(rect, BLACK)


def test_second_output_takes_over(compositor):
    c = compositor()
    shell = c.home()
    # a second screen stays dark and invisible to clients
    assert c.ipc.request("debug_output_add", width=800, height=600)["ok"]
    time.sleep(0.3)
    assert c.ipc.request("get_state")["output"]["width"] == 1280
    assert "output added" not in shell.text()
    assert c.ipc.request("debug_output_remove")["ok"]
    shell.wait("configure main 800 600.*")
    c.wait_screen(lambda s: s.framed_surface_at((0, 0, 800, 600), BLUE))


def test_screen_smaller_than_the_minimum(compositor):
    c = compositor(config={"overscan": overscan(10, 10, 10, 10)},
                   args=["--mode", "600x300"])
    state = c.ipc.request("get_state")
    assert state["overscan"] == overscan()
    assert state["inner"] == {"width": 600, "height": 300}


def test_debug_commands_need_opt_in(compositor):
    c = compositor(env={"POLARIS_DEBUG_IPC": None})
    assert c.ipc.request("debug_output_remove")["ok"] is False
    assert c.ipc.request("get_state")["output"]["width"] == 1280


def test_nested_in_another_compositor(compositor, tmp_path):
    """How the README suggests trying it on a desktop; the host resizes the
    nested window, which must behave like a mode change."""
    host = compositor(config={"overscan": overscan(60, 80, 60, 80)})
    outer = host.child_env["WAYLAND_DISPLAY"]
    root = tmp_path / "nested"
    root.mkdir()
    nested = Compositor(root, config={"overscan": overscan(10, 20, 30, 40)}, env={
        "WLR_BACKENDS": "wayland",
        "WAYLAND_DISPLAY": str(host.runtime / outer),
    }).start()
    try:
        shell = nested.home()
        # the nested screen is as large as the host's visible area
        shell.wait("configure main 1060 560.*")
        host.wait_screen(
            lambda s: s.framed_surface_at((80 + 40, 60 + 10, 1060, 560), BLUE))
        host.ipc.request("set_overscan", top=0, right=0, bottom=0, left=0)
        shell.wait("configure main 1220 680.*")
        host.wait_screen(lambda s: s.framed_surface_at((40, 10, 1220, 680), BLUE))
    finally:
        assert_clean(nested, nested.stop())
