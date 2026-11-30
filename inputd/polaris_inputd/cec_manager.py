"""Experimental HDMI-CEC service: adapter detection, lifecycle and power sync."""
import asyncio
import glob
import logging
import time

from .cec_kernel import KernelAdapter
from .cec_lib import LibCecAdapter
from .cec_protocol import PowerSync, Protocol

log = logging.getLogger(__name__)
RESCAN = 30.0


async def detect_adapter(device_glob="/dev/cec*", libcec_module=None):
    """Kernel adapters first, then libcec.  Returns an opened adapter or None."""
    for path in sorted(glob.glob(device_glob)):
        adapter = KernelAdapter(path)
        try:
            adapter.open()
            return adapter
        except OSError as exc:
            log.debug("%s is not usable: %s", path, exc)
    adapter = LibCecAdapter(libcec_module)
    try:
        await asyncio.to_thread(adapter.open)
        return adapter
    except Exception as exc:         # missing module, no hardware, binding errors
        log.debug("libcec not usable: %s", exc)
    return None


async def systemctl_suspend():
    try:
        proc = await asyncio.create_subprocess_exec("systemctl", "suspend")
        if await proc.wait():
            log.error("systemctl suspend was refused (status %d)", proc.returncode)
    except OSError as exc:
        log.error("cannot run systemctl: %s", exc)


def _sleep_offset():
    """Grows by the time spent suspended."""
    return time.clock_gettime(time.CLOCK_BOOTTIME) - time.clock_gettime(time.CLOCK_MONOTONIC)


class CecService:
    def __init__(self, dispatcher, detect=detect_adapter, suspend=systemctl_suspend,
                 clock=time.monotonic):
        self.d = dispatcher
        self.detect = detect
        self.suspend = suspend
        self.clock = clock
        self.adapter = None
        self.wanted = (False, False)          # (remote keys, power sync)
        self.power = PowerSync(self._wake_tv, clock=clock)
        self._protocol = None
        self._next_scan = 0.0
        self._reported = False
        self._offset = _sleep_offset()
        self._lock = asyncio.Lock()
        dispatcher.on_activity(self.power.activity)

    async def apply(self, settings):
        async with self._lock:
            wanted = (settings.cec, settings.cec_power_sync)
            if wanted == self.wanted:
                return
            self._stop()
            self.wanted = wanted
            self._reported = False
            self._next_scan = 0.0
            if any(wanted):
                await self._start()

    async def tick(self):
        async with self._lock:
            if not any(self.wanted):
                return
            offset = _sleep_offset()
            resumed, self._offset = offset - self._offset > 2.0, offset
            if self.adapter is None:
                if self.clock() >= self._next_scan:
                    await self._start()
                return
            if resumed:
                self.power.resumed()
            if self.power.due():
                await self.suspend()

    async def close(self):
        async with self._lock:
            self.wanted = (False, False)
            self._stop()

    async def _start(self):
        self._next_scan = self.clock() + RESCAN
        adapter = await self.detect()
        if adapter is None:
            if not self._reported:
                log.info("CEC is enabled but there is no usable adapter (no accessible "
                         "/dev/cec* and no libcec device); continuing without CEC")
                self._reported = True
            return
        keys, power_sync = self.wanted
        self.adapter = adapter
        self._protocol = Protocol(self.d, adapter.send, adapter.address, power=self.power,
                                  reply=adapter.reply, keys=keys, clock=self.clock)
        try:
            adapter.start(lambda *event, source=adapter: self._event(source, *event))
            log.info("CEC (experimental) using %s", adapter.description)
            self._reported = False
            self.power.enable(power_sync)
        except Exception:
            log.exception("could not start CEC")
            self._stop()

    def _event(self, source, kind, *args):
        if source is not self.adapter:
            return                            # late callback from a closed adapter
        try:
            if kind == "message":
                self._protocol.handle(args[0])
            elif kind == "press":
                self._protocol.key_press(args[0])
            elif kind == "release":
                self._protocol.key_release()
            elif kind == "lost":
                self._stop()
                self._next_scan = self.clock() + RESCAN
        except Exception:
            log.exception("error while handling a CEC event")

    def _wake_tv(self):
        if self.adapter is not None:
            try:
                self.adapter.wake_tv()
            except Exception:
                log.exception("could not wake the TV")

    def _stop(self):
        self.power.enable(False)
        adapter, self.adapter, self._protocol = self.adapter, None, None
        if adapter is not None:
            try:
                adapter.close()
            except Exception:
                log.exception("error while closing the CEC adapter")
