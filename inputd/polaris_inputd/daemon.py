"""Wires the input sources to the virtual devices and follows the configuration."""
import asyncio
import logging
import os
import signal

from . import compositor, config
from .cec_manager import CecService
from .dispatcher import Dispatcher
from .gamepad import Manager
from .gamerule import GameRule
from .outputs import LazyBackend
from .remote_server import RemoteService
from .textinput import WtypeTyper

log = logging.getLogger(__name__)


class Daemon:
    def __init__(self, out=None, config_path=None, runtime_dir=None, socket=None):
        self.out = out if out is not None else LazyBackend()
        self.dispatcher = Dispatcher(self.out)
        ready = getattr(self.out, "ensure", lambda: True)
        self.gamepads = Manager(self.dispatcher, grab_allowed=ready)
        # Until the compositor tells us what is on screen, leave gamepads alone.
        self.gamepads.suspended = True
        self.rule = GameRule()
        self.compositor = compositor.Client(socket)
        self.watcher = config.Watcher(config_path)
        self.remote = RemoteService(self.dispatcher, WtypeTyper(),
                                    runtime_dir=runtime_dir or os.environ.get("XDG_RUNTIME_DIR"))
        self.cec = CecService(self.dispatcher)
        self.settings = config.Settings()
        self._stop = asyncio.Event()

    def stop(self):
        self._stop.set()

    def _windows(self, windows):
        # No compositor (another desktop, a console, a crash): stay out of the way.
        self.gamepads.set_suspended(windows is None or self.rule.active_game(windows))

    async def _config_loop(self):
        ticks = 0
        while True:
            changed = self.watcher.poll()
            if changed is not None:
                self.settings = changed
                await self.remote.apply(changed)
            elif ticks % 5 == 0:
                await self.remote.tick()
            if ticks % 5 == 0 and isinstance(self.out, LazyBackend):
                self.out.ensure()          # create the devices before the first key press
            ticks += 1
            await asyncio.sleep(1)

    async def _cec_loop(self):
        # Separate from the config loop: probing adapters may take seconds.
        while True:
            await self.cec.apply(self.settings)
            await self.cec.tick()
            await asyncio.sleep(1)

    async def _supervise(self, name, factory):
        """A failing part is restarted; it must not take the others down."""
        while True:
            try:
                await factory()
            except Exception:
                log.exception("%s failed; restarting it", name)
            await asyncio.sleep(3)

    async def run(self):
        parts = {
            "configuration": self._config_loop,
            "gamepads": self.gamepads.run,
            "compositor watch": lambda: self.compositor.watch(self._windows),
            "CEC": self._cec_loop,
        }
        tasks = [asyncio.create_task(self._supervise(n, f)) for n, f in parts.items()]
        try:
            await self._stop.wait()
        finally:
            for task in tasks:
                task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)
            await self.remote.close()
            await self.cec.close()
            self.dispatcher.release_all()
            self.out.close()


async def main():
    daemon = Daemon()
    loop = asyncio.get_running_loop()
    for number in (signal.SIGINT, signal.SIGTERM):
        loop.add_signal_handler(number, daemon.stop)
    await daemon.run()
