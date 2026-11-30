"""Window list, activation, closing, home and the events that go with them."""

from conftest import BLUE, GREEN, RED, YELLOW, wait_until

FULL = (0, 0, 1280, 720)


def shows(c, color):
    c.wait_screen(lambda s: s.framed_surface_at(FULL, color))


def summary(windows):
    return [(w["app_id"], w["active"], w["home"]) for w in windows]


def test_list_activate_home_close(compositor):
    c = compositor()
    shell = c.home()
    shows(c, BLUE)
    first = c.client("first", "ff0000")
    shows(c, RED)
    c.client("second", "00ff00")
    shows(c, GREEN)
    assert summary(c.windows()) == [("polaris-shell", False, True),
                                    ("first", False, False),
                                    ("second", True, False)]
    window = c.window("first")
    assert window["title"] == "first" and window["pid"] == first.process.pid
    state = c.ipc.request("get_state")
    assert state["active"] == c.window("second")["id"]
    assert state["windows"] == c.windows()

    assert c.ipc.request("activate", id=window["id"]) == {"ok": True}
    shows(c, RED)
    mark = shell.mark()
    assert c.ipc.request("home") == {"ok": True}
    shows(c, BLUE)
    shell.wait_after(mark, "kbd-enter main")

    # close without id: the active window, but never home
    reply = c.ipc.request("close")
    assert reply["ok"] is False and "home" in reply["error"]
    assert c.ipc.request("close", id=c.window("polaris-shell")["id"])["ok"] is False

    c.ipc.request("activate", id=window["id"])
    assert c.ipc.request("close") == {"ok": True}
    first.wait("close main")
    # back to the window used before: home
    shows(c, BLUE)
    wait_until(lambda: len(c.windows()) == 2)

    assert c.ipc.request("close", id=c.window("second")["id"]) == {"ok": True}
    wait_until(lambda: len(c.windows()) == 1)
    for bad in [c.ipc.request("activate", id=999), c.ipc.request("activate"),
                c.ipc.request("close", id=999), c.ipc.request("nonsense")]:
        assert bad["ok"] is False and bad["error"]


def test_closing_returns_to_the_previous_window(compositor):
    c = compositor()
    c.home()
    c.client("first", "ff0000")
    second = c.client("second", "00ff00")
    second.stop()
    shows(c, RED)
    assert c.window("first")["active"]


def test_events(compositor):
    c = compositor()
    events = c.connect()
    assert events.request("subscribe") == {"ok": True}
    c.home()
    event = events.event("windows")
    assert summary(event["windows"]) == [("polaris-shell", True, True)]
    app = c.client("app", "ff0000")
    assert summary(events.event("windows")["windows"])[-1] == ("app", True, False)
    c.ipc.request("home")
    assert summary(events.event("windows")["windows"])[0] == \
        ("polaris-shell", True, True)
    events.event("home")
    app.stop()
    assert len(events.event("windows")["windows"]) == 1


def test_background_windows_are_suspended(compositor):
    c = compositor()
    shell = c.home()
    c.client("app", "ff0000")
    shell.wait(r"configure main .*suspended.*")


def test_late_shell_does_not_steal_the_screen(compositor):
    c = compositor()
    c.client("app", "ff0000")
    c.home()
    shows(c, RED)
    assert c.window("app")["active"]


def test_home_without_shell_is_an_error(compositor):
    c = compositor()
    assert c.ipc.request("home")["ok"] is False


def test_dialog_belongs_to_its_window(compositor):
    c = compositor()
    c.home()
    app = c.client("editor", "00ff00", "--dialog", "400x300:ffff00")
    app.wait("mapped dialog")
    centre = (640, 360)
    c.wait_screen(lambda s: s[centre] == YELLOW)
    app.wait("kbd-enter dialog")
    c.ipc.request("home")
    shows(c, BLUE)
    c.ipc.request("activate", id=c.window("editor")["id"])
    c.wait_screen(lambda s: s[centre] == YELLOW and s[10, 10] == GREEN)
    # "close active" closes the dialog first
    mark = app.mark()
    c.ipc.request("close")
    app.wait("close dialog")
    shows(c, GREEN)
    app.wait_after(mark, "kbd-enter main")


def test_many_windows_come_and_go(compositor):
    c = compositor()
    c.home()
    clients = [c.client(f"app{i}", "ff0000", "--dialog", "100x100:ffff00",
                        "--popup", "5,5,50x50:00ff00") for i in range(6)]
    for client in clients[::2]:
        client.stop()
    c.ipc.request("home")
    for client in clients[1::2]:
        client.process.kill()
    wait_until(lambda: len(c.windows()) == 1)
    shows(c, BLUE)
