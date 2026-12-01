"""device.json: the picture settings shared by all accounts (docs/ACCOUNTS.md, 9)."""
import json

import pytest

from conftest import (BLACK, BLUE, CYAN, MAGENTA, inner_rect, overscan)

USER = overscan(top=10, right=10, bottom=10, left=10)
DEVICE = overscan(top=40, right=20, bottom=30, left=60)


def start(compositor, tmp_path, device, config=None):
    path = tmp_path / "device.json"
    if device is not None:
        path.write_text(device if isinstance(device, str) else json.dumps(device))
    c = compositor(config=config or {"overscan": USER,
                                     "surround": {"mode": "color", "color": "#00ffff"}},
                   env={"POLARIS_DEVICE_CONFIG": str(path)})
    c.home()
    return c


def test_device_sections_win_over_the_user_config(compositor, tmp_path):
    c = start(compositor, tmp_path,
              {"version": 1, "overscan": DEVICE,
               "surround": {"mode": "color", "color": "#ff00ff", "image": ""}})
    image = c.wait_screen(lambda s: s.framed_surface_at(inner_rect(DEVICE), BLUE))
    assert image.outside_is(inner_rect(DEVICE), MAGENTA)
    state = c.ipc.request("get_state")
    assert state["overscan"] == DEVICE


def test_a_section_replaces_the_whole_section(compositor, tmp_path):
    # missing margins mean zero, a missing colour or mode means the default
    c = start(compositor, tmp_path, {"version": 1, "overscan": {"top": 50}, "surround": {}})
    c.wait_screen(lambda s: s.framed_surface_at(inner_rect(overscan(top=50)), BLUE))
    state = c.ipc.request("get_state")
    assert state["overscan"] == overscan(top=50)
    assert state["surround"]["mode"] == "black"


def test_absent_sections_keep_the_user_config(compositor, tmp_path):
    c = start(compositor, tmp_path, {"version": 1, "overscan": DEVICE})
    image = c.wait_screen(lambda s: s.framed_surface_at(inner_rect(DEVICE), BLUE))
    assert image.outside_is(inner_rect(DEVICE), CYAN)


@pytest.mark.parametrize("device", [None, "", "{broken", "[1]", {"overscan": DEVICE},
                                    {"version": 2, "overscan": DEVICE},
                                    {"version": "1", "overscan": DEVICE},
                                    {"version": 1, "overscan": 5, "surround": "x"}])
def test_unusable_device_file_changes_nothing(compositor, tmp_path, device):
    c = start(compositor, tmp_path, device)
    image = c.wait_screen(lambda s: s.framed_surface_at(inner_rect(USER), BLUE))
    assert image.outside_is(inner_rect(USER), CYAN)


def test_changes_at_run_time_still_apply(compositor, tmp_path):
    c = start(compositor, tmp_path, {"version": 1, "overscan": DEVICE})
    assert c.ipc.request("set_overscan", top=0, right=0, bottom=0, left=0)["ok"]
    c.wait_screen(lambda s: s.framed_surface_at((0, 0, 1280, 720), BLUE))
