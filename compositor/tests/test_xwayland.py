"""X11 applications live in the same rectangle."""

from conftest import (BLACK, BLUE, BUILD, GREEN, MAGENTA, WHITE, YELLOW,
                      overscan, wait_until)

MARGINS = overscan(top=40, right=20, bottom=30, left=60)
RECT = (60, 40, 1200, 650)
FULL = (0, 0, 1280, 720)


def xclient(c, *args):
    client = c.spawn(BUILD / "tests/xclient", *args)
    client.wait("mapped", timeout=30)
    return client


def test_x_window_fills_the_area_and_x_screen_has_its_size(compositor):
    c = compositor(config={"overscan": MARGINS})
    app = xclient(c, "--color", "00ff00")
    app.wait("screen 1200 650")
    app.wait("configure main 0 0 1200 650")
    image = c.wait_screen(lambda s: s.region_is(*RECT, GREEN))
    assert image.outside_is(RECT, BLACK)
    window = c.window("XTest")
    assert window["active"] and window["title"] == "x test"

    c.ipc.request("set_overscan", top=100, right=100, bottom=100, left=100)
    app.wait("configure main 0 0 1080 520")
    app.wait("screen 1080 520")
    rect = (100, 100, 1080, 520)
    image = c.wait_screen(lambda s: s.region_is(*rect, GREEN))
    assert image.outside_is(rect, BLACK)

    assert c.ipc.request("close") == {"ok": True}
    app.wait("close")
    wait_until(lambda: c.windows() == [])
    c.wait_screen(lambda s: s.region_is(*FULL, BLACK))


def test_override_redirect_cannot_escape(compositor):
    c = compositor(config={"overscan": MARGINS,
                           "surround": {"mode": "color", "color": "#ff00ff"}})
    # an X menu placed half outside of the X screen
    xclient(c, "--color", "00ff00", "--override", "1100,600,400x300:ffff00")
    image = c.wait_screen(lambda s: s[1200, 660] == YELLOW)
    assert image.outside_is(RECT, MAGENTA)
    assert image[60 + 1099, 40 + 620] == GREEN
    assert image[60 + 1100, 40 + 600] == YELLOW
    assert len(c.windows()) == 1


def test_x_dialog_is_centred(compositor):
    c = compositor(config={"overscan": MARGINS})
    app = xclient(c, "--color", "00ff00", "--dialog", "400x300:ffff00")
    app.wait("configure dialog 400 175 400 300")
    c.wait_screen(lambda s: s.region_is(460, 215, 400, 300, YELLOW)
                  and s[450, 215] == GREEN)
    assert len(c.windows()) == 1


def test_switching_between_x_and_wayland_windows(compositor):
    c = compositor()
    c.home()
    xclient(c, "--color", "00ff00")
    c.wait_screen(lambda s: s.region_is(*FULL, GREEN))
    c.ipc.request("home")
    c.wait_screen(lambda s: s.framed_surface_at(FULL, BLUE))
    c.ipc.request("activate", id=c.window("XTest")["id"])
    c.wait_screen(lambda s: s.region_is(*FULL, GREEN))


def test_xeyes(compositor):
    c = compositor(config={"overscan": MARGINS})
    c.spawn("xeyes")
    wait_until(lambda: any(w["app_id"] == "XEyes" for w in c.windows()), 30)
    # two white eyes spread over the whole area, nothing outside it
    image = c.wait_screen(
        lambda s: s[360, 365] == WHITE and s[960, 365] == WHITE)
    assert image.outside_is(RECT, BLACK)
