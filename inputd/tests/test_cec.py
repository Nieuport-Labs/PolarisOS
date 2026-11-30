import asyncio
import ctypes
import errno
import shutil
import subprocess
import sys
import types
from pathlib import Path

import pytest
from evdev import ecodes as e

from polaris_inputd import cec_kernel, cec_lib, cec_manager, cec_protocol
from polaris_inputd.config import Settings

from helpers import make_dispatcher, run, until


class Proto:
    def __init__(self, reply=True, keys=True):
        self.d, self.out, self.clock = make_dispatcher()
        self.sent, self.suspends, self.wakes = [], [], []
        self.power = cec_protocol.PowerSync(lambda: self.wakes.append(1), clock=self.clock)
        self.p = cec_protocol.Protocol(self.d, self.sent.append, address=lambda: (4, 0x1000),
                                       power=self.power, reply=reply, keys=keys, clock=self.clock)

    def rx(self, *data):
        self.p.handle(bytes(data))

    def press(self, code):
        self.rx(0x04, 0x44, code)

    def release(self):
        self.rx(0x04, 0x45)

    def downs(self):
        return [ev[1] for ev in self.out.events if ev[0] == "key" and ev[2] == 1]


@pytest.mark.parametrize("code,key", [
    (0x00, e.KEY_ENTER), (0x01, e.KEY_UP), (0x02, e.KEY_DOWN), (0x03, e.KEY_LEFT),
    (0x04, e.KEY_RIGHT), (0x0D, e.KEY_ESC), (0x91, e.KEY_ESC), (0x09, e.KEY_HOMEPAGE),
    (0x0A, e.KEY_COMPOSE), (0x0B, e.KEY_COMPOSE), (0x41, e.KEY_VOLUMEUP),
    (0x44, e.KEY_PLAYPAUSE), (0x46, e.KEY_PLAYPAUSE), (0x45, e.KEY_STOPCD),
    (0x4B, e.KEY_NEXTSONG), (0x4C, e.KEY_PREVIOUSSONG)])
def test_remote_keys(code, key):
    p = Proto()
    p.press(code)
    p.release()
    assert p.downs() == [key]


@pytest.mark.parametrize("code", [0x40, 0x6B, 0x6C, 0x6D])
def test_power_keys_do_nothing(code):
    p = Proto()
    p.press(code)
    p.release()
    assert p.out.events == [] and p.sent == []


def test_blue_button_toggles_pointer():
    p = Proto()
    p.press(0x71)
    p.release()
    assert p.d.pointer


def test_held_arrow_repeats_at_limited_rate():
    p = Proto()
    for _ in range(20):                 # TV repeats "pressed" every 100 ms for 2 s
        p.press(0x02)
        p.clock.t += 0.1
    p.release()
    assert 8 <= len(p.downs()) <= 17
    p.press(0x02)
    assert p.downs()[-1] == e.KEY_DOWN


def test_held_ok_does_not_repeat_and_lost_release_recovers():
    p = Proto()
    for _ in range(8):
        p.press(0x00)
        p.clock.t += 0.2
    assert p.downs() == [e.KEY_ENTER]
    p.clock.t += 2                      # release was lost
    p.press(0x00)
    assert p.downs() == [e.KEY_ENTER] * 2


def test_long_back_goes_home_once():
    p = Proto()
    for _ in range(8):
        p.press(0x0D)
        p.clock.t += 0.3
    p.release()
    assert p.downs() == [e.KEY_ESC, e.KEY_HOMEPAGE]
    p.out.events.clear()                # remotes that only send press ... release
    p.press(0x0D)
    p.clock.t += 1.5
    p.release()
    assert p.downs() == [e.KEY_ESC, e.KEY_HOMEPAGE]


def test_keys_ignored_when_only_power_sync_is_enabled():
    p = Proto(keys=False)
    p.press(0x00)
    assert p.out.events == []


def test_replies():
    p = Proto()
    p.rx(0x04, 0x8F)
    assert p.sent.pop() == bytes([0x40, 0x90, 0x00])
    p.rx(0x04, 0x8D, 0x02)
    assert p.sent.pop() == bytes([0x40, 0x8E, 0x00])
    p.rx(0x04, 0x1A, 0x01)
    assert p.sent.pop() == bytes([0x40, 0x00, 0x1A, 0x00])
    p.rx(0x0F, 0x86, 0x20, 0x00)                    # some other input selected
    assert p.sent == []
    p.rx(0x0F, 0x86, 0x10, 0x00)                    # our input selected
    assert p.sent.pop() == bytes([0x4F, 0x82, 0x10, 0x00])
    p.rx(0x0F, 0x85)
    assert p.sent.pop() == bytes([0x4F, 0x82, 0x10, 0x00])
    p.rx(0x8F, 0x82, 0x30, 0x00)                    # another device took over
    p.rx(0x0F, 0x85)
    assert p.sent == []


def test_polls_and_garbage_ignored():
    p = Proto()
    for data in [b"", b"\x04", bytes([0x04, 0x44]), bytes([0x04, 0xEE, 1, 2]), bytes([0x0F, 0x86, 1]),
                 bytes([0x04, 0x90])]:
        p.p.handle(data)
    assert p.out.events == []


def test_no_replies_in_libcec_mode_and_keys_come_from_callback():
    p = Proto(reply=False)
    p.rx(0x04, 0x8F)
    p.press(0x00)                                  # duplicated by libcec's key callback
    assert p.sent == [] and p.out.events == []
    p.p.key_press(0x00)
    p.p.key_release()
    assert p.downs() == [e.KEY_ENTER]


def standby(p):
    p.rx(0x0F, 0x36)


def test_power_sync_suspends_after_delay_and_can_be_cancelled():
    p = Proto()
    p.power.enable(True)
    assert p.wakes == [1]
    standby(p)
    p.clock.t += 40
    assert p.power.due() is False               # grace period after start
    p.clock.t += 100
    standby(p)
    p.clock.t += 20
    assert not p.power.due()
    p.clock.t += 15
    assert p.power.due() is True
    assert p.power.due() is False               # only once
    for cancel in (lambda: p.rx(0x04, 0x90, 0x00), lambda: p.rx(0x0F, 0x86, 0x10, 0x00),
                   p.power.activity):
        standby(p)
        cancel()
        p.clock.t += 60
        assert not p.power.due()


def test_power_sync_only_from_tv_and_only_when_enabled():
    p = Proto()
    p.clock.t += 1000
    standby(p)
    p.clock.t += 60
    assert not p.power.due() and p.wakes == []
    p.power.enable(True)
    p.clock.t += 1000
    p.p.handle(bytes([0x5F, 0x36]))              # from an AV receiver, not the TV
    p.clock.t += 60
    assert not p.power.due()
    standby(p)
    p.power.enable(False)
    p.clock.t += 60
    assert not p.power.due()


def test_power_sync_after_resume():
    p = Proto()
    p.power.enable(True)
    p.clock.t += 1000
    standby(p)
    p.power.resumed()
    p.clock.t += 40
    assert not p.power.due() and p.wakes == [1, 1]
    standby(p)                                   # still inside the grace period
    p.clock.t += 40
    assert not p.power.due()


# -- kernel adapter ---------------------------------------------------------------

class FakeKernel:
    def __init__(self, caps=0x1F, configured=0, flags=0):
        self.caps = caps
        self.addrs = cec_kernel.LogAddrs()
        self.addrs.num_log_addrs = configured
        self.addrs.flags = flags
        self.addrs.log_addr[0] = 4 if configured else 0xFF
        self.inbox, self.sent, self.modes, self.configs, self.closed = [], [], [], [], []

    def open(self, path, flags):
        return 99

    def close(self, fd):
        self.closed.append(fd)

    def ioctl(self, fd, request, arg):
        if request == cec_kernel.CEC_ADAP_G_CAPS:
            arg.capabilities = self.caps
        elif request == cec_kernel.CEC_S_MODE:
            self.modes.append(arg.value)
        elif request == cec_kernel.CEC_ADAP_G_PHYS_ADDR:
            arg.value = 0x2000
        elif request == cec_kernel.CEC_ADAP_G_LOG_ADDRS:
            ctypes.memmove(ctypes.byref(arg), ctypes.byref(self.addrs), ctypes.sizeof(arg))
        elif request == cec_kernel.CEC_ADAP_S_LOG_ADDRS:
            self.configs.append((arg.num_log_addrs, arg.flags, bytes(arg.osd_name)))
            ctypes.memmove(ctypes.byref(self.addrs), ctypes.byref(arg), ctypes.sizeof(arg))
            self.addrs.log_addr[0] = 4 if arg.num_log_addrs else 0xFF
        elif request == cec_kernel.CEC_TRANSMIT:
            self.sent.append(bytes(arg.msg[: arg.len]))
        elif request == cec_kernel.CEC_RECEIVE:
            if not self.inbox:
                raise OSError(errno.EAGAIN, "empty")
            item = self.inbox.pop(0)
            if isinstance(item, OSError):
                raise item
            data, rx, tx = item
            arg.len, arg.rx_status, arg.tx_status = len(data), rx, tx
            arg.msg[: len(data)] = data
        else:
            raise AssertionError(hex(request))


def adapter(fake):
    return cec_kernel.KernelAdapter("/dev/cec0", system=fake)


def test_kernel_adapter_configures_without_rc_passthrough():
    fake = FakeKernel()
    a = adapter(fake)
    a.open()
    assert fake.modes == [cec_kernel.CEC_MODE_INITIATOR | cec_kernel.CEC_MODE_EXCL_FOLLOWER]
    num, flags, name = fake.configs[-1]
    assert num == 1 and flags == 0 and name.startswith(b"PolarisOS")
    assert a.address() == (4, 0x2000)
    a.wake_tv()
    assert fake.sent == [bytes([0x40, 0x04]), bytes([0x4F, 0x82, 0x20, 0x00])]
    fake.inbox += [([0x40, 0x04], 0, 1), ([0x04, 0x44, 0x00], 1, 0)]     # tx result, then a key
    assert a.read() == [bytes([0x04, 0x44, 0x00])]
    fake.inbox.append(OSError(errno.ENODEV, "gone"))
    with pytest.raises(OSError):
        a.read()
    a.close()
    assert fake.configs[-1][0] == 0 and fake.closed == [99]


def test_kernel_adapter_reconfigures_rc_passthrough_and_keeps_foreign_setup():
    fake = FakeKernel(configured=1, flags=cec_kernel.CEC_LOG_ADDRS_FL_ALLOW_RC_PASSTHRU)
    adapter(fake).open()
    assert [c[0] for c in fake.configs] == [0, 1]
    fake = FakeKernel(configured=1)
    a = adapter(fake)
    a.open()
    a.close()
    assert fake.configs == []


def test_kernel_adapter_rejects_incapable_devices():
    fake = FakeKernel(caps=0)
    with pytest.raises(OSError):
        adapter(fake).open()
    assert fake.closed == [99]


@pytest.mark.skipif(not shutil.which("cc"), reason="needs a C compiler")
def test_abi_matches_kernel_headers(tmp_path):
    names = ["CEC_ADAP_G_CAPS", "CEC_ADAP_G_PHYS_ADDR", "CEC_ADAP_G_LOG_ADDRS",
             "CEC_ADAP_S_LOG_ADDRS", "CEC_TRANSMIT", "CEC_RECEIVE", "CEC_S_MODE",
             "CEC_MODE_INITIATOR", "CEC_MODE_FOLLOWER", "CEC_MODE_EXCL_FOLLOWER",
             "CEC_CAP_LOG_ADDRS", "CEC_CAP_TRANSMIT", "CEC_LOG_ADDRS_FL_ALLOW_RC_PASSTHRU"]
    structs = {"cec_msg": cec_kernel.Msg, "cec_caps": cec_kernel.Caps, "cec_log_addrs": cec_kernel.LogAddrs}
    lines = ["#include <stdio.h>", "#include <stddef.h>", "#include <sys/ioctl.h>", "#include <linux/cec.h>", "int main(void){"]
    lines += [f'printf("{n} %lu\\n", (unsigned long){n});' for n in names]
    for c_name, cls in structs.items():
        lines.append(f'printf("sizeof_{c_name} %lu\\n", (unsigned long)sizeof(struct {c_name}));')
        lines += [f'printf("{c_name}.{f} %lu\\n", (unsigned long)offsetof(struct {c_name}, {f}));'
                  for f, *_ in cls._fields_]
    (tmp_path / "abi.c").write_text("\n".join(lines + ["return 0;}"]))
    subprocess.run(["cc", "abi.c", "-o", "abi"], cwd=tmp_path, check=True)
    output = subprocess.run([str(tmp_path / "abi")], capture_output=True, text=True, check=True).stdout
    for line in output.split("\n")[:-1]:
        name, value = line.split()
        if name.startswith("sizeof_"):
            ours = ctypes.sizeof(structs[name[7:]])
        elif "." in name:
            c_name, field = name.split(".")
            ours = getattr(structs[c_name], field).offset
        else:
            ours = getattr(cec_kernel, name)
        assert ours == int(value), name


# -- libcec ---------------------------------------------------------------------

class FakeLibcec(types.SimpleNamespace):
    CEC_DEVICE_TYPE_PLAYBACK_DEVICE = 4
    CECDEVICE_TV = 0
    LIBCEC_VERSION_CURRENT = 1

    def __init__(self, adapters=("/dev/ttyACM0",), opens=True):
        super().__init__()
        self.calls = []
        outer = self

        class Config:
            def __init__(self):
                self.deviceTypes = types.SimpleNamespace(Add=lambda t: None)
                self.wakeDevices = self.powerOffDevices = types.SimpleNamespace(Clear=lambda: None)

            def SetKeyPressCallback(self, f):
                outer.keycb = f

            def SetCommandCallback(self, f):
                outer.cmdcb = f

        class Lib:
            def DetectAdapters(self):
                return [types.SimpleNamespace(strComName=n) for n in adapters]

            def Open(self, port):
                outer.calls.append(("open", port))
                return opens

            def PowerOnDevices(self, who):
                outer.calls.append(("on", who))

            def SetActiveSource(self):
                outer.calls.append("active")

            def Close(self):
                outer.calls.append("close")

        self.libcec_configuration = Config
        self.ICECAdapter = types.SimpleNamespace(Create=lambda cfg: Lib())


def test_libcec_adapter():
    async def scenario():
        module = FakeLibcec()
        a = cec_lib.LibCecAdapter(module=module)
        await asyncio.to_thread(a.open)
        got = []
        a.start(lambda *event: got.append(event))
        await asyncio.to_thread(module.keycb, 0x00, 0)
        await asyncio.to_thread(module.keycb, 0x00, 120)
        await asyncio.to_thread(module.cmdcb, ">> 0f:36")
        await asyncio.to_thread(module.cmdcb, "<< 40:04")
        await asyncio.to_thread(module.cmdcb, ">> zz")
        await until(lambda: len(got) == 3)
        assert got == [("press", 0), ("release",), ("message", b"\x0f\x36")]
        a.wake_tv()
        a.close()
        assert module.calls == ["close", ("open", "/dev/ttyACM0"), ("on", 0), "active", "close"]
        for broken in (FakeLibcec(adapters=()), FakeLibcec(opens=False)):
            with pytest.raises(OSError):
                cec_lib.LibCecAdapter(module=broken).open()

    run(scenario())


# -- manager ----------------------------------------------------------------------

class FakeAdapter:
    reply = True
    description = "fake"

    def __init__(self):
        self.opened = self.closed = False
        self.sent, self.wakes, self.emit = [], 0, None

    def open(self):
        self.opened = True

    def start(self, emit):
        self.emit = emit

    def send(self, data):
        self.sent.append(data)

    def address(self):
        return 4, 0x1000

    def wake_tv(self):
        self.wakes += 1

    def close(self):
        self.closed = True


def test_manager_enables_disables_and_handles_loss():
    async def scenario():
        d, out, clock = make_dispatcher()
        adapters, suspended = [], []

        async def detect():
            adapters.append(FakeAdapter())
            return adapters[-1]

        async def suspend():
            suspended.append(1)

        service = cec_manager.CecService(d, detect=detect, suspend=suspend, clock=clock)
        await service.apply(Settings())
        await service.tick()
        assert not adapters
        await service.apply(Settings(cec=True))
        a = adapters[0]
        a.emit("message", bytes([0x04, 0x44, 0x00]))
        assert out.events and a.wakes == 0
        a.emit("lost")
        assert a.closed and service.adapter is None
        await service.tick()
        assert len(adapters) == 1                      # waits before rescanning
        clock.t += 60
        await service.tick()
        assert len(adapters) == 2 and service.adapter is adapters[1]

        await service.apply(Settings(cec=True, cec_power_sync=True))
        a = service.adapter
        assert adapters[1].closed and a.wakes == 1
        clock.t += 500
        a.emit("message", bytes([0x0F, 0x36]))
        d.activity()                                   # user is still there
        clock.t += 60
        await service.tick()
        assert not suspended
        a.emit("message", bytes([0x0F, 0x36]))
        clock.t += 60
        await service.tick()
        assert suspended == [1]
        await service.apply(Settings())
        assert a.closed and service.adapter is None
        out.events.clear()
        a.emit("message", bytes([0x04, 0x44, 0x00]))   # late callback
        assert not out.events

    run(scenario())


def test_no_hardware_is_quiet(caplog, tmp_path):
    async def scenario():
        d, _, clock = make_dispatcher()

        async def detect():
            return await cec_manager.detect_adapter(device_glob=str(tmp_path / "cec*"),
                                                    libcec_module=FakeLibcec(adapters=()))

        service = cec_manager.CecService(d, detect=detect, clock=clock)
        with caplog.at_level("INFO"):
            await service.apply(Settings(cec=True))
            for _ in range(3):
                clock.t += 100
                await service.tick()
        messages = [r for r in caplog.records if "no usable adapter" in r.getMessage()]
        assert len(messages) == 1 and service.adapter is None
        await service.close()

    run(scenario())


def test_detection_survives_broken_libraries(tmp_path):
    class Broken:
        def __getattr__(self, name):
            raise RuntimeError("boom")

    async def scenario():
        assert await cec_manager.detect_adapter(device_glob=str(tmp_path / "x*"),
                                                libcec_module=Broken()) is None
        (tmp_path / "cec0").write_text("not a device")
        assert await cec_manager.detect_adapter(device_glob=str(tmp_path / "cec*"),
                                                libcec_module=Broken()) is None

    run(scenario())


def test_libcec_registers_no_callbacks_without_hardware():
    module = FakeLibcec(adapters=())
    with pytest.raises(OSError):
        cec_lib.LibCecAdapter(module=module).open()
    assert not hasattr(module, "keycb") and not hasattr(module, "cmdcb")


def test_real_libcec_detection_does_not_crash():
    """Regression: libcec's binding segfaults if a config with callbacks is freed."""
    pytest.importorskip("cec")
    code = ("import gc\n"
            "from polaris_inputd.cec_lib import LibCecAdapter\n"
            "for _ in range(4):\n"
            "    try:\n"
            "        LibCecAdapter().open()\n"
            "    except OSError:\n"
            "        pass\n"
            "    gc.collect()\n"
            "print('survived')\n")
    result = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=30,
                            cwd=Path(__file__).resolve().parent.parent)
    assert result.returncode == 0 and "survived" in result.stdout, result.stderr[-2000:]
