import pytest
from evdev import ecodes as e

from polaris_inputd import outputs
from polaris_inputd.actions import Action

from helpers import make_dispatcher


def test_contract_key_mapping():
    d, out, _ = make_dispatcher()
    expected = {
        Action.UP: e.KEY_UP, Action.DOWN: e.KEY_DOWN, Action.LEFT: e.KEY_LEFT,
        Action.RIGHT: e.KEY_RIGHT, Action.OK: e.KEY_ENTER, Action.BACK: e.KEY_ESC,
        Action.HOME: e.KEY_HOMEPAGE, Action.MENU: e.KEY_COMPOSE,
        Action.VOLUME_UP: e.KEY_VOLUMEUP, Action.VOLUME_DOWN: e.KEY_VOLUMEDOWN,
        Action.MUTE: e.KEY_MUTE, Action.PLAY_PAUSE: e.KEY_PLAYPAUSE,
        Action.NEXT: e.KEY_NEXTSONG, Action.PREV: e.KEY_PREVIOUSSONG,
    }
    for action, code in expected.items():
        out.events.clear()
        d.tap(action)
        assert out.events == [("key", code, 1), ("key", code, 0)], action


def test_every_action_has_a_mapping():
    d, out, _ = make_dispatcher()
    for action in Action:
        d.tap(action)


def test_power_and_sleep_keys_can_never_be_emitted():
    forbidden = {e.KEY_POWER, e.KEY_SLEEP, e.KEY_SUSPEND, e.KEY_WAKEUP, e.KEY_POWER2, e.KEY_RESTART}
    assert not forbidden & set(outputs.KEYBOARD_KEYS)
    assert not forbidden & set(outputs.ACTION_KEYS.values())
    out = outputs.RecordingBackend()
    for code in forbidden:
        with pytest.raises(ValueError):
            out.key(code, 1)


def test_pointer_mode_moves_mouse_with_arrows_and_clicks_with_ok():
    d, out, _ = make_dispatcher()
    d.set_pointer(True)
    d.tap(Action.RIGHT)
    d.tap(Action.UP)
    assert out.events[0][0] == "move" and out.events[0][1] > 0 and out.events[0][2] == 0
    assert out.events[1][0] == "move" and out.events[1][2] < 0
    out.events.clear()
    d.tap(Action.OK)
    assert out.events == [("button", e.BTN_LEFT, 1), ("button", e.BTN_LEFT, 0)]
    out.events.clear()
    d.tap(Action.BACK)
    assert out.events == [("key", e.KEY_ESC, 1), ("key", e.KEY_ESC, 0)]
    out.events.clear()
    d.tap(Action.ENTER)
    assert out.events == [("key", e.KEY_ENTER, 1), ("key", e.KEY_ENTER, 0)]


def test_pointer_mode_accelerates_on_quick_repeats():
    d, out, clock = make_dispatcher()
    d.set_pointer(True)
    for _ in range(12):
        d.tap(Action.RIGHT)
        clock.t += 0.1
    steps = [ev[1] for ev in out.events]
    assert steps[-1] > steps[0] and max(steps) <= 80
    clock.t += 1
    d.tap(Action.RIGHT)
    assert out.events[-1][1] == steps[0]


def test_toggle_notifies_listeners():
    d, _, _ = make_dispatcher()
    seen = []
    d.on_pointer_change(seen.append)
    d.tap(Action.POINTER_TOGGLE)
    d.tap(Action.POINTER_TOGGLE)
    assert seen == [True, False] and d.pointer is False


def test_held_button_released_by_source_and_on_mode_change():
    d, out, _ = make_dispatcher()
    d.set_pointer(True)
    d.press(Action.OK, "pad1")
    assert out.events == [("button", e.BTN_LEFT, 1)]
    d.release_source("pad1")
    assert out.events[-1] == ("button", e.BTN_LEFT, 0)
    d.press(Action.OK, "pad1")
    d.set_pointer(False)
    assert out.events[-1] == ("button", e.BTN_LEFT, 0)
    count = len(out.events)
    d.release(Action.OK, "pad1")      # stale release must be harmless
    assert len(out.events) == count


def test_two_sources_holding_one_button():
    d, out, _ = make_dispatcher()
    d.hold_button(e.BTN_LEFT, "a", True)
    d.hold_button(e.BTN_LEFT, "b", True)
    d.hold_button(e.BTN_LEFT, "a", False)
    assert out.events == [("button", e.BTN_LEFT, 1)]
    d.release_all()
    assert out.events[-1] == ("button", e.BTN_LEFT, 0)


def test_move_scroll_click_and_activity_hook():
    d, out, _ = make_dispatcher()
    hits = []
    d.on_activity(lambda: hits.append(1))
    d.move(5, -3)
    d.scroll(0, 2)
    d.click("right")
    assert out.events == [("move", 5, -3), ("scroll", 0, 2),
                          ("button", e.BTN_RIGHT, 1), ("button", e.BTN_RIGHT, 0)]
    assert len(hits) == 3


class FakeUInput:
    instances = []

    def __init__(self, capabilities, name, **kwargs):
        self.capabilities, self.name, self.written = capabilities, name, []
        FakeUInput.instances.append(self)

    def write(self, *event):
        self.written.append(event)

    def syn(self):
        self.written.append("syn")

    def close(self):
        pass


def test_uinput_backend_devices_and_wheel_direction():
    FakeUInput.instances = []
    out = outputs.UinputBackend(uinput_factory=FakeUInput)
    kbd, ptr = FakeUInput.instances
    assert kbd.name.startswith(outputs.DEVICE_PREFIX) and e.EV_REL not in kbd.capabilities
    assert e.KEY_POWER not in kbd.capabilities[e.EV_KEY]
    assert e.BTN_LEFT in ptr.capabilities[e.EV_KEY]
    out.scroll(0, 1)
    assert ptr.written == [(e.EV_REL, e.REL_WHEEL, -1), "syn"]


def test_lazy_backend_survives_missing_uinput_and_recovers():
    state = {"ok": False}

    def factory():
        if not state["ok"]:
            raise PermissionError("no /dev/uinput")
        return outputs.RecordingBackend()

    out = outputs.LazyBackend(factory)
    out.move(1, 1)
    assert not out.ensure()
    state["ok"] = True
    out.move(2, 2)
    assert out._real.events == [("move", 2, 2)]
