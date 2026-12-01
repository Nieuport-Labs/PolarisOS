"""End to end checks with a real headless Chromium started by polaris-launch."""
import functools
import http.server
import json
import os
import shutil
import threading
import time
import urllib.request
from pathlib import Path

import pytest

from conftest import ROOT

if not shutil.which("chromium"):
    pytest.skip("chromium is not installed", allow_module_level=True)
websockets = pytest.importorskip("websockets.sync.client")

FIXTURES = ROOT / "tests" / "fixtures"
# --no-sandbox only because an unprivileged Docker container forbids the namespaces the
# sandbox needs; polaris-launch itself never passes it.
HEADLESS = ("--headless=new --remote-debugging-port=0 --disable-gpu --disable-component-update "
            "--window-size=1280,720 --no-sandbox")


@pytest.fixture
def server():
    requests = []

    class Handler(http.server.SimpleHTTPRequestHandler):
        def do_GET(self):
            requests.append(self.path)
            if self.path.startswith("/ads/"):
                self.send_response(200)
                self.send_header("Content-Type", "text/javascript")
                self.end_headers()
                self.wfile.write(b"window.adLoaded = true;")
                return
            super().do_GET()

        def end_headers(self):
            self.send_header("Cache-Control", "no-store")
            super().end_headers()

        def log_message(self, *a):
            pass

    handler = functools.partial(Handler, directory=str(FIXTURES))
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    srv.daemon_threads = True
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    srv.url = f"http://127.0.0.1:{srv.server_port}"
    srv.requests = requests
    yield srv
    srv.shutdown()


class Page:
    CODES = {"ArrowLeft": 37, "ArrowUp": 38, "ArrowRight": 39, "ArrowDown": 40,
             "Enter": 13, "Escape": 27, "F2": 113}

    def __init__(self, profile: Path, url_part: str):
        end = time.time() + 30
        target = None
        while target is None:
            assert time.time() < end, "Chromium did not open the page"
            try:
                self.port = int((profile / "DevToolsActivePort").read_text().split()[0])
                with urllib.request.urlopen(f"http://127.0.0.1:{self.port}/json/list", timeout=2) as r:
                    target = next((t for t in json.load(r)
                                   if t["type"] == "page" and url_part in t["url"]), None)
            except (OSError, ValueError, IndexError):
                pass
            time.sleep(0.1)
        self.ws = websockets.connect(target["webSocketDebuggerUrl"], max_size=None)
        self.n = 0

    def targets(self):
        with urllib.request.urlopen(f"http://127.0.0.1:{self.port}/json/list", timeout=2) as r:
            return [(t["type"], t["url"]) for t in json.load(r)]

    def call(self, method, **params):
        self.n += 1
        self.ws.send(json.dumps({"id": self.n, "method": method, "params": params}))
        while True:
            msg = json.loads(self.ws.recv(timeout=20))
            if msg.get("id") == self.n:
                assert "error" not in msg, msg
                return msg["result"]

    def js(self, expression):
        r = self.call("Runtime.evaluate", expression=expression, returnByValue=True, awaitPromise=True)
        assert "exceptionDetails" not in r, r["exceptionDetails"]
        return r["result"].get("value")

    def wait(self, expression, timeout=10):
        end = time.time() + timeout
        while time.time() < end:
            try:
                if self.js(expression):
                    return True
            except AssertionError:
                pass
            time.sleep(0.1)
        return False

    def key(self, key, hold=0.0):
        """A trusted key press, as the remote control would produce it."""
        p = {"key": key, "code": key, "windowsVirtualKeyCode": self.CODES[key]}
        down = {**p, "text": "\r"} if key == "Enter" else p
        self.call("Input.dispatchKeyEvent", type="keyDown", **down)
        time.sleep(hold)
        self.call("Input.dispatchKeyEvent", type="keyUp", **p)
        time.sleep(0.2)

    def focused(self):
        return self.js("(document.activeElement && document.activeElement.id) || ''")


class Browser:
    def __init__(self, env):
        self.env = env
        self.pids = []
        self.pid = None

    def open(self, id, page="grid.html", **extra):
        profile = self.env.data / "polaris/profiles/chromium" / id
        (profile / "DevToolsActivePort").unlink(missing_ok=True)
        self.env.ok(id, **{"PATH": f"{self.env.bin}:/usr/bin:/bin",
                           "POLARIS_BROWSER_EXTRA_FLAGS": HEADLESS,
                           "POLARIS_UBOL_DIR": str(FIXTURES / "blocker"), **extra})
        self.pid = json.loads((self.env.runtime / f"polaris-launch/{id}.json").read_text())["pid"]
        self.pids.append(self.pid)
        p = Page(profile, page)
        # Not the initial empty document, which also reports "complete".
        assert p.wait(f"location.href.includes('{page}') && document.readyState === 'complete'"),             (p.js("[location.href, document.readyState]"), p.targets())
        time.sleep(0.8)
        return p

    def close(self, page):
        try:
            page.call("Browser.close")
        except Exception:
            pass
        end = time.time() + 15
        while time.time() < end:
            try:
                with open(f"/proc/{self.pid}/stat") as f:
                    if f.read().rsplit(")", 1)[1].split()[0] == "Z":
                        break
            except OSError:
                break
            time.sleep(0.1)
        self.kill()
        time.sleep(0.5)

    def kill(self):
        for pid in self.pids:
            try:
                os.killpg(pid, 9)
            except OSError:
                pass


@pytest.fixture
def browser(env):
    b = Browser(env)
    yield b
    b.kill()


def app(env, server, id="t", **web):
    env.manifest(id, web={"url": server.url + "/grid.html", "inputMode": "pointer", **web})


CURSOR = "getComputedStyle(document.getElementById('polaris-cursor')).display"


def test_spatial_navigation(env, server, browser):
    app(env, server)
    p = browser.open("t")
    p.key("ArrowDown")
    assert p.focused() == "a1"
    assert p.js("getComputedStyle(document.getElementById('polaris-focus-ring')).display") == "block"
    p.key("ArrowRight")
    assert p.focused() == "a2"
    p.key("ArrowDown")
    assert p.focused() == "b2"
    p.key("Enter")
    assert p.js("clicks") == ["b2"]  # a div[role=button] is activated exactly once
    p.key("ArrowLeft")
    p.key("Enter")
    assert p.js("clicks") == ["b2", "b1"]  # and so is a native button
    p.key("ArrowDown")
    assert p.focused() == "c1"
    p.js("document.activeElement.setSelectionRange(2, 2)")
    p.key("ArrowRight")
    assert p.focused() == "c1" and p.js("document.activeElement.selectionStart") == 3
    p.key("Escape")
    assert p.focused() == ""
    p.js("document.getElementById('c2').focus()")
    p.key("ArrowRight")
    assert p.focused() != "hidden"  # the invisible button is skipped
    p.js("document.getElementById('own').focus()")
    p.key("ArrowUp")
    assert p.focused() == "own" and p.js("window.ownHandled")  # the site's handler wins


def test_virtual_cursor(env, server, browser):
    app(env, server)
    p = browser.open("t")
    p.key("Enter", hold=1.0)
    assert p.js(CURSOR) == "block"
    position = ("(() => { const s = document.getElementById('polaris-cursor').style;"
                " return [parseInt(s.left), parseInt(s.top)]; })()")
    x, y = p.js("(() => { const r = document.getElementById('c2').getBoundingClientRect();"
                " return [r.left + r.width / 2, r.top + r.height / 2]; })()")
    start = p.js(position)
    for _ in range(100):
        cx, cy = p.js(position)
        if abs(cx - x) < 60 and abs(cy - y) < 25:
            break
        if abs(cx - x) >= 60:
            p.key("ArrowRight" if cx < x else "ArrowLeft")
        else:
            p.key("ArrowDown" if cy < y else "ArrowUp")
    assert p.js(position) != start
    p.key("Enter")
    assert p.js("clicks") == ["c2"]
    p.key("Escape")
    assert p.js(CURSOR) == "none"
    p.key("F2")
    assert p.js(CURSOR) == "block"


def test_escape_goes_back(env, server, browser):
    app(env, server)
    p = browser.open("t")
    p.key("ArrowDown")
    p.key("ArrowRight")
    p.key("ArrowRight")
    assert p.focused() == "a3"
    p.key("Enter")
    assert p.wait("document.title === 'second'")
    time.sleep(0.8)
    p.key("Escape")
    assert p.wait("document.title === 'grid'")


def test_site_with_own_tv_interface_is_left_alone(env, server, browser):
    app(env, server, inputMode="dpad", spatialNav=False, codecs="all")
    p = browser.open("t")
    p.key("ArrowDown")
    assert p.focused() == ""
    assert p.js("document.getElementById('polaris-focus-ring')") is None
    codecs = p.js("window.codecs")
    assert codecs["av1"] is True and codecs["vp9"] is True


def test_codec_override_applies_to_page_scripts(env, server, browser):
    app(env, server, codecs="h264")
    p = browser.open("t")
    codecs = p.js("window.codecs")
    assert codecs["av1"] is False and codecs["vp9"] is False
    assert p.js("typeof window.__polarisConfig") == "undefined"


def test_user_agent_is_applied(env, server, browser):
    app(env, server, userAgent="PolarisTest/1.0 (SMART-TV)")
    p = browser.open("t")
    assert p.js("navigator.userAgent") == "PolarisTest/1.0 (SMART-TV)"


def test_adblock_toggle_changes_behaviour_in_the_same_profile(env, server, browser):
    app(env, server)
    for enabled in (True, False, True):
        env.user_config({"browser": {"engine": "chromium", "adblock": enabled}})
        p = browser.open("t")
        time.sleep(1.0)  # give a freshly loaded extension time to register its rules
        server.requests.clear()
        p.call("Page.reload", ignoreCache=True)
        time.sleep(0.5)
        assert p.wait("document.readyState === 'complete'")
        time.sleep(0.5)
        assert "/grid.html" in server.requests
        assert ("/ads/ad.js" in server.requests) is (not enabled), enabled
        assert p.js("window.adLoaded === true") is (not enabled)
        browser.close(p)


@pytest.mark.skipif(not os.environ.get("POLARIS_REAL_UBOL"),
                    reason="set POLARIS_REAL_UBOL to an unpacked uBlock Origin Lite")
def test_real_ubol_blocks_a_known_ad_host(env, server, browser):
    app(env, server)
    p = browser.open("t", POLARIS_UBOL_DIR=os.environ["POLARIS_REAL_UBOL"])
    time.sleep(5)
    result = p.js("new Promise(done => { const s = document.createElement('script');"
                  "s.src = 'https://pagead2.googlesyndication.com/pagead/js/adsbygoogle.js';"
                  "s.onload = () => done('loaded'); s.onerror = () => done('blocked');"
                  "document.head.append(s); })")
    assert result == "blocked"


@pytest.mark.skipif(not Path("/etc/chromium/policies/managed/polaris.json").exists(),
                    reason="policies are not installed (see README)")
def test_installed_policies_are_accepted(env, server, browser):
    app(env, server)
    p = browser.open("t")
    p.call("Page.navigate", url="chrome://policy/")
    time.sleep(3)
    report = p.js("""(() => {
      const out = [];
      const walk = (root) => root.querySelectorAll('*').forEach((el) => {
        if (el.localName === 'policy-row' && el.shadowRoot) {
          const text = (s) => el.shadowRoot.querySelector(s)?.textContent.trim() || '';
          out.push([text('.name'), text('.messages')]);
        }
        if (el.shadowRoot) walk(el.shadowRoot);
      });
      walk(document);
      return out;
    })()""")
    wanted = set(json.loads((ROOT / "policies/chromium.json").read_text()))
    rows = {name: message for name, message in report if name in wanted}
    print(rows)
    assert set(rows) == wanted, wanted - set(rows)
    bad = {n: m for n, m in rows.items() if m and m != "OK"}
    assert not bad, bad


@pytest.mark.skipif(not os.environ.get("POLARIS_OFFLINE"),
                    reason="needs the component updater, so only run without a network "
                           "(docker --network none, POLARIS_OFFLINE=1) to download nothing")
def test_widevine_component_is_registered(env, server, browser):
    app(env, server)
    p = browser.open("t", POLARIS_BROWSER_EXTRA_FLAGS=HEADLESS.replace("--disable-component-update", ""))
    p.call("Page.navigate", url="chrome://components/")
    text = ""
    for _ in range(20):
        time.sleep(2)
        p.call("Page.reload")
        time.sleep(1)
        text = p.js("""(() => { let s = ''; const walk = (r) => {
          for (const n of r.childNodes) {
            if (n.nodeType === 3) s += n.textContent;
            else { if (n.shadowRoot) walk(n.shadowRoot); walk(n); }
          } }; walk(document.body); return s; })()""")
        if "Widevine" in text:
            break
    assert "Widevine Content Decryption Module" in text, " ".join(text.split())


def test_pages_see_a_dark_colour_scheme(env, server, browser):
    app(env, server)
    p = browser.open("t")
    assert p.js("matchMedia('(prefers-color-scheme: dark)').matches") is True
