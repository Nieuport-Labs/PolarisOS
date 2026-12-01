"""Global keys, key pass-through and the pointer."""

import time

from conftest import (BLACK, CYAN, RED, WHITE, YELLOW, overscan, wait_until)

MARGINS = overscan(top=40, right=20, bottom=30, left=60)
RECT = (60, 40, 1200, 650)


def setup(compositor, **kwargs):
    c = compositor(**kwargs)
    shell = c.home()
    app = c.client("app", "ff0000")
    app.wait("kbd-enter main")
    events = c.connect()
    events.request("subscribe")
    return c, shell, app, events


def active(c):
    return next(w["app_id"] for w in c.windows() if w["active"])


def test_homepage_key(compositor):
    c, shell, app, events = setup(compositor)
    c.key("-k", "XF86HomePage")
    events.event("home")
    assert active(c) == "polaris-shell"
    time.sleep(0.2)
    assert "XF86HomePage" not in app.text() + shell.text()


def test_lone_super_opens_the_overview(compositor):
    c, shell, app, events = setup(compositor)
    c.key("-k", "Super_L")
    assert events.event("overview")["from"] == c.window("app")["id"]
    wait_until(lambda: active(c) == "polaris-shell")


def test_super_used_in_a_combination_does_nothing(compositor):
    c, shell, app, events = setup(compositor)
    c.key("-P", "Super_L", "-k", "x", "-p", "Super_L")
    app.wait("key x 0")
    assert active(c) == "app"
    assert "Super" not in app.text()


def test_super_q_closes_the_active_window_but_not_home(compositor):
    c, shell, app, events = setup(compositor)
    c.key("-M", "logo", "-k", "q", "-m", "logo")
    app.wait("close main")
    wait_until(lambda: len(c.windows()) == 1)
    c.key("-M", "logo", "-k", "q", "-m", "logo")
    time.sleep(0.3)
    assert "close" not in shell.text()
    assert "key q" not in shell.text()


def test_plain_q_reaches_the_application(compositor):
    c, shell, app, events = setup(compositor)
    c.key("-k", "q")
    app.wait("key q 0")
    assert "close" not in app.text()


def test_menu_keys(compositor):
    c, shell, app, events = setup(compositor)
    for key in ("Menu", "XF86MenuKB"):
        c.ipc.request("activate", id=c.window("app")["id"])
        c.key("-k", key)
        events.event("overview")
        wait_until(lambda: active(c) == "polaris-shell")
    time.sleep(0.2)
    assert "key Menu" not in app.text() + shell.text()


def test_volume_keys_call_wpctl(compositor):
    c, shell, app, events = setup(compositor)
    for key in ("XF86AudioRaiseVolume", "XF86AudioLowerVolume", "XF86AudioMute"):
        c.key("-k", key)
    log = c.root / "wpctl.log"
    # after each change the level is read back for the indicator
    changes = lambda: [l for l in log.read_text().splitlines() if l.startswith("set-")]
    wait_until(lambda: log.exists() and len(changes()) == 3)
    wait_until(lambda: log.read_text().count("get-volume @DEFAULT_AUDIO_SINK@") >= 1)
    assert sorted(changes()) == sorted([
        "set-volume -l 1.0 @DEFAULT_AUDIO_SINK@ 5%+",
        "set-volume -l 1.0 @DEFAULT_AUDIO_SINK@ 5%-",
        "set-mute @DEFAULT_AUDIO_SINK@ toggle",
    ])
    assert "XF86Audio" not in app.text()


def test_escape_and_ordinary_keys_reach_the_application(compositor):
    c, shell, app, events = setup(compositor)
    for key in ("Escape", "Return", "Left"):
        c.key("-k", key)
        app.wait(f"key {key} 1")
        app.wait(f"key {key} 0")
    assert active(c) == "app"


# ---------------------------------------------------------------- pointer

def pointer_setup(compositor, timeout="0"):
    c = compositor(config={"overscan": MARGINS},
                   env={"POLARIS_CURSOR_TIMEOUT": timeout})
    app = c.client("app", "ff0000", "--cursor", "00ffff")
    c.wait_screen(lambda s: s.framed_surface_at(RECT, RED))
    return c, app


def test_absolute_coordinates_span_the_visible_area(compositor):
    c, app = pointer_setup(compositor)
    c.pointer("abs", "500", "500", "1000", "1000")
    app.wait("enter main 600 325")
    c.pointer("abs", "100", "200", "1000", "1000")
    app.wait("motion 120 130")


def test_cursor_hidden_until_the_pointer_moves(compositor):
    c, app = pointer_setup(compositor)
    # not even the compositor's own cursor is shown at start
    assert c.screenshot().framed_surface_at(RECT, RED)
    c.pointer("abs", "500", "500", "1000", "1000")
    # the client's cursor surface: 48x48 at the pointer
    c.wait_screen(lambda s: s[670, 375] == CYAN)


def test_cursor_cannot_leave_the_visible_area(compositor):
    c, app = pointer_setup(compositor)
    c.pointer("move", "100", "100", "sleep", "200", "move", "5000", "5000")
    app.wait("motion 1199 649")
    # the 48x48 cursor hangs over the corner and is cut off at the edge
    image = c.wait_screen(lambda s: s[1259, 689] == WHITE)
    assert image.outside_is(RECT, BLACK)
    c.pointer("move", "-9000", "-9000")
    app.wait("motion 0 0")
    image = c.wait_screen(lambda s: s[60 + 10, 40 + 10] == CYAN)
    assert image.outside_is(RECT, BLACK)


def test_default_cursor_is_drawn(compositor):
    c = compositor(env={"POLARIS_CURSOR_TIMEOUT": "0"})
    # no client at all: moving shows the compositor cursor on black
    assert c.screenshot().region_is(0, 0, 1280, 720, BLACK)
    c.pointer("abs", "1", "1", "2", "2")
    c.wait_screen(lambda s: not s.region_is(600, 320, 80, 80, BLACK))


def test_cursor_hides_when_idle_and_on_typing(compositor):
    c, app = pointer_setup(compositor, timeout="1500")
    c.pointer("abs", "500", "500", "1000", "1000")
    c.wait_screen(lambda s: s[670, 375] == CYAN)
    c.wait_screen(lambda s: s[670, 375] == RED, message="idle cursor to hide")
    c.pointer("move", "1", "1")
    c.wait_screen(lambda s: s[670, 375] == CYAN)
    c.key("-k", "Down")
    c.wait_screen(lambda s: s[670, 375] == RED, message="cursor to hide on key")


def test_click_reaches_the_client_and_focuses_dialogs(compositor):
    c = compositor()
    app = c.client("editor", "00ff00", "--dialog", "400x300:ffff00")
    app.wait("kbd-enter dialog")
    mark = app.mark()
    c.pointer("abs", "10", "10", "1280", "720", "click")
    app.wait("button 272 1")
    app.wait("button 272 0")
    app.wait_after(mark, "kbd-enter main")
    # clicking the parent does not bury the dialog
    c.wait_screen(lambda s: s[640, 360] == YELLOW)
