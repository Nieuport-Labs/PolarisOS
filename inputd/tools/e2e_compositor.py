#!/usr/bin/env python3
"""End to end against a real headless polaris-compositor.

Checks the compositor IPC client, the game rule and Unicode typing via wtype.
Usage:  python tools/e2e_compositor.py /path/to/polaris-compositor   (needs foot, wtype)
"""
import asyncio
import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from polaris_inputd import compositor, gamerule, textinput     # noqa: E402

SAMPLE = ("Příliš žluťoučký kůň úpěl ďábelské ódy. PŘÍLIŠ ŽLUŤOUČKÝ KŮŇ! ěščřžýáíé "
          "\"'`$\\;|&<>(){}[] -k --help € \U0001f40e 日本")


async def until(check, what, timeout=10):
    end = asyncio.get_running_loop().time() + timeout
    while True:
        value = await check()
        if value:
            return value
        assert asyncio.get_running_loop().time() < end, f"timeout: {what}"
        await asyncio.sleep(0.1)


async def main(binary):
    work = Path(tempfile.mkdtemp())
    runtime = work / "run"
    runtime.mkdir(mode=0o700)
    typed = work / "typed"
    os.environ.update(XDG_RUNTIME_DIR=str(runtime), WLR_BACKENDS="headless", WLR_RENDERER="pixman",
                      WLR_LIBINPUT_NO_DEVICES="1", LANG="C.UTF-8")
    for name in ("WAYLAND_DISPLAY", "POLARIS_SOCKET", "DISPLAY"):
        os.environ.pop(name, None)
    term = f"stty raw -echo; exec cat > {typed}"
    server = await asyncio.create_subprocess_exec(
        binary, "--", "foot", "--app-id=polaris-shell", "sh", "-c", term,
        stdout=asyncio.subprocess.DEVNULL, stderr=(work / "log").open("wb"))
    game = None
    try:
        client = compositor.Client(poll=0.5, retry=0.2)       # default socket path
        windows = await until(client.list_windows, "home window")
        await until(lambda: asyncio.sleep(0, typed.exists()), "terminal ready")
        print("list_windows:", [(w["app_id"], w["active"], w["home"]) for w in windows])

        # a user service has no WAYLAND_DISPLAY: it must be discovered
        await asyncio.sleep(0.5)
        await textinput.WtypeTyper().type_text(SAMPLE)
        expected = SAMPLE.encode()

        async def arrived():
            return len(typed.read_bytes()) >= len(expected)
        await until(arrived, f"typed text, got {typed.read_bytes()!r}")
        assert typed.read_bytes() == expected, typed.read_bytes().decode(errors="replace")
        print(f"wtype delivered {len(SAMPLE)} characters unchanged:", typed.read_text())

        rule = gamerule.GameRule()
        states = []
        watch = asyncio.create_task(client.watch(lambda w: states.append(rule.active_game(w))))
        await until(lambda: asyncio.sleep(0, states[-1:] == [False]), "initial state")
        env = {**os.environ, "WAYLAND_DISPLAY": textinput.find_wayland_display()}
        game = await asyncio.create_subprocess_exec(
            "foot", "--app-id=steam_app_440", "sleep", "30", env=env,
            stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.DEVNULL)
        await until(lambda: asyncio.sleep(0, states[-1:] == [True]), "game detected")
        print("game window in foreground -> gamepad mapping suspended")
        assert await client.request("home") is not None
        await until(lambda: asyncio.sleep(0, states[-1:] == [False]), "home resumes")
        print("home -> mapping active again")
        watch.cancel()
        print("E2E passed")
    except BaseException:
        print((work / "log").read_text(errors="replace")[-3000:], file=sys.stderr)
        raise
    finally:
        for proc in (game, server):
            if proc and proc.returncode is None:
                proc.terminate()
                try:
                    await asyncio.wait_for(proc.wait(), 5)
                except asyncio.TimeoutError:
                    proc.kill()


if __name__ == "__main__":
    asyncio.run(asyncio.wait_for(main(sys.argv[1]), 60))
