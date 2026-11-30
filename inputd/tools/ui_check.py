#!/usr/bin/env python3
"""Drive the real phone UI in headless Chromium: assert behaviour and take screenshots.

Run from inputd/ (needs chromium and python-aiohttp):  python tools/ui_check.py
Input is recorded instead of being injected; nothing touches /dev/uinput.
"""
import asyncio
import base64
import itertools
import json
import shutil
import sys
import tempfile
from pathlib import Path

import aiohttp
from aiohttp import web
from evdev import ecodes as e

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from polaris_inputd import remote_auth, remote_server          # noqa: E402
from polaris_inputd.config import Settings                     # noqa: E402
from polaris_inputd.dispatcher import Dispatcher               # noqa: E402
from polaris_inputd.outputs import RecordingBackend            # noqa: E402

SHOTS = Path(__file__).resolve().parent.parent / "screenshots"


class Typer:
    def __init__(self):
        self.texts = []

    async def type_text(self, text):
        self.texts.append(text)


class Page:
    def __init__(self, ws):
        self.ws, self.ids, self.waiting, self.problems = ws, itertools.count(1), {}, []
        self.reader = asyncio.create_task(self._read())

    async def _read(self):
        async for frame in self.ws:
            data = json.loads(frame.data)
            if "id" in data:
                self.waiting.pop(data["id"]).set_result(data)
            elif data.get("method") in ("Runtime.exceptionThrown", "Log.entryAdded"):
                self.problems.append(data["params"])

    async def call(self, method, **params):
        number = next(self.ids)
        future = self.waiting[number] = asyncio.get_running_loop().create_future()
        await self.ws.send_json({"id": number, "method": method, "params": params})
        reply = await asyncio.wait_for(future, 15)
        if "error" in reply:
            raise RuntimeError(f"{method}: {reply['error']}")
        return reply["result"]

    async def js(self, expression):
        result = await self.call("Runtime.evaluate", expression=expression, returnByValue=True,
                                 awaitPromise=True)
        return result["result"].get("value")

    async def until(self, expression):
        for _ in range(200):
            if await self.js(expression):
                return
            await asyncio.sleep(0.05)
        state = await self.js("location.href + ' | ' + document.body.innerHTML.slice(0, 300)")
        raise AssertionError(f"never true: {expression}; console: {self.problems}")

    async def centre(self, selector):
        return await self.js(
            f"(()=>{{const r=document.querySelector('{selector}').getBoundingClientRect();"
            "return [r.x+r.width/2, r.y+r.height/2]})()")

    async def mouse(self, kind, x, y):
        await self.call("Input.dispatchMouseEvent", type=kind, x=x, y=y, button="left",
                        buttons=0 if kind == "mouseReleased" else 1, clickCount=1)

    async def tap(self, selector, hold=0.0):
        x, y = await self.centre(selector)
        await self.mouse("mousePressed", x, y)
        await asyncio.sleep(hold)
        await self.mouse("mouseReleased", x, y)
        await asyncio.sleep(0.08)

    async def size(self, width, height):
        await self.call("Emulation.setDeviceMetricsOverride", width=width, height=height,
                        deviceScaleFactor=2, mobile=True)
        await asyncio.sleep(0.25)

    async def shot(self, name):
        # no control may be clipped or pushed off screen
        overflow = await self.js(
            "Array.from(document.querySelectorAll('button,input,textarea'))"
            ".filter(b=>b.offsetParent).filter(b=>{const r=b.getBoundingClientRect();"
            "return r.left<-0.5||r.right>innerWidth+0.5||r.bottom>innerHeight+0.5||r.top<-0.5})"
            ".map(b=>b.id||b.dataset.k||b.textContent.trim())")
        small = await self.js(
            "Array.from(document.querySelectorAll('button')).filter(b=>b.offsetParent)"
            ".filter(b=>{const r=b.getBoundingClientRect();return r.width<36||r.height<36})"
            ".map(b=>b.id||b.dataset.k)")
        data = await self.call("Page.captureScreenshot", format="png")
        (SHOTS / f"{name}.png").write_bytes(base64.b64decode(data["data"]))
        print(f"  shot {name}: offscreen={overflow} small={small}")
        assert not overflow and not small, name


async def main():
    SHOTS.mkdir(exist_ok=True)
    out, typer = RecordingBackend(), Typer()
    dispatcher = Dispatcher(out)
    pairing = remote_auth.Pairing()
    tmp = Path(tempfile.mkdtemp())
    tokens = remote_auth.TokenStore(tmp / "tokens.json")
    app = remote_server.create_app(dispatcher, typer, pairing, tokens, lambda: Settings(phone=True))
    runner = web.AppRunner(app, shutdown_timeout=1)
    await runner.setup()
    await web.TCPSite(runner, "127.0.0.1", 8787).start()
    browser = await asyncio.create_subprocess_exec(
        shutil.which("chromium"), "--headless=new", "--no-sandbox", "--disable-gpu",
        "--hide-scrollbars", "--remote-debugging-port=9333", f"--user-data-dir={tmp}/profile",
        "about:blank", stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.DEVNULL)
    try:
        async with aiohttp.ClientSession() as session:
            for _ in range(200):
                try:
                    async with session.get("http://127.0.0.1:9333/json/list") as r:
                        target = next(t for t in await r.json() if t["type"] == "page")
                    break
                except (aiohttp.ClientError, StopIteration):
                    await asyncio.sleep(0.1)
            async with session.ws_connect(target["webSocketDebuggerUrl"], max_msg_size=0) as ws:
                page = Page(ws)
                await scenario(page, out, typer, pairing, dispatcher, tokens)
                page.reader.cancel()
    finally:
        browser.terminate()
        await browser.wait()
        await runner.cleanup()
        shutil.rmtree(tmp, ignore_errors=True)


def keys(out):
    return [ev[1] for ev in out.events if ev[0] == "key" and ev[2] == 1]


async def scenario(page, out, typer, pairing, dispatcher, tokens):
    for domain in ("Page", "Runtime", "Log"):
        await page.call(f"{domain}.enable")
    await page.size(390, 844)
    await page.call("Page.navigate", url="http://127.0.0.1:8787/")
    await page.until("document.querySelector('#pairing') && !document.querySelector('#pairing').hidden")
    assert await page.js("document.documentElement.lang") == "cs"
    await page.shot("01-pairing-cs")

    wrong = "000000" if pairing.pin != "000000" else "111111"
    await page.js("document.querySelector('#pin').focus()")
    await page.call("Input.insertText", text=wrong)
    await page.until("document.querySelector('#pairError').textContent.startsWith('Nesprávný')")
    await page.shot("02-pairing-wrong-pin")
    await page.js("document.querySelector('#pin').select()")
    await page.call("Input.insertText", text=pairing.pin)
    await page.until("!document.querySelector('#remote').hidden && !document.body.classList.contains('offline')")
    print("  paired through the UI")
    await page.shot("03-remote-cs")

    for key in ("up", "down", "left", "right", "ok", "back", "home", "menu", "volume_down", "mute",
                "volume_up", "prev", "play_pause", "next"):
        await page.tap(f'#tab-pad [data-k="{key}"]')
    assert keys(out) == [e.KEY_UP, e.KEY_DOWN, e.KEY_LEFT, e.KEY_RIGHT, e.KEY_ENTER, e.KEY_ESC,
                         e.KEY_HOMEPAGE, e.KEY_COMPOSE, e.KEY_VOLUMEDOWN, e.KEY_MUTE, e.KEY_VOLUMEUP,
                         e.KEY_PREVIOUSSONG, e.KEY_PLAYPAUSE, e.KEY_NEXTSONG], keys(out)
    out.events.clear()
    await page.tap('#tab-pad [data-k="right"]', hold=1.0)
    count = len(keys(out))
    await asyncio.sleep(0.5)
    assert 4 <= count <= 8 and len(keys(out)) == count, (count, len(keys(out)))
    print(f"  hold-to-repeat sent {count} presses and stopped on release")

    await page.tap("#pointer")
    await page.until("document.querySelector('#pointer').getAttribute('aria-pressed')==='true'")
    assert dispatcher.pointer
    await page.shot("04-remote-cursor-mode")
    await page.tap("#pointer")

    await page.tap('#tabs [data-tab="touch"]')
    await page.shot("05-touchpad")
    out.events.clear()
    x, y = await page.centre("#surface")
    await page.mouse("mousePressed", x, y)
    for step in range(1, 11):
        await page.mouse("mouseMoved", x + step * 8, y + step * 3)
        await asyncio.sleep(0.02)
    await page.mouse("mouseReleased", x + 80, y + 30)
    await asyncio.sleep(0.3)
    moves = [ev for ev in out.events if ev[0] == "move"]
    assert sum(m[1] for m in moves) > 80 and not [ev for ev in out.events if ev[0] == "button"], out.events
    out.events.clear()
    await page.tap("#surface")
    assert out.events == [("button", e.BTN_LEFT, 1), ("button", e.BTN_LEFT, 0)], out.events
    print("  touchpad drag moves, tap clicks")

    # two fingers: scroll, then two-finger tap
    await page.call("Emulation.setTouchEmulationEnabled", enabled=True, maxTouchPoints=2)

    async def touch(kind, points):
        await page.call("Input.dispatchTouchEvent", type=kind,
                        touchPoints=[{"x": px, "y": py, "id": i} for i, (px, py) in enumerate(points)])

    out.events.clear()
    await touch("touchStart", [(x - 40, y), (x + 40, y)])
    for step in range(1, 9):
        await touch("touchMove", [(x - 40, y - step * 15), (x + 40, y - step * 15)])
        await asyncio.sleep(0.02)
    await touch("touchEnd", [])
    await asyncio.sleep(0.3)
    scrolled = sum(ev[2] for ev in out.events if ev[0] == "scroll")
    assert scrolled >= 2 and not [ev for ev in out.events if ev[0] != "scroll"], out.events
    out.events.clear()
    await touch("touchStart", [(x - 40, y), (x + 40, y)])
    await touch("touchEnd", [])
    await asyncio.sleep(0.3)
    assert out.events == [("button", e.BTN_RIGHT, 1), ("button", e.BTN_RIGHT, 0)], out.events
    print("  two-finger scroll and right click work")
    await page.call("Emulation.setTouchEmulationEnabled", enabled=False)

    await page.tap('#tabs [data-tab="type"]')
    sample = "Příliš žluťoučký kůň úpěl ďábelské ódy 🐎"
    await page.js("document.querySelector('#text').focus()")
    await page.call("Input.insertText", text=sample)
    await page.shot("06-keyboard")
    out.events.clear()
    await page.tap("#andEnter")
    await page.tap("#send")
    await page.until("document.querySelector('#typeResult').textContent==='Napsáno'")
    await asyncio.sleep(0.2)
    assert typer.texts == [sample] and keys(out) == [e.KEY_ENTER], (typer.texts, keys(out))
    print("  Czech text and Enter delivered")

    await page.tap("#lang")
    await page.until("document.documentElement.lang==='en'")
    await page.tap('#tabs [data-tab="pad"]')
    await page.shot("07-remote-en")
    await page.size(360, 600)
    await page.shot("08-remote-small-phone")
    for name in ("touch", "type"):
        await page.tap(f'#tabs [data-tab="{name}"]')
        await page.shot(f"09-small-{name}")
    await page.size(390, 844)

    # revocation sends the phone back to pairing
    await page.tap('#tabs [data-tab="pad"]')
    app_events = len(out.events)
    tokens.forget_all()
    await page.tap('#tab-pad [data-k="ok"]')
    await page.until("!document.querySelector('#pairing').hidden")
    assert len(out.events) == app_events
    print("  revoked phone returns to pairing")
    problems = [p for p in page.problems
                if "403" not in json.dumps(p)]      # the deliberate wrong PIN
    assert not problems, problems
    print("  no console errors or CSP violations")


if __name__ == "__main__":
    asyncio.run(asyncio.wait_for(main(), 80))
    print("UI check passed")
