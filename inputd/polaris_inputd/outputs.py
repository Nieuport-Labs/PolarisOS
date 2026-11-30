"""Virtual input devices.

``OutputBackend`` is the only way the daemon injects input.  The set of keys is
a fixed whitelist: power, sleep and restart keys are deliberately absent, so no
remote, gamepad or phone can make this daemon shut the machine down.
"""
import logging

from evdev import ecodes as e

from .actions import Action

log = logging.getLogger(__name__)

ACTION_KEYS = {
    Action.UP: e.KEY_UP,
    Action.DOWN: e.KEY_DOWN,
    Action.LEFT: e.KEY_LEFT,
    Action.RIGHT: e.KEY_RIGHT,
    Action.OK: e.KEY_ENTER,
    Action.ENTER: e.KEY_ENTER,
    Action.BACK: e.KEY_ESC,
    Action.HOME: e.KEY_HOMEPAGE,
    Action.MENU: e.KEY_COMPOSE,
    Action.VOLUME_UP: e.KEY_VOLUMEUP,
    Action.VOLUME_DOWN: e.KEY_VOLUMEDOWN,
    Action.MUTE: e.KEY_MUTE,
    Action.PLAY_PAUSE: e.KEY_PLAYPAUSE,
    Action.STOP: e.KEY_STOPCD,
    Action.NEXT: e.KEY_NEXTSONG,
    Action.PREV: e.KEY_PREVIOUSSONG,
    Action.REWIND: e.KEY_REWIND,
    Action.FORWARD: e.KEY_FASTFORWARD,
    Action.BACKSPACE: e.KEY_BACKSPACE,
}
KEYBOARD_KEYS = tuple(sorted(set(ACTION_KEYS.values())))
BUTTONS = (e.BTN_LEFT, e.BTN_RIGHT, e.BTN_MIDDLE)
DEVICE_PREFIX = "Polaris Virtual"


class OutputBackend:
    """Interface; subclasses implement the ``_key``... primitives."""

    def key(self, code: int, value: int) -> None:
        if code not in KEYBOARD_KEYS:
            raise ValueError(f"key {code} is not allowed")
        self._key(code, 1 if value else 0)

    def button(self, code: int, value: int) -> None:
        if code not in BUTTONS:
            raise ValueError(f"button {code} is not allowed")
        self._button(code, 1 if value else 0)

    def move(self, dx: int, dy: int) -> None:
        if dx or dy:
            self._move(int(dx), int(dy))

    def scroll(self, dx: int, dy: int) -> None:
        """Wheel notches; positive dy scrolls *down*, positive dx right."""
        if dx or dy:
            self._scroll(int(dx), int(dy))

    def close(self) -> None:
        pass

    def _key(self, code, value):
        raise NotImplementedError

    def _button(self, code, value):
        raise NotImplementedError

    def _move(self, dx, dy):
        raise NotImplementedError

    def _scroll(self, dx, dy):
        raise NotImplementedError


class RecordingBackend(OutputBackend):
    def __init__(self):
        self.events = []

    def _key(self, code, value):
        self.events.append(("key", code, value))

    def _button(self, code, value):
        self.events.append(("button", code, value))

    def _move(self, dx, dy):
        self.events.append(("move", dx, dy))

    def _scroll(self, dx, dy):
        self.events.append(("scroll", dx, dy))


class UinputBackend(OutputBackend):
    """Two uinput devices so libinput classifies keyboard and pointer cleanly."""

    def __init__(self, uinput_factory=None):
        if uinput_factory is None:
            from evdev import UInput as uinput_factory
        self._kbd = uinput_factory({e.EV_KEY: list(KEYBOARD_KEYS)},
                                   name=f"{DEVICE_PREFIX} Keyboard", vendor=0x1209, product=0x7001)
        try:
            self._ptr = uinput_factory(
                {e.EV_KEY: list(BUTTONS), e.EV_REL: [e.REL_X, e.REL_Y, e.REL_WHEEL, e.REL_HWHEEL]},
                name=f"{DEVICE_PREFIX} Pointer", vendor=0x1209, product=0x7002)
        except Exception:
            self._kbd.close()
            raise

    def _key(self, code, value):
        self._kbd.write(e.EV_KEY, code, value)
        self._kbd.syn()

    def _button(self, code, value):
        self._ptr.write(e.EV_KEY, code, value)
        self._ptr.syn()

    def _move(self, dx, dy):
        if dx:
            self._ptr.write(e.EV_REL, e.REL_X, dx)
        if dy:
            self._ptr.write(e.EV_REL, e.REL_Y, dy)
        self._ptr.syn()

    def _scroll(self, dx, dy):
        # evdev: positive REL_WHEEL means "wheel up", hence the sign flip.
        if dy:
            self._ptr.write(e.EV_REL, e.REL_WHEEL, -dy)
        if dx:
            self._ptr.write(e.EV_REL, e.REL_HWHEEL, dx)
        self._ptr.syn()

    def close(self):
        for dev in (self._kbd, self._ptr):
            try:
                dev.close()
            except OSError:
                pass


class LazyBackend(OutputBackend):
    """Creates the real backend on first use and keeps retrying.

    /dev/uinput may become accessible a moment after login (udev ACL), or not
    at all; the daemon must keep running either way.
    """

    def __init__(self, factory=UinputBackend):
        self._factory = factory
        self._real = None
        self._warned = False

    def ensure(self) -> bool:
        if self._real is None:
            try:
                self._real = self._factory()
                log.info("virtual input devices created")
            except Exception as exc:  # UInputError, PermissionError, FileNotFoundError
                if not self._warned:
                    log.error("cannot create uinput devices (%s); check /dev/uinput permissions; retrying", exc)
                    self._warned = True
                return False
        return True

    def _forward(self, name, *args):
        if self.ensure():
            try:
                getattr(self._real, name)(*args)
            except OSError as exc:
                log.error("uinput write failed: %s", exc)
                self.close()

    def _key(self, code, value):
        self._forward("key", code, value)

    def _button(self, code, value):
        self._forward("button", code, value)

    def _move(self, dx, dy):
        self._forward("move", dx, dy)

    def _scroll(self, dx, dy):
        self._forward("scroll", dx, dy)

    def close(self):
        if self._real is not None:
            self._real.close()
            self._real = None
