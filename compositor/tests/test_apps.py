"""Real applications."""

import shutil

import pytest

from conftest import BLACK, GREEN, MAGENTA, RED, overscan, wait_until

MARGINS = overscan(top=40, right=20, bottom=30, left=60)
RECT = (60, 40, 1200, 650)


def test_foot(compositor):
    c = compositor(config={"overscan": MARGINS})
    size = c.root / "size"
    c.spawn("foot", "-o", "colors-dark.background=ff0000", "-a", "polaris-shell",
            "sh", "-c", f"while :; do stty size > {size}; sleep 0.2; done")
    image = c.wait_screen(lambda s: s.region_is(60, 400, 1200, 290, RED))
    assert image.outside_is(RECT, BLACK)
    assert image.region_is(1250, 40, 10, 650, RED)
    before = wait_until(lambda: size.exists() and size.read_text())
    c.ipc.request("set_overscan", top=100, right=200, bottom=100, left=200)
    rect = (200, 100, 880, 520)
    c.wait_screen(lambda s: s.region_is(200, 400, 880, 220, RED)
                  and s.outside_is(rect, BLACK))
    # the terminal grid shrank with the window
    wait_until(lambda: size.read_text() not in ("", before))


@pytest.mark.skipif(not shutil.which("chromium"), reason="no chromium")
@pytest.mark.parametrize("platform", ["wayland", "x11"])
def test_chromium_fullscreen_stays_inside(compositor, platform):
    c = compositor(config={"overscan": MARGINS,
                           "surround": {"mode": "color", "color": "#ff00ff"}})
    page = c.root / "page.html"
    page.write_text(
        "<!doctype html><style>html,body{margin:0;height:100%;background:#f00}"
        "div{position:fixed;inset:0;border:6px solid #0f0}</style><div></div>"
        "<script>function t(){document.title=[innerWidth,innerHeight,"
        "screen.width,screen.height].join(' ')}onresize=t;t();"
        "setInterval(t,300)</script>")
    browser = c.spawn(
        "chromium", f"--ozone-platform={platform}", "--no-sandbox", "--test-type",
        "--disable-gpu",
        "--no-first-run", "--disable-sync", "--disable-background-networking",
        "--password-store=basic", f"--user-data-dir={c.root}/chromium",
        "--start-fullscreen", f"--app=file://{page}")

    def titled(text):
        wait_until(lambda: any(text in w["title"] for w in c.windows()), 20,
                   f"title {text!r}, windows: {c.windows()}")

    try:
        image = c.wait_screen(
            lambda s: s[640, 360] == RED and s[60, 40] == GREEN
            and s[1259, 689] == GREEN, timeout=60)
    except AssertionError as error:
        raise AssertionError(f"{error}\n{browser.text()[-3000:]}\n{c.windows()}")
    assert image.outside_is(RECT, MAGENTA)
    # the page believes the screen is exactly the visible area
    titled("1200 650 1200 650")
    c.ipc.request("set_overscan", top=100, right=100, bottom=100, left=100)
    rect = (100, 100, 1080, 520)
    c.wait_screen(
        lambda s: s[100, 100] == GREEN and s[1179, 619] == GREEN
        and s.outside_is(rect, MAGENTA), timeout=30)
    titled("1080 520 1080 520")
