"""The hot corner and layer surfaces used by the on-screen keyboard."""

import time

import pytest

from conftest import BLACK, CYAN, RED, WHITE, YELLOW, overscan, wait_until

MARGINS = overscan(top=40, right=20, bottom=30, left=60)
RECT = (60, 40, 1200, 650)

# absolute positions in a 1000x1000 space that spans the visible area
TOP_LEFT = ("abs", "0", "0", "1000", "1000")
TOP_RIGHT = ("abs", "1000", "0", "1000", "1000")
MIDDLE = ("abs", "500", "500", "1000", "1000")


def setup(compositor, config=None, env=None):
    c = compositor(config=config, env={"POLARIS_CURSOR_TIMEOUT": "0", **(env or {})})
    shell = c.home()
    app = c.client("app", "ff0000")
    app.wait("kbd-enter main")
    events = c.connect()
    events.request("subscribe")
    return c, shell, app, events


def active(c):
    return next(w["app_id"] for w in c.windows() if w["active"])


def overviews(events, seconds=1.6):
    """The overview events that arrive within this time."""
    time.sleep(seconds)
    events.send_raw(b'{"cmd": "get_state"}\n')
    found = []
    while True:
        message = events.read()
        if "ok" in message:
            return found
        if message.get("event") == "overview":
            found.append(message)


def test_resting_in_the_corner_opens_the_overview(compositor):
    c, shell, app, events = setup(compositor)
    app_id = c.window("app")["id"]
    started = time.monotonic()
    c.pointer(*TOP_LEFT)
    event = events.event("overview")
    assert 0.8 <= time.monotonic() - started < 3
    assert event["from"] == app_id
    # the shell is brought forward a moment after the event, so it has its overview ready
    wait_until(lambda: active(c) == "polaris-shell")


def test_overview_from_the_shell_has_no_origin(compositor):
    c, shell, app, events = setup(compositor)
    c.ipc.request("home")
    c.pointer(*TOP_LEFT)
    assert events.event("overview")["from"] is None


def test_the_corner_works_with_relative_motion(compositor):
    c, shell, app, events = setup(compositor)
    c.pointer("move", "100", "100", "sleep", "50", "move", "-5000", "-5000")
    events.event("overview")


def test_leaving_the_corner_cancels(compositor):
    c, shell, app, events = setup(compositor)
    c.pointer(*TOP_LEFT, "sleep", "400", *MIDDLE)
    assert overviews(events) == []
    assert active(c) == "app"
    # the next visit starts from zero again
    c.pointer(*TOP_LEFT, "sleep", "500", *MIDDLE, "sleep", "50", *TOP_LEFT,
              "sleep", "500", *MIDDLE)
    assert overviews(events) == []


def test_no_second_trigger_until_the_pointer_leaves(compositor):
    c, shell, app, events = setup(compositor)
    c.pointer(*TOP_LEFT)
    events.event("overview")
    wait_until(lambda: active(c) == "polaris-shell")
    c.ipc.request("activate", id=c.window("app")["id"])
    c.pointer("move", "2", "2", "sleep", "100", "move", "-1", "-1")
    assert overviews(events) == []
    assert active(c) == "app"
    c.pointer(*MIDDLE, "sleep", "50", *TOP_LEFT)
    events.event("overview")


def test_a_held_button_does_not_trigger(compositor):
    c, shell, app, events = setup(compositor)
    # dragging into the corner (a game, a slider)
    c.pointer(*MIDDLE, "press", "sleep", "50", *TOP_LEFT, "sleep", "1500", "release")
    assert overviews(events, 1.4) == []
    # clicking something in the corner of an application
    c.pointer(*MIDDLE, "sleep", "50", *TOP_LEFT, "sleep", "200", "click")
    assert overviews(events) == []
    assert active(c) == "app"


def test_without_a_home_window_nothing_happens(compositor):
    c = compositor()
    c.client("app", "ff0000")
    events = c.connect()
    events.request("subscribe")
    c.pointer(*TOP_LEFT)
    assert overviews(events) == []
    assert active(c) == "app"


@pytest.mark.parametrize("corner,position,other", [
    ("top-left", TOP_LEFT, TOP_RIGHT),
    ("top-right", TOP_RIGHT, TOP_LEFT),
])
def test_configured_corner(compositor, corner, position, other):
    c, shell, app, events = setup(compositor, config={"ui": {"hotCorner": corner}})
    assert c.ipc.request("get_state")["hot_corner"] == corner
    c.pointer(*other)
    assert overviews(events) == []
    c.pointer(*position)
    events.event("overview")


@pytest.mark.parametrize("ui", [{"hotCorner": "bottom"}, {"hotCorner": 3}, "x"])
def test_invalid_config_means_top_left(compositor, ui):
    c = compositor(config={"ui": ui})
    assert c.ipc.request("get_state")["hot_corner"] == "top-left"


def test_off_in_the_config(compositor):
    c, shell, app, events = setup(compositor, config={"ui": {"hotCorner": "off"}})
    c.pointer(*TOP_LEFT, "sleep", "100", *TOP_RIGHT)
    assert overviews(events) == []


def test_set_hot_corner_applies_live(compositor):
    c, shell, app, events = setup(compositor)
    reply = c.ipc.request("set_hot_corner", corner="top-right")
    assert reply == {"ok": True, "corner": "top-right"}
    assert events.event("state")["hot_corner"] == "top-right"
    c.pointer(*TOP_LEFT)
    assert overviews(events) == []
    c.pointer(*TOP_RIGHT)
    events.event("overview")
    c.ipc.request("activate", id=c.window("app")["id"])
    c.pointer(*MIDDLE)
    # switching it off while the pointer rests in the corner cancels
    c.pointer(*TOP_RIGHT, "sleep", "300")
    c.ipc.request("set_hot_corner", corner="off")
    assert overviews(events) == []
    for bad in ({}, {"corner": "middle"}, {"corner": 1}):
        assert c.ipc.request("set_hot_corner", **bad)["ok"] is False
    assert c.ipc.request("get_state")["hot_corner"] == "off"


def test_corner_follows_the_overscan(compositor):
    c, shell, app, events = setup(compositor, config={"ui": {"hotCorner": "top-right"}})
    c.ipc.request("set_overscan", **overscan(top=100, right=200))
    # the visible area is now 1080x620; just left of the old edge is not a corner
    c.pointer("abs", "900", "0", "1080", "620")
    assert overviews(events) == []
    c.pointer("abs", "1079", "0", "1080", "620")
    events.event("overview")


def test_a_geometry_change_alone_does_not_trigger(compositor):
    c, shell, app, events = setup(compositor, config={"ui": {"hotCorner": "top-right"}})
    c.pointer("abs", "1100", "0", "1280", "720")
    # shrinking pushes the resting pointer into the corner
    c.ipc.request("set_overscan", **overscan(right=300))
    assert overviews(events) == []
    c.pointer("move", "0", "1")
    assert overviews(events) == []


def test_calibration_disables_the_corner(compositor):
    c, shell, app, events = setup(compositor)
    c.ipc.request("set_calibration", enabled=True)
    c.pointer(*TOP_LEFT)
    assert overviews(events) == []


@pytest.mark.parametrize("corner", ["top-left", "top-right"])
def test_growing_indicator(compositor, corner):
    c, shell, app, events = setup(
        compositor, config={"overscan": MARGINS, "ui": {"hotCorner": corner}},
        env={"POLARIS_HOT_CORNER_MS": "6000"})
    c.wait_screen(lambda s: s.framed_surface_at(RECT, RED))
    left = corner == "top-left"

    def inwards(distance):
        """A pixel on the diagonal, this far from the corner."""
        return (60 + distance if left else 1259 - distance, 40 + distance)

    c.pointer(*(TOP_LEFT if left else TOP_RIGHT))
    near, far = inwards(7), inwards(34)
    first = c.wait_screen(lambda s: s[near] not in (RED, WHITE), message="indicator")
    assert first.outside_is(RECT, BLACK)
    assert first[far][1] < 150
    grown = c.wait_screen(lambda s: s[far][1] > 150, message="indicator to grow")
    assert grown.outside_is(RECT, BLACK)
    c.pointer(*MIDDLE)
    c.wait_screen(lambda s: s[inwards(20)] == RED and s[far] == RED,
                  message="indicator to go")


# ---------------------------------------------------------------- overlays

def test_clicking_a_layer_surface_keeps_the_keyboard_on_the_application(compositor):
    c = compositor(config={"overscan": MARGINS}, env={"POLARIS_CURSOR_TIMEOUT": "0"})
    app = c.client("app", "ff0000")
    app.wait("kbd-enter main")
    mark = app.mark()
    bar = c.client("bar", "000000", "--layer", "0x200:ffff00")
    c.pointer("abs", "500", "900", "1000", "1000", "click")
    bar.wait("button 272 0")
    c.key("-k", "x")
    app.wait("key x 0")
    assert bar.last("kbd-enter .*") is None
    assert bar.last("key .*") is None
    assert "kbd-leave" not in app.lines()[mark:]
    assert c.window("app")["active"]


def test_layer_surface_is_clipped_and_follows_the_overscan(compositor):
    c = compositor(config={"overscan": MARGINS})
    app = c.client("app", "ff0000")
    # taller than the whole screen
    bar = c.client("bar", "000000", "--layer", "0x900:ffff00")
    image = c.wait_screen(lambda s: s[640, 360] == YELLOW)
    assert image.outside_is(RECT, BLACK)
    c.ipc.request("set_overscan", **overscan(top=100, right=100, bottom=100, left=100))
    bar.wait("configure layer 1080 900")
    image = c.wait_screen(lambda s: s[105, 360] == YELLOW)
    assert image.outside_is((100, 100, 1080, 520), BLACK)
    app.wait("configure main 1080 520.*")


def test_pointer_stays_visible_while_typing_over_an_overlay(compositor):
    c = compositor(env={"POLARIS_CURSOR_TIMEOUT": "0"})
    c.client("app", "ff0000")
    c.client("bar", "000000", "--layer", "0x200:ffff00", "--cursor", "00ffff")
    c.pointer("abs", "500", "900", "1000", "1000")
    c.wait_screen(lambda s: s[660, 668] == CYAN)
    c.key("-k", "x")
    time.sleep(0.3)
    assert c.screenshot()[660, 668] == CYAN
