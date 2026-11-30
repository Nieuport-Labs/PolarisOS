"""The reason this OS exists: nothing may appear outside the visible rectangle."""

import pytest

from conftest import (BLACK, BLUE, CYAN, GREEN, MAGENTA, RED, WHITE, YELLOW,
                      inner_rect, overscan, write_png)

MARGINS = overscan(top=40, right=20, bottom=30, left=60)
RECT = inner_rect(MARGINS)  # (60, 40, 1200, 650)


def test_without_config_the_shell_fills_the_output(compositor):
    c = compositor()
    c.home()
    c.wait_screen(lambda s: s.framed_surface_at((0, 0, 1280, 720), BLUE))
    state = c.ipc.request("get_state")
    assert state["output"] == {"width": 1280, "height": 720}
    assert state["inner"] == {"width": 1280, "height": 720}
    assert state["overscan"] == overscan()
    assert state["surround"]["mode"] == "black"
    assert state["calibration"] is False


def test_window_renders_natively_inside_the_margins_black_surround(compositor):
    c = compositor(config={"overscan": MARGINS})
    shell = c.home()
    # the client is told the inner size, so there is nothing to scale
    shell.wait("configure main 1200 650 .*maximized.*")
    image = c.wait_screen(lambda s: s.framed_surface_at(RECT, BLUE))
    assert image.outside_is(RECT, BLACK)
    assert (image.width, image.height) == (1280, 720)


def test_color_surround(compositor):
    c = compositor(config={"overscan": MARGINS,
                           "surround": {"mode": "color", "color": "#ff00ff"}})
    c.home()
    image = c.wait_screen(lambda s: s.framed_surface_at(RECT, BLUE))
    assert image.outside_is(RECT, MAGENTA)


def halves(tmp_path):
    path = tmp_path / "wall.png"
    write_png(path, 320, 180, lambda x, y: RED if x < 160 else GREEN)
    return str(path)


def test_blur_surround_shows_a_blurred_image(compositor, tmp_path):
    margins = overscan(60, 60, 60, 60)
    rect = inner_rect(margins)
    c = compositor(config={"overscan": margins,
                           "surround": {"mode": "blur", "image": halves(tmp_path)}})
    c.home()
    image = c.wait_screen(lambda s: s.framed_surface_at(rect, BLUE))
    # far from the seam: the plain colours, up to the physical corners
    for point in [(0, 0), (30, 360), (300, 30), (300, 700), (0, 719)]:
        r, g, b = image[point]
        assert r > 240 and g < 15 and b < 15, (point, image[point])
    for point in [(1279, 719), (1250, 360), (980, 30), (1279, 0)]:
        r, g, b = image[point]
        assert g > 240 and r < 15 and b < 15, (point, image[point])
    # on the seam: mixed, and changing gradually instead of a hard edge
    r, g, _ = image[640, 30]
    assert 60 < r < 200 and 60 < g < 200, image[640, 30]
    reds = [image[x, 30][0] for x in range(540, 741, 20)]
    assert reds == sorted(reds, reverse=True) and len(set(reds)) > 4, reds


def test_blur_is_computed_once(compositor, tmp_path):
    c = compositor(config={"overscan": MARGINS,
                           "surround": {"mode": "blur", "image": halves(tmp_path)}})
    c.home()
    for left in (10, 90, 35, 120):
        c.ipc.request("set_overscan", left=left)
        c.wait_screen(lambda s: s.framed_surface_at(
            inner_rect(overscan(40, 20, 30, left)), BLUE))
    assert c.log.read_text().count("surround image blurred") == 1


@pytest.mark.parametrize("image", ["", "/nonexistent.png", "garbage"])
def test_unusable_blur_image_means_black(compositor, tmp_path, image):
    if image == "garbage":
        path = tmp_path / "broken.png"
        path.write_bytes(b"not a png at all")
        image = str(path)
    c = compositor(config={"overscan": MARGINS,
                           "surround": {"mode": "blur", "image": image,
                                        "color": "#ff00ff"}})
    c.home()
    shot = c.wait_screen(lambda s: s.framed_surface_at(RECT, BLUE))
    assert shot.outside_is(RECT, BLACK)


def test_live_set_overscan_reconfigures_every_window(compositor):
    c = compositor()
    shell = c.home()
    app = c.client("movie", "00ff00")
    events = c.connect()
    assert events.request("subscribe")["ok"]
    c.wait_screen(lambda s: s.framed_surface_at((0, 0, 1280, 720), GREEN))

    marks = shell.mark(), app.mark()
    reply = c.ipc.request("set_overscan", top=50, right=70, bottom=90, left=110)
    assert reply == {"ok": True, "overscan": overscan(50, 70, 90, 110)}
    assert events.event("state")["overscan"] == overscan(50, 70, 90, 110)
    for client, mark in zip((shell, app), marks):
        client.wait_after(mark, r"configure main 1100 580.*")
        client.wait_after(mark, r"output mode 1100 580 logical 1100 580")
    rect = (110, 50, 1100, 580)
    image = c.wait_screen(lambda s: s.framed_surface_at(rect, GREEN))
    assert image.outside_is(rect, BLACK)

    # the hidden window got it too
    c.ipc.request("home")
    image = c.wait_screen(lambda s: s.framed_surface_at(rect, BLUE))
    assert image.outside_is(rect, BLACK)

    # and back to nothing
    c.ipc.request("set_overscan", top=0, right=0, bottom=0, left=0)
    c.wait_screen(lambda s: s.framed_surface_at((0, 0, 1280, 720), BLUE))


def test_partial_set_overscan_keeps_other_sides(compositor):
    c = compositor(config={"overscan": MARGINS})
    reply = c.ipc.request("set_overscan", left=100)
    assert reply["overscan"] == overscan(40, 20, 30, 100)


def test_live_set_surround(compositor, tmp_path):
    c = compositor(config={"overscan": MARGINS})
    c.home()
    events = c.connect()
    events.request("subscribe")
    assert c.ipc.request("set_surround", mode="color", color="#00ffff")["ok"]
    assert events.event("state")["surround"]["color"] == "#00ffff"
    c.wait_screen(lambda s: s.outside_is(RECT, CYAN)
                  and s.framed_surface_at(RECT, BLUE))
    assert c.ipc.request("set_surround", mode="blur", image=halves(tmp_path))["ok"]
    c.wait_screen(lambda s: s[0, 0][0] > 240 and s[1279, 0][1] > 240)
    # same path, new content: picked up on the next set_surround
    write_png(tmp_path / "wall.png", 32, 18, lambda x, y: YELLOW)
    c.ipc.request("set_surround", mode="blur")
    c.wait_screen(lambda s: s[0, 0] == YELLOW and s[1279, 719] == YELLOW)
    assert c.ipc.request("set_surround", mode="black")["ok"]
    c.wait_screen(lambda s: s.outside_is(RECT, BLACK))
    for bad in [dict(mode="rainbow"), dict(), dict(mode="color", color="red")]:
        assert c.ipc.request("set_surround", **bad)["ok"] is False


@pytest.mark.parametrize("requested, applied", [
    (overscan(100000, 100000, 100000, 100000), overscan(180, 320, 180, 320)),
    (overscan(0, 0, 0, 100000), overscan(0, 0, 0, 640)),
    (overscan(-5, -5, -5, -5), overscan()),
    # no artificial upper limit as long as 640x360 remains
    (overscan(360, 0, 0, 640), overscan(360, 0, 0, 640)),
    (overscan(0, 500, 0, 500), overscan(0, 320, 0, 320)),
])
def test_overscan_is_clamped_to_a_640x360_minimum(compositor, requested, applied):
    c = compositor()
    shell = c.home()
    assert c.ipc.request("set_overscan", **requested)["overscan"] == applied
    rect = inner_rect(applied)
    assert rect[2] >= 640 and rect[3] >= 360
    shell.wait(rf"configure main {rect[2]} {rect[3]}.*")
    image = c.wait_screen(lambda s: s.framed_surface_at(rect, BLUE))
    assert image.outside_is(rect, BLACK)


def test_clients_see_an_output_of_the_inner_size(compositor):
    c = compositor(config={"overscan": MARGINS})
    shell = c.home()
    shell.wait("output mode 1200 650 logical 1200 650")
    shell.wait("logical position 0 0")
    shell.wait("bounds main 1200 650")
    # wlroots announces the physical mode first, in the same batch; the state a
    # client ends up with, and every later one, is the inner size
    states = [line for line in shell.lines() if line.startswith("output mode")]
    assert states[-1] == "output mode 1200 650 logical 1200 650", states
    first_inner = states.index(states[-1])
    assert all("1280" not in line for line in states[first_inner:]), states


def test_screen_capture_sees_the_physical_output(compositor):
    c = compositor(config={"overscan": MARGINS})
    image = c.screenshot()
    assert (image.width, image.height) == (1280, 720)


@pytest.mark.parametrize("surround, color", [
    ({"mode": "black"}, BLACK),
    ({"mode": "color", "color": "#ff00ff"}, MAGENTA),
])
def test_oversized_client_cannot_escape(compositor, surround, color):
    c = compositor(config={"overscan": MARGINS, "surround": surround})
    c.home()
    app = c.client("rogue", "00ff00", "--oversize", "500", "--fullscreen")
    app.wait(r"configure main 1200 650.*fullscreen.*")
    image = c.wait_screen(lambda s: s[640, 360] == GREEN)
    assert image.outside_is(RECT, color)
    # top left of its buffer sits at the top left of the visible area
    assert image[60, 40] == WHITE and image[1259, 689] == GREEN


def test_popup_is_kept_inside(compositor):
    c = compositor(config={"overscan": MARGINS})
    app = c.client("menu", "00ff00", "--popup", "1190,640,300x200:ffff00",
                   "--popup-adjust")
    app.wait("mapped popup")
    app.wait("configure popup 900 450 300 200")
    rect = (60 + 900, 40 + 450, 300, 200)
    image = c.wait_screen(lambda s: s.framed_surface_at(rect, YELLOW))
    assert image.outside_is(RECT, BLACK)


def test_popup_refusing_to_move_is_clipped(compositor):
    c = compositor(config={"overscan": MARGINS})
    app = c.client("menu", "00ff00", "--popup", "1100,600,300x200:ffff00")
    app.wait("mapped popup")
    image = c.wait_screen(lambda s: s[60 + 1150, 40 + 630] == YELLOW)
    assert image.outside_is(RECT, BLACK)


def test_popups_are_dismissed_when_the_area_changes(compositor):
    c = compositor()
    app = c.client("menu", "00ff00", "--popup", "10,10,100x100:ffff00")
    app.wait("mapped popup")
    c.ipc.request("set_overscan", top=10)
    app.wait("popup done")


def test_dialog_is_centred_above_its_window(compositor):
    c = compositor(config={"overscan": MARGINS})
    app = c.client("editor", "00ff00", "--dialog", "400x300:ffff00")
    app.wait("mapped dialog")
    rect = (60 + (1200 - 400) // 2, 40 + (650 - 300) // 2, 400, 300)
    image = c.wait_screen(lambda s: s.framed_surface_at(rect, YELLOW))
    assert image[rect[0] - 10, rect[1] - 10] == GREEN
    assert [w["app_id"] for w in c.windows()] == ["editor"]
    # follows the visible area
    c.ipc.request("set_overscan", top=0, right=200, bottom=0, left=0)
    rect = ((1080 - 400) // 2, (720 - 300) // 2, 400, 300)
    c.wait_screen(lambda s: s.framed_surface_at(rect, YELLOW))


def test_oversized_dialog_is_limited_to_the_area(compositor):
    c = compositor(config={"overscan": MARGINS})
    app = c.client("editor", "00ff00", "--dialog", "2000x1500:ffff00")
    app.wait(r"configure dialog 1200 650.*")
    image = c.wait_screen(lambda s: s.framed_surface_at(RECT, YELLOW))
    assert image.outside_is(RECT, BLACK)


def test_layer_surface_is_arranged_inside(compositor):
    c = compositor(config={"overscan": MARGINS})
    c.home()
    bar = c.client("bar", "000000", "--layer", "0x50:ffff00")
    bar.wait("configure layer 1200 50")
    rect = (60, 40 + 600, 1200, 50)
    image = c.wait_screen(lambda s: s.framed_surface_at(rect, YELLOW))
    assert image.outside_is(RECT, BLACK)
    # applications keep the full area underneath
    assert image[640, 100] == BLUE
    c.ipc.request("set_overscan", top=0, right=0, bottom=100, left=0)
    c.wait_screen(lambda s: s.framed_surface_at((0, 570, 1280, 50), YELLOW))


def test_calibration_pattern_marks_the_edges_above_everything(compositor):
    c = compositor(config={"overscan": MARGINS})
    c.client("movie", "ff0000")
    assert c.ipc.request("set_calibration", enabled=True) == {"ok": True}
    assert c.ipc.request("get_state")["calibration"] is True
    x, y, w, h = RECT
    image = c.wait_screen(lambda s: s[x + w // 2, y] == GREEN)
    # frame on the outermost inner pixels of all four edges
    for point in [(x + w // 2, y + h - 1), (x, y + h // 2),
                  (x + w - 1, y + h // 2)]:
        assert image[point] == GREEN, point
    # arrow tips exactly in the corners
    for point in [(x, y), (x + w - 1, y), (x, y + h - 1),
                  (x + w - 1, y + h - 1)]:
        assert image[point] == YELLOW, point
    # and along the diagonal
    assert image[x + 40, y + 40] == YELLOW
    assert image[x + w // 2, y + h // 2] == RED
    assert image.outside_is(RECT, BLACK)
    # follows live changes
    c.ipc.request("set_overscan", top=0, right=0, bottom=0, left=0)
    c.wait_screen(lambda s: s[0, 0] == YELLOW and s[640, 0] == GREEN)
    c.ipc.request("set_calibration", enabled=False)
    c.wait_screen(lambda s: s.framed_surface_at((0, 0, 1280, 720), RED))
    assert c.ipc.request("set_calibration", enabled="yes")["ok"] is False


def test_custom_output_mode_and_large_screen(compositor):
    margins = overscan(54, 96, 54, 96)
    c = compositor(config={"overscan": margins}, args=["--mode", "1920x1080"])
    shell = c.home()
    shell.wait("configure main 1728 972.*")
    rect = inner_rect(margins, 1920, 1080)
    image = c.wait_screen(lambda s: s.framed_surface_at(rect, BLUE))
    assert (image.width, image.height) == (1920, 1080)
    assert image.outside_is(rect, BLACK)
