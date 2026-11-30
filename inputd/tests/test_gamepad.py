import asyncio

import pytest
from evdev import AbsInfo
from evdev import ecodes as e

from polaris_inputd import gamepad
from polaris_inputd.actions import Action
from polaris_inputd.outputs import ACTION_KEYS

from helpers import make_dispatcher, run, until


def absinfo(lo, hi, value=None):
    value = (lo + hi) // 2 if value is None else value
    return AbsInfo(value=value, min=lo, max=hi, fuzz=0, flat=0, resolution=0)


STICK = (-32768, 32767)
XBOX_KEYS = [e.BTN_SOUTH, e.BTN_EAST, e.BTN_NORTH, e.BTN_WEST, e.BTN_TL, e.BTN_TR,
             e.BTN_SELECT, e.BTN_START, e.BTN_MODE, e.BTN_THUMBL, e.BTN_THUMBR]


def xbox_caps():
    return {e.EV_KEY: XBOX_KEYS, e.EV_ABS: [
        (e.ABS_X, absinfo(*STICK, 0)), (e.ABS_Y, absinfo(*STICK, 0)),
        (e.ABS_RX, absinfo(*STICK, 0)), (e.ABS_RY, absinfo(*STICK, 0)),
        (e.ABS_Z, absinfo(0, 1023, 0)), (e.ABS_RZ, absinfo(0, 1023, 0)),
        (e.ABS_HAT0X, absinfo(-1, 1, 0)), (e.ABS_HAT0Y, absinfo(-1, 1, 0))]}


def ps_caps():
    return {e.EV_KEY: XBOX_KEYS + [e.BTN_TL2, e.BTN_TR2], e.EV_ABS: [
        (e.ABS_X, absinfo(0, 255, 128)), (e.ABS_Y, absinfo(0, 255, 128)),
        (e.ABS_RX, absinfo(0, 255, 128)), (e.ABS_RY, absinfo(0, 255, 128)),
        (e.ABS_Z, absinfo(0, 255, 0)), (e.ABS_RZ, absinfo(0, 255, 0)),
        (e.ABS_HAT0X, absinfo(-1, 1, 0)), (e.ABS_HAT0Y, absinfo(-1, 1, 0))]}


def generic_caps():
    return {e.EV_KEY: list(range(e.BTN_TRIGGER, e.BTN_TRIGGER + 12)), e.EV_ABS: [
        (e.ABS_X, absinfo(0, 255, 127)), (e.ABS_Y, absinfo(0, 255, 127)),
        (e.ABS_Z, absinfo(0, 255, 127)), (e.ABS_RZ, absinfo(0, 255, 127)),
        (e.ABS_HAT0X, absinfo(-1, 1, 0)), (e.ABS_HAT0Y, absinfo(-1, 1, 0))]}


class Pad:
    def __init__(self, caps=None):
        self.d, self.out, self.clock = make_dispatcher()
        profile = gamepad.Profile.from_capabilities(caps or xbox_caps())
        self.m = gamepad.Mapper(profile, self.d, "pad")

    def key(self, code, value):
        self.m.handle(e.EV_KEY, code, value)
        self.m.handle(e.EV_SYN, e.SYN_REPORT, 0)

    def abs(self, *pairs):
        for code, value in pairs:
            self.m.handle(e.EV_ABS, code, value)
        self.m.handle(e.EV_SYN, e.SYN_REPORT, 0)

    def wait(self, seconds, step=1 / 60):
        end = self.clock.t + seconds
        while self.clock.t < end - 1e-9:
            self.clock.t += step
            self.m.tick()

    def taps(self):
        names = {}
        for action, code in ACTION_KEYS.items():
            names.setdefault(code, action)
        return [names[ev[1]] for ev in self.out.events if ev[0] == "key" and ev[2] == 1]


def test_detection():
    for caps in (xbox_caps(), ps_caps(), generic_caps()):
        assert gamepad.Profile.from_capabilities(caps) is not None
    keyboard = {e.EV_KEY: [e.KEY_A, e.KEY_ENTER]}
    mouse = {e.EV_KEY: [e.BTN_LEFT], e.EV_REL: [e.REL_X]}
    motion_sensor = {e.EV_ABS: [(e.ABS_X, absinfo(*STICK))]}
    touchpad = {e.EV_KEY: [e.BTN_LEFT, e.BTN_TOUCH], e.EV_ABS: [(e.ABS_X, absinfo(0, 1920))]}
    for caps in (keyboard, mouse, motion_sensor, touchpad, {}):
        assert gamepad.Profile.from_capabilities(caps) is None


@pytest.mark.parametrize("caps", [xbox_caps(), ps_caps()])
def test_face_buttons(caps):
    p = Pad(caps)
    p.key(e.BTN_SOUTH, 1)
    assert p.out.events == [("key", e.KEY_ENTER, 1)]
    p.key(e.BTN_SOUTH, 0)
    p.key(e.BTN_EAST, 1)
    p.key(e.BTN_EAST, 0)
    p.key(e.BTN_MODE, 1)
    p.key(e.BTN_MODE, 0)
    p.key(e.BTN_START, 1)
    assert p.taps() == [Action.OK, Action.BACK, Action.HOME]
    p.key(e.BTN_START, 0)
    assert p.taps()[-1] == Action.MENU
    p.key(e.BTN_NORTH, 1)
    p.key(e.BTN_NORTH, 0)
    assert p.taps()[-1] == Action.PLAY_PAUSE


def test_generic_joystick_layout():
    p = Pad(generic_caps())
    for offset in (2, 1, 9):          # cross, circle, start
        p.key(e.BTN_TRIGGER + offset, 1)
        p.key(e.BTN_TRIGGER + offset, 0)
    assert p.taps() == [Action.OK, Action.BACK, Action.MENU]
    # Z/RZ is the right stick here, not a trigger
    p.abs((e.ABS_Z, 255), (e.ABS_RZ, 255))
    assert p.taps() == [Action.OK, Action.BACK, Action.MENU]


def test_dpad_hat_with_key_repeat():
    p = Pad()
    p.abs((e.ABS_HAT0X, 1))
    assert p.taps() == [Action.RIGHT]
    p.wait(0.35)
    assert p.taps() == [Action.RIGHT]
    p.wait(0.5)
    count = len(p.taps())
    assert 4 <= count <= 6
    p.abs((e.ABS_HAT0X, 0))
    p.wait(1)
    assert len(p.taps()) == count and not p.m.needs_tick()


def test_digital_dpad_buttons():
    caps = xbox_caps()
    caps[e.EV_KEY] = XBOX_KEYS + [e.BTN_DPAD_UP, e.BTN_DPAD_DOWN, e.BTN_DPAD_LEFT, e.BTN_DPAD_RIGHT]
    p = Pad(caps)
    p.key(e.BTN_DPAD_UP, 1)
    p.key(e.BTN_DPAD_UP, 0)
    p.key(e.BTN_DPAD_LEFT, 1)
    p.key(e.BTN_DPAD_LEFT, 0)
    assert p.taps() == [Action.UP, Action.LEFT]


def test_stall_does_not_burst_repeats():
    p = Pad()
    p.abs((e.ABS_HAT0Y, 1))
    p.clock.t += 10
    p.m.tick()
    p.m.tick()
    assert p.taps() == [Action.DOWN, Action.DOWN]


def test_stick_deadzone_hysteresis_and_dominant_axis():
    p = Pad()
    p.abs((e.ABS_X, 12000), (e.ABS_Y, -9000))      # inside dead zone
    assert p.taps() == []
    p.abs((e.ABS_X, 30000), (e.ABS_Y, 22000))
    assert p.taps() == [Action.RIGHT]
    p.abs((e.ABS_X, 15000), (e.ABS_Y, 0))          # still above release threshold
    p.abs((e.ABS_X, 30000))
    assert p.taps() == [Action.RIGHT]
    p.abs((e.ABS_X, 5000))
    p.abs((e.ABS_Y, -30000))
    assert p.taps() == [Action.RIGHT, Action.UP]


def test_stick_on_unsigned_axes():
    p = Pad(ps_caps())
    p.abs((e.ABS_X, 150))
    assert p.taps() == []
    p.abs((e.ABS_X, 0))
    assert p.taps() == [Action.LEFT]


@pytest.mark.parametrize("caps,top", [(xbox_caps(), 1023), (ps_caps(), 255)])
def test_bumpers_and_triggers(caps, top):
    p = Pad(caps)
    for code in (e.BTN_TL, e.BTN_TR):
        p.key(code, 1)
        p.key(code, 0)
    p.abs((e.ABS_RZ, top))
    if e.BTN_TR2 in caps[e.EV_KEY]:      # the digital duplicate must be ignored
        p.key(e.BTN_TR2, 1)
        p.key(e.BTN_TR2, 0)
    p.abs((e.ABS_RZ, 0))
    p.abs((e.ABS_Z, top))
    p.abs((e.ABS_Z, 0))
    assert p.taps() == [Action.PREV, Action.NEXT, Action.VOLUME_UP, Action.VOLUME_DOWN]


def test_bluetooth_xbox_gas_brake_triggers():
    caps = {e.EV_KEY: XBOX_KEYS, e.EV_ABS: [
        (e.ABS_X, absinfo(0, 65535)), (e.ABS_Y, absinfo(0, 65535)),
        (e.ABS_Z, absinfo(0, 65535)), (e.ABS_RZ, absinfo(0, 65535)),
        (e.ABS_GAS, absinfo(0, 1023, 0)), (e.ABS_BRAKE, absinfo(0, 1023, 0))]}
    p = Pad(caps)
    p.abs((e.ABS_Z, 65535))
    assert p.taps() == []
    p.abs((e.ABS_GAS, 1023))
    assert p.taps() == [Action.VOLUME_UP]


def test_pointer_mode_stick_click_scroll():
    p = Pad()
    p.key(e.BTN_SELECT, 1)
    assert p.d.pointer is False
    p.key(e.BTN_SELECT, 0)
    assert p.d.pointer is True
    p.abs((e.ABS_X, 3000))                         # small drift: nothing
    p.wait(0.2)
    assert p.out.events == []
    p.abs((e.ABS_X, 32767))
    p.wait(0.5)
    moved = sum(ev[1] for ev in p.out.events if ev[0] == "move")
    assert 400 < moved < 900
    assert all(ev[0] == "move" and ev[2] == 0 for ev in p.out.events)
    p.abs((e.ABS_X, 0))
    p.out.events.clear()
    p.key(e.BTN_SOUTH, 1)
    p.key(e.BTN_SOUTH, 0)
    p.key(e.BTN_WEST, 1)
    p.key(e.BTN_WEST, 0)
    assert p.out.events == [("button", e.BTN_LEFT, 1), ("button", e.BTN_LEFT, 0),
                            ("button", e.BTN_RIGHT, 1), ("button", e.BTN_RIGHT, 0)]
    p.out.events.clear()
    p.abs((e.ABS_RY, 32767))
    p.wait(0.5)
    assert sum(ev[2] for ev in p.out.events if ev[0] == "scroll") >= 3
    p.abs((e.ABS_RY, 0))
    p.wait(0.1)
    assert not p.m.needs_tick()


def test_slow_pointer_speeds_accumulate_subpixels():
    p = Pad()
    p.d.set_pointer(True)
    p.abs((e.ABS_X, 8000))
    p.wait(1.0)
    assert sum(ev[1] for ev in p.out.events) > 0


def test_suspended_pad_passes_everything_to_the_game():
    p = Pad()
    p.m.set_suspended(True)
    for code in (e.BTN_SOUTH, e.BTN_EAST, e.BTN_START, e.BTN_SELECT, e.BTN_TL, e.BTN_NORTH):
        p.key(code, 1)
        p.key(code, 0)
    p.abs((e.ABS_HAT0X, 1), (e.ABS_X, 32767), (e.ABS_RZ, 1023))
    p.wait(2)
    assert p.out.events == [] and p.d.pointer is False


def test_suspended_short_guide_ignored_long_guide_goes_home_once():
    p = Pad()
    p.m.set_suspended(True)
    p.key(e.BTN_MODE, 1)
    p.wait(0.5)
    p.key(e.BTN_MODE, 0)
    p.wait(2)
    assert p.out.events == []
    p.key(e.BTN_MODE, 1)
    p.wait(3)
    assert p.taps() == [Action.HOME]


@pytest.mark.parametrize("suspended", [True, False])
def test_select_start_combo_for_pads_without_guide(suspended):
    p = Pad()
    p.m.set_suspended(suspended)
    p.key(e.BTN_SELECT, 1)
    p.key(e.BTN_START, 1)
    p.wait(1.5)
    p.key(e.BTN_START, 0)
    p.key(e.BTN_SELECT, 0)
    assert p.taps() == [Action.HOME] and p.d.pointer is False


def test_suspending_releases_held_input_and_resume_needs_fresh_press():
    p = Pad()
    p.key(e.BTN_SOUTH, 1)
    p.m.set_suspended(True)
    assert p.out.events[-1] == ("key", e.KEY_ENTER, 0)
    p.key(e.BTN_SOUTH, 0)
    p.abs((e.ABS_X, 32767))
    p.key(e.BTN_START, 1)
    p.m.set_suspended(False)
    p.out.events.clear()
    p.key(e.BTN_START, 0)
    p.wait(1)
    assert p.out.events == []
    p.abs((e.ABS_X, 0))
    p.abs((e.ABS_X, 32767))
    assert p.taps() == [Action.RIGHT]


def test_close_releases_and_dropped_events_reset():
    p = Pad()
    p.key(e.BTN_SOUTH, 1)
    p.m.handle(e.EV_SYN, e.SYN_DROPPED, 0)
    assert p.out.events[-1] == ("key", e.KEY_ENTER, 0)
    p.key(e.BTN_SOUTH, 1)
    p.m.close()
    assert p.out.events[-1] == ("key", e.KEY_ENTER, 0)


def test_initial_axis_positions_do_not_fire():
    caps = xbox_caps()
    caps[e.EV_ABS][0] = (e.ABS_X, absinfo(*STICK, 32767))
    p = Pad(caps)
    p.abs((e.ABS_X, 32000))
    p.wait(1)
    assert p.out.events == []


# -- manager (hotplug, grabbing) ------------------------------------------------

class Event:
    def __init__(self, type_, code, value):
        self.type, self.code, self.value = type_, code, value


class FakeDevice:
    def __init__(self, path, name="Fake Pad", caps=None):
        self.path, self.name = path, name
        self.caps = caps if caps is not None else xbox_caps()
        self.queue = asyncio.Queue()
        self.grabbed = False
        self.closed = False

    def capabilities(self, absinfo=True):
        return self.caps

    async def async_read_loop(self):
        while True:
            item = await self.queue.get()
            if item is None:
                raise OSError(19, "No such device")
            yield item

    def grab(self):
        assert not self.grabbed
        self.grabbed = True

    def ungrab(self):
        assert self.grabbed
        self.grabbed = False

    def close(self):
        self.closed = True

    def send(self, type_, code, value):
        self.queue.put_nowait(Event(type_, code, value))
        self.queue.put_nowait(Event(e.EV_SYN, e.SYN_REPORT, 0))


def test_manager_hotplug_grab_and_suspend():
    async def scenario():
        d, out, _ = make_dispatcher()
        d.clock = asyncio.get_running_loop().time
        devices = {}
        manager = gamepad.Manager(d, list_devices=lambda: list(devices),
                                  open_device=lambda path: devices[path], scan_interval=0.02)
        task = asyncio.create_task(manager.run())
        keyboard = FakeDevice("/k", caps={e.EV_KEY: [e.KEY_A]})
        ours = FakeDevice("/v", name="Polaris Virtual Pad")
        devices.update({"/k": keyboard, "/v": ours})
        await asyncio.sleep(0.08)
        assert not manager.pads and keyboard.closed and ours.closed

        pad = FakeDevice("/p")
        devices["/p"] = pad
        await until(lambda: "/p" in manager.pads and pad.grabbed)
        pad.send(e.EV_ABS, e.ABS_HAT0X, 1)
        await until(lambda: len([ev for ev in out.events if ev[2] == 1]) >= 3)   # repeats run
        pad.send(e.EV_ABS, e.ABS_HAT0X, 0)

        pad.send(e.EV_KEY, e.BTN_SOUTH, 1)
        await asyncio.sleep(0.05)
        manager.set_suspended(True)
        assert not pad.grabbed
        manager.set_suspended(False)
        assert not pad.grabbed                # a button is still held: do not grab yet
        pad.send(e.EV_KEY, e.BTN_SOUTH, 0)
        await until(lambda: pad.grabbed)

        pad.send(e.EV_KEY, e.BTN_SOUTH, 1)
        await until(lambda: out.events[-1] == ("key", e.KEY_ENTER, 1))
        del devices["/p"]
        pad.queue.put_nowait(None)           # unplugged
        await until(lambda: not manager.pads)
        assert out.events[-1] == ("key", e.KEY_ENTER, 0) and pad.closed

        devices["/p"] = replug = FakeDevice("/p")
        manager.set_suspended(True)
        await until(lambda: "/p" in manager.pads)
        assert not replug.grabbed
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        assert replug.closed and not manager.pads

    run(scenario())


def test_manager_retries_permission_errors():
    async def scenario():
        d, _, _ = make_dispatcher()
        pad = FakeDevice("/p")
        attempts = []

        def opener(path):
            attempts.append(path)
            if len(attempts) < 3:
                raise PermissionError(13, "denied")
            return pad

        manager = gamepad.Manager(d, list_devices=lambda: ["/p"], open_device=opener, scan_interval=0.01)
        task = asyncio.create_task(manager.run())
        await until(lambda: "/p" in manager.pads)
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)

    run(scenario())


def test_manager_never_grabs_while_output_is_unavailable():
    async def scenario():
        d, _, _ = make_dispatcher()
        pad = FakeDevice("/p")
        ready = {"ok": False}
        manager = gamepad.Manager(d, list_devices=lambda: ["/p"], open_device=lambda p: pad,
                                  scan_interval=0.01, grab_allowed=lambda: ready["ok"])
        task = asyncio.create_task(manager.run())
        await until(lambda: "/p" in manager.pads)
        await asyncio.sleep(0.05)
        assert not pad.grabbed               # grabbing would swallow the pad for nothing
        ready["ok"] = True
        await until(lambda: pad.grabbed)
        ready["ok"] = False
        await until(lambda: not pad.grabbed)
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)

    run(scenario())
