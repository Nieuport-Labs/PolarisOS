"""The whole daemon as a real process, against a fake compositor (no uinput needed)."""
import asyncio
import json
import os
import signal
import socket
import sys
from pathlib import Path

import aiohttp

from polaris_inputd import __main__ as cli
from polaris_inputd import daemon, remote_auth
from polaris_inputd.outputs import RecordingBackend

from helpers import run, until
from test_compositor import FakeCompositor, win

ROOT = Path(__file__).resolve().parent.parent


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def write_config(base, data):
    target = base / "polaris" / "config.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = target.with_suffix(".tmp")
    tmp.write_text(data if isinstance(data, str) else json.dumps(data))
    os.replace(tmp, target)


async def status(port):
    try:
        async with aiohttp.ClientSession() as s, s.get(f"http://127.0.0.1:{port}/") as r:
            return r.status
    except aiohttp.ClientError:
        return None


def test_process_applies_config_live_and_cleans_up(tmp_path):
    async def scenario():
        runtime = tmp_path / "run"
        runtime.mkdir(mode=0o700)
        env = {**os.environ, "XDG_CONFIG_HOME": str(tmp_path / "cfg"), "XDG_RUNTIME_DIR": str(runtime),
               "XDG_STATE_HOME": str(tmp_path / "state"), "PYTHONPATH": str(ROOT)}
        env.pop("POLARIS_SOCKET", None)
        state = runtime / "polaris-remote.json"
        port = free_port()
        proc = await asyncio.create_subprocess_exec(
            sys.executable, "-m", "polaris_inputd", env=env, stderr=asyncio.subprocess.PIPE)
        try:
            await asyncio.sleep(0.8)
            assert proc.returncode is None and not state.exists()
            write_config(tmp_path / "cfg", {"remote": {"phone": True, "port": port}})
            await until(state.exists)
            assert await status(port) == 200
            assert json.loads(state.read_text())["url"].endswith(f":{port}/")
            write_config(tmp_path / "cfg", "{broken")
            await until(lambda: not state.exists())
            assert await status(port) is None
            write_config(tmp_path / "cfg", {"remote": {"phone": True, "port": port},
                                            "experimental": {"cec": True, "cecPowerSync": True}})
            await until(state.exists)
            await asyncio.sleep(1.5)                      # CEC without hardware
            assert proc.returncode is None
            proc.send_signal(signal.SIGTERM)
            _, err = await asyncio.wait_for(proc.communicate(), 8)
        finally:
            if proc.returncode is None:
                proc.kill()
        log = err.decode()
        assert proc.returncode == 0, log
        assert not state.exists()
        assert "no usable adapter" in log and "Traceback" not in log, log
        assert json.dumps(port) and "pin" not in log.lower().replace("pairing", ""), log

    run(scenario(), timeout=40)


def test_game_in_foreground_suspends_gamepads(tmp_path):
    async def scenario():
        sock = str(tmp_path / "c.sock")
        fake = FakeCompositor()
        fake.windows = [win("polaris-shell", home=True)]
        await fake.start(sock)
        app = daemon.Daemon(RecordingBackend(), config_path=tmp_path / "config.json",
                            runtime_dir=tmp_path, socket=sock)
        app.gamepads.list_devices = lambda: []
        task = asyncio.create_task(app.run())
        await until(lambda: fake.subscribers)
        await until(lambda: not app.gamepads.suspended)
        fake.windows = [win("steam")]
        fake.emit({"event": "windows", "windows": fake.windows})
        await until(lambda: app.gamepads.suspended)
        fake.windows = [win("polaris-shell", home=True)]
        fake.emit({"event": "home"})
        await until(lambda: not app.gamepads.suspended)
        await fake.stop()                     # no compositor: hands off the gamepad
        await until(lambda: app.gamepads.suspended)
        app.stop()
        await asyncio.wait_for(task, 5)

    run(scenario())


def test_forget_devices_command(monkeypatch, tmp_path, capsys):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path))
    store = remote_auth.TokenStore()
    token = store.issue()
    assert cli.main(["forget-devices"]) == 0
    assert not store.verify(token)
    assert capsys.readouterr().out.strip()
