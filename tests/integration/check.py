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
        self.send_response(200)
        self.send_header("Content-Type", "text/html")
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

    ctl("activate", f"id={window('polaris-test-tv')['id']}")
    ctl("close")
    wait("closing the app leaves the shell", lambda: not window("polaris-test-tv"))
    run("polaris-launch", "remove", "test-tv")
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
