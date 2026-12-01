"""Runs the installed compositor + shell + launcher + input daemon and checks them."""
import http.server
import json
import os
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
from pathlib import Path

OUT = Path(sys.argv[1])
VPTR = os.environ.get("VPTR", "/tmp/b-vptr/tests/vptr")  # virtual pointer of the tests
ROOT = Path(tempfile.mkdtemp())
ENV = dict(os.environ, HOME=str(ROOT), WLR_BACKENDS="headless", WLR_RENDERER="pixman",
           WLR_LIBINPUT_NO_DEVICES="1", QT_QUICK_BACKEND="software", QT_QPA_PLATFORM="wayland",
           LANG="C.UTF-8", POLARIS_BROWSER_EXTRA_FLAGS="--no-sandbox")
for variable, name in (("XDG_CONFIG_HOME", "config"), ("XDG_DATA_HOME", "data"),
                       ("XDG_STATE_HOME", "state"), ("XDG_CACHE_HOME", "cache"),
                       ("XDG_RUNTIME_DIR", "run")):
    (ROOT / name).mkdir(mode=0o700)
    ENV[variable] = str(ROOT / name)
(ROOT / "config" / "polaris").mkdir()
(ROOT / "config" / "polaris" / "config.json").write_text(json.dumps(
    {"overscan": {"top": 40, "right": 60, "bottom": 30, "left": 50},
     "remote": {"phone": True, "port": 8791}}))


class Page(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        body = b"<title>plain page</title><body style='margin:0;background:#00ff00'>"
        if self.path.startswith("/input"):
            # the title mirrors the text field, so the compositor can tell us its content
            body = (b"<meta charset=utf-8><title>loading</title>"
                    b"<body style='margin:0;background:#0000ff'><input id=t autofocus>"
                    b"<script>const show = () => document.title = 'typed:' + t.value;"
                    b"t.addEventListener('input', show); t.focus(); show();</script>")
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Page)
threading.Thread(target=server.serve_forever, daemon=True).start()
url = f"http://127.0.0.1:{server.server_port}/"


def run(*argv, env=ENV):
    result = subprocess.run(argv, env=env, capture_output=True, text=True, timeout=60)
    assert result.returncode == 0, (argv, result.stderr)
    return result.stdout


def ctl(*argv):
    answer = json.loads(run("polarisctl", *argv))
    assert answer["ok"], answer
    return answer


def wait(what, probe, seconds=40):
    end = time.time() + seconds
    last = None
    while time.time() < end:
        try:
            last = probe()
            if last:
                print("OK ", what)
                return last
        except (AssertionError, OSError, ValueError) as error:
            last = error
        time.sleep(0.5)
    raise SystemExit(f"FAIL {what}: {last}")


def window(app_id):
    return next((w for w in ctl("list_windows")["windows"] if w["app_id"] == app_id), None)


def pixel(path, x, y):
    return run("magick", str(path), "-format", f"%[hex:u.p{{{x},{y}}}]", "info:")[:6].upper()


def shot(name):
    path = OUT / f"{name}.png"
    run("grim", str(path), env=SESSION)
    return path


def keyboard_running():
    for entry in Path("/proc").glob("[0-9]*"):
        try:
            if (entry / "cmdline").read_bytes().split(b"\0")[0].endswith(b"polaris-keyboard"):
                # a zombie has an empty command line and does not show up here
                return True
        except OSError:
            pass
    return False


class Screen:
    """The mouse, in coordinates of the visible area."""

    def __init__(self):
        inner = ctl("get_state")["inner"]
        self.width, self.height = inner["width"], inner["height"]
        # the unit both the shell and the keyboard are designed in
        self.u = min(self.width / 1280, self.height / 720)

    def pointer(self, x, y, *then):
        run(VPTR, "abs", str(round(x)), str(round(y)), str(self.width), str(self.height),
            *then, env=SESSION)

    def click(self, x, y):
        self.pointer(x, y, "sleep", "150", "click")
        time.sleep(0.4)

    def key(self, row, column=None, end=None):
        """Click a key of polaris-keyboard (geometry of keyboard/Keyboard.qml):
        a letter of the second row, or the first / last key of a row."""
        width, height = round(1040 * self.u), round(344 * self.u)
        k = min(width / 1040, height / 344)
        top = self.height - round(12 * self.u) - height
        key_height, gap = int(52 * k), int(8 * k)
        column_height = 5 * key_height + 4 * gap
        y = top + (height - column_height) / 2 + row * (key_height + gap) + key_height / 2
        centre = self.width / 2
        if row == 1:
            key = int(82 * k)
            x = centre - (10 * key + 9 * gap) / 2 + column * (key + gap) + key / 2
        elif row == 0 and end == "last":        # Backspace
            total = 10 * int(80.8 * k) + 10 * gap + int(120 * k)
            x = centre + total / 2 - int(120 * k) / 2
        elif row == 4 and end == "first":       # diacritics
            total = sum(int(n * k) for n in (80, 80, 66, 292, 66, 66, 66, 66, 120)) + 8 * gap
            x = centre - total / 2 + int(80 * k) / 2
        else:
            raise ValueError((row, column, end))
        self.click(x, y)


log = open(OUT / "compositor.log", "w")
compositor = subprocess.Popen(["polaris-compositor", "--", "polaris-shell"], env=ENV,
                              stdout=log, stderr=log)
inputd = None
try:
    runtime = Path(ENV["XDG_RUNTIME_DIR"])
    sock = wait("compositor socket", lambda: (runtime / "polaris-compositor.sock").exists()
                and runtime / "polaris-compositor.sock")
    ENV["POLARIS_SOCKET"] = str(sock)
    display = wait("wayland display", lambda: next(
        (p.name for p in runtime.glob("wayland-*") if not p.name.endswith(".lock")), None))
    SESSION = dict(ENV, WAYLAND_DISPLAY=display)
    wait("shell window", lambda: window("polaris-shell"))

    listing = {a["id"]: a for a in json.loads(run("polaris-launch", "list", "--json"))}
    assert {"netflix", "youtube", "steam"} <= set(listing), listing.keys()
    print("OK  installed catalog:", len(listing), "apps")

    # a third-party package with a script and a style sheet
    package = ROOT / "work" / "test-tv"
    run("polaris-launch", "plugin", "new", "test-tv", "--name", "Test TV", "--url", url,
        "--dir", str(ROOT / "work"))
    manifest = json.loads((package / "polaris-app.json").read_text())
    manifest["web"].update(scripts=["tv.js"], styles=["tv.css"])
    (package / "polaris-app.json").write_text(json.dumps(manifest))
    (package / "tv.js").write_text("document.title = 'changed by package';")
    (package / "tv.css").write_text("body { background: #ff0000 !important; }")
    run("polaris-launch", "plugin", "install", str(package), "--trust")

    run("polaris-launch", "test-tv", env=SESSION)
    wait("web app window has app_id polaris-test-tv", lambda: window("polaris-test-tv"))
    wait("package script ran in the page",
         lambda: window("polaris-test-tv")["title"].startswith("changed by package"))

    def app_pixels():
        image = shot("webapp")
        corners = [pixel(image, 5, 5), pixel(image, 1275, 715)]
        middle = pixel(image, 640, 360)
        assert corners == ["000000", "000000"] and middle == "FF0000", (corners, middle)
        return True

    wait("styled page is inside the cropped area, surround is black", app_pixels)

    ctl("set_overscan", "top=100", "right=100", "bottom=100", "left=100")
    wait("live crop change applies to the browser", lambda: (
        (image := shot("webapp-cropped")) and pixel(image, 90, 360) == "000000"
        and pixel(image, 110, 360) == "FF0000"))

    run("polaris-launch", "test-tv", env=SESSION)
    assert sum(w["app_id"] == "polaris-test-tv" for w in ctl("list_windows")["windows"]) == 1
    print("OK  second launch does not open a second window")

    ctl("home")
    wait("home returns to the shell", lambda: window("polaris-shell")["active"])
    time.sleep(2)
    shot("home")

    inputlog = open(OUT / "inputd.log", "w")
    inputd = subprocess.Popen(["polaris-inputd"], env=SESSION, stdout=inputlog, stderr=inputlog)
    state = wait("phone remote publishes address and PIN",
                 lambda: json.loads((runtime / "polaris-remote.json").read_text()))
    assert state["pin"] and state["url"], state
    wait("phone remote page is served",
         lambda: b"PolarisOS" in urllib.request.urlopen("http://127.0.0.1:8791/", timeout=5).read())

    # leaving an application and typing into it with nothing but a mouse
    run("polaris-launch", "plugin", "new", "type-tv", "--name", "Type TV", "--url", url + "input",
        "--dir", str(ROOT / "work"))
    run("polaris-launch", "plugin", "install", str(ROOT / "work" / "type-tv"), "--trust")
    run("polaris-launch", "type-tv", env=SESSION)

    def typed():
        found = window("polaris-type-tv")
        return found and found["title"].split(" - ")[0]

    wait("web page with a text field is in front", lambda: (
        (w := window("polaris-type-tv")) and w["active"] and w["title"].startswith("typed:")))
    time.sleep(2)
    screen = Screen()
    screen.pointer(screen.width / 2, screen.height / 2)
    assert not window("polaris-shell")["active"]
    screen.pointer(0, 0)
    wait("pointer in the corner leads to the shell",
         lambda: window("polaris-shell")["active"], 10)
    time.sleep(2)
    shot("overview")
    # the middle button of the bar under the running application (shell/qml/Switcher.qml,
    # one card: the group of title, card and bar is centred on the screen)
    u = screen.u
    screen.click(screen.width / 2 - 25 * u, screen.height / 2 + 144 * u)
    wait("Keyboard in the overview returns to the application and opens the keyboard",
         lambda: window("polaris-type-tv")["active"] and keyboard_running(), 15)
    time.sleep(3)
    shot("keyboard")
    for column in (4, 7, 9):                    # t i p
        screen.key(1, column)
    wait("clicking keys types into the page", lambda: typed() == "typed:tip", 10)
    screen.key(4, end="first")
    screen.key(1, 0)                            # first key of the diacritics layer
    wait("diacritics arrive", lambda: typed() == "typed:tip\u011b", 10)
    screen.key(0, end="last")
    wait("Backspace works", lambda: typed() == "typed:tip", 10)
    shot("keyboard-typed")
    assert window("polaris-type-tv")["active"] and keyboard_running()
    run("polaris-keyboard", env=SESSION)
    wait("running the keyboard again closes it", lambda: not keyboard_running(), 10)
    keyboard = subprocess.Popen(["polaris-keyboard"], env=SESSION)
    time.sleep(3)
    assert keyboard.poll() is None
    screen.pointer(0, 0)
    wait("the corner works above the keyboard too and closes it",
         lambda: window("polaris-shell")["active"] and keyboard.poll() is not None, 10)
    ctl("activate", f"id={window('polaris-type-tv')['id']}")
    ctl("close")
    wait("text field app closed", lambda: not window("polaris-type-tv"))
    run("polaris-launch", "remove", "type-tv")

    ctl("activate", f"id={window('polaris-test-tv')['id']}")
    ctl("close")
    wait("closing the app leaves the shell", lambda: not window("polaris-test-tv"))
    # the window is gone before the browser process has exited
    wait("browser process ends and the package can be removed",
         lambda: run("polaris-launch", "remove", "test-tv") == "")
    assert "test-tv" not in run("polaris-launch", "list", "--json")
    print("OK  package removed")
    print("ALL INTEGRATION CHECKS PASSED")
finally:
    for process in (inputd, compositor):
        if process:
            process.terminate()
            try:
                process.wait(10)
            except subprocess.TimeoutExpired:
                process.kill()
    server.shutdown()
