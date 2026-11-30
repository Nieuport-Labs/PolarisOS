"""Gamepad support: detection, mapping to actions, hotplug and grabbing."""
import asyncio
import logging
import math

from evdev import ecodes as e

from .actions import DIRECTIONS, Action
from .outputs import DEVICE_PREFIX

log = logging.getLogger(__name__)

REPEAT_DELAY = 0.40
REPEAT_INTERVAL = 0.11
HOLD_HOME = 1.0                      # long press for Home while a game has the pad
STICK_PRESS, STICK_RELEASE, STICK_SWITCH = 0.55, 0.35, 0.15
TRIGGER_PRESS, TRIGGER_RELEASE = 0.55, 0.35
POINTER_DEADZONE = 0.18
POINTER_SPEED = 1400.0               # px/s at full deflection
SCROLL_SPEED = 14.0                  # wheel notches/s at full deflection
TICK = 1 / 60

# Linux gamepad specification (xpad, hid-playstation, hid-nintendo, ...).
# Buttons are positional: "a" is the bottom face button.
_STANDARD = {
    e.BTN_SOUTH: "a", e.BTN_EAST: "b", e.BTN_NORTH: "x", e.BTN_WEST: "x",
    e.BTN_TL: "lb", e.BTN_TR: "rb", e.BTN_TL2: "lt", e.BTN_TR2: "rt",
    e.BTN_SELECT: "select", e.BTN_START: "start", e.BTN_MODE: "guide",
    e.BTN_DPAD_UP: "up", e.BTN_DPAD_DOWN: "down", e.BTN_DPAD_LEFT: "left", e.BTN_DPAD_RIGHT: "right",
}
# Cheap USB pads using the joystick button range (best guess: DragonRise layout).
_GENERIC = {e.BTN_TRIGGER + offset: role for offset, role in enumerate(
    ["x", "b", "a", "x", "lb", "rb", "lt", "rt", "select", "start"])}


class Profile:
    def __init__(self, buttons, axes, left, right, triggers):
        self.buttons = buttons       # key code -> role
        self.axes = axes             # abs code -> AbsInfo
        self.left = left             # (x code, y code)
        self.right = right           # (x code, y code) or None
        self.triggers = triggers     # abs code -> role

    @classmethod
    def from_capabilities(cls, caps):
        """Return a Profile if the device looks like a gamepad, else None."""
        keys = set(caps.get(e.EV_KEY, ()))
        axes = dict(caps.get(e.EV_ABS, ()))
        if not (e.ABS_X in axes and e.ABS_Y in axes):
            return None
        if e.BTN_SOUTH in keys:
            table = _STANDARD
        elif e.BTN_TRIGGER in keys and e.BTN_THUMB2 in keys:
            table = _GENERIC
        else:
            return None
        has = axes.__contains__
        triggers, right = {}, None
        if has(e.ABS_RX) and has(e.ABS_RY):
            right = (e.ABS_RX, e.ABS_RY)
        if has(e.ABS_GAS) and has(e.ABS_BRAKE):                  # Bluetooth Xbox
            triggers = {e.ABS_BRAKE: "lt", e.ABS_GAS: "rt"}
            if right is None and has(e.ABS_Z) and has(e.ABS_RZ):
                right = (e.ABS_Z, e.ABS_RZ)
        elif right and has(e.ABS_Z) and has(e.ABS_RZ):           # xpad, hid-playstation
            triggers = {e.ABS_Z: "lt", e.ABS_RZ: "rt"}
        elif has(e.ABS_Z) and has(e.ABS_RZ):                     # Z/RZ is the right stick
            right = (e.ABS_Z, e.ABS_RZ)
        buttons = {code: role for code, role in table.items() if code in keys}
        if triggers:     # ignore the digital duplicates of analog triggers
            buttons = {c: r for c, r in buttons.items() if r not in ("lt", "rt")}
        return cls(buttons, axes, (e.ABS_X, e.ABS_Y), right, triggers)


class Mapper:
    """Pure event -> action logic for one pad; time comes from the dispatcher."""

    def __init__(self, profile, dispatcher, source):
        self.profile = profile
        self.d = dispatcher
        self.source = source
        self.suspended = False
        self.values = {code: info.value for code, info in profile.axes.items()}
        self.down = set()            # physically held roles
        self._armed = set()          # roles pressed while active, awaiting release
        self._repeat = None          # [key, action, due]
        self._stick = None           # active Action of the left stick
        self._hat = {e.ABS_HAT0X: None, e.ABS_HAT0Y: None}
        self._triggers = set()
        self._home_due = None
        self._last_motion = None
        self._rest = [0.0, 0.0, 0.0, 0.0]
        self._evaluate_axes(fire=False)

    # -- input -------------------------------------------------------------------
    def handle(self, type_, code, value):
        if type_ == e.EV_KEY:
            role = self.profile.buttons.get(code)
            if role and value in (0, 1):
                (self._pressed if value else self._released)(role)
        elif type_ == e.EV_ABS:
            self.values[code] = value
        elif type_ == e.EV_SYN and code == e.SYN_REPORT:
            self._evaluate_axes(fire=True)
        elif type_ == e.EV_SYN and code == e.SYN_DROPPED:
            self.reset()

    def _pressed(self, role):
        self.down.add(role)
        self.d.activity()
        if role == "guide":
            if self.suspended:
                self._home_due = self.d.clock() + HOLD_HOME
            else:
                self.d.tap(Action.HOME, self.source)
            return
        if role in ("select", "start") and {"select", "start"} <= self.down:
            self._armed -= {"select", "start"}
            self._home_due = self.d.clock() + HOLD_HOME
            return
        if role in ("select", "start"):
            if not self.suspended:
                self._armed.add(role)
            return
        if self.suspended:
            return
        if role in ("a", "b"):
            self._armed.add(role)
            self.d.press(Action.OK if role == "a" else Action.BACK, self.source)
        elif role == "x":
            if self.d.pointer:
                self._armed.add(role)
                self.d.hold_button(e.BTN_RIGHT, self.source, True)
            else:
                self.d.tap(Action.PLAY_PAUSE, self.source)
        elif role in ("lb", "rb"):
            self.d.tap(Action.PREV if role == "lb" else Action.NEXT, self.source)
        elif role in ("lt", "rt"):
            self._start_repeat(role, Action.VOLUME_DOWN if role == "lt" else Action.VOLUME_UP)
        else:
            self._start_repeat(role, Action(role))

    def _released(self, role):
        self.down.discard(role)
        if role in ("guide", "select", "start"):
            self._home_due = None
        self._stop_repeat(role)
        if role not in self._armed:
            return
        self._armed.discard(role)
        if role in ("a", "b"):
            self.d.release(Action.OK if role == "a" else Action.BACK, self.source)
        elif role == "x":
            self.d.hold_button(e.BTN_RIGHT, self.source, False)
        elif role == "select":
            self.d.set_pointer(not self.d.pointer)
        elif role == "start":
            self.d.tap(Action.MENU, self.source)

    # -- axes ---------------------------------------------------------------------
    def _norm(self, code):
        """Stick axis scaled to -1..1."""
        info = self.profile.axes[code]
        half = (info.max - info.min) / 2
        if half <= 0:
            return 0.0
        return max(-1.0, min(1.0, (self.values[code] - info.min - half) / half))

    def _evaluate_axes(self, fire):
        for code, (negative, positive) in ((e.ABS_HAT0X, (Action.LEFT, Action.RIGHT)),
                                           (e.ABS_HAT0Y, (Action.UP, Action.DOWN))):
            value = self.values.get(code, 0)
            action = negative if value < 0 else positive if value > 0 else None
            self._hat[code] = self._direction_change(code, self._hat[code], action, fire)
        x, y = (self._norm(c) for c in self.profile.left)
        if self.d.pointer:
            self._stop_repeat("stick")
            self._stick = None
        else:
            self._stick = self._direction_change("stick", self._stick, self._stick_direction(x, y), fire)
        for code, role in self.profile.triggers.items():
            info = self.profile.axes[code]
            level = (self.values[code] - info.min) / max(1, info.max - info.min)
            if role not in self._triggers and level > TRIGGER_PRESS:
                self._triggers.add(role)
                if fire:
                    self._pressed(role)
            elif role in self._triggers and level < TRIGGER_RELEASE:
                self._triggers.discard(role)
                self._released(role)

    def _stick_direction(self, x, y):
        strength = {Action.LEFT: -x, Action.RIGHT: x, Action.UP: -y, Action.DOWN: y}
        best = max(strength, key=strength.get)
        current = self._stick
        if current and strength[current] > STICK_RELEASE:
            if strength[best] > STICK_PRESS and strength[best] > strength[current] + STICK_SWITCH:
                return best
            return current
        return best if strength[best] > STICK_PRESS else None

    def _direction_change(self, key, old, new, fire):
        if old is not new:
            self._stop_repeat(key)
            if new is not None and fire and not self.suspended:
                self.d.activity()
                self._start_repeat(key, new)
        return new

    # -- repeat / time -------------------------------------------------------------
    def _start_repeat(self, key, action):
        self.d.tap(action, self.source)
        self._repeat = [key, action, self.d.clock() + REPEAT_DELAY]

    def _stop_repeat(self, key):
        if self._repeat and self._repeat[0] == key:
            self._repeat = None

    def _pointer_axes(self):
        if self.suspended or not self.d.pointer:
            return None
        x, y = (self._norm(c) for c in self.profile.left)
        sx, sy = (self._norm(c) for c in self.profile.right) if self.profile.right else (0.0, 0.0)
        move = (x, y) if math.hypot(x, y) > POINTER_DEADZONE else (0.0, 0.0)
        scroll = tuple(v if abs(v) > POINTER_DEADZONE * 1.5 else 0.0 for v in (sx, sy))
        return (*move, *scroll) if any((*move, *scroll)) else None

    def needs_tick(self) -> bool:
        return bool(self._repeat or self._home_due is not None or self._pointer_axes())

    def tick(self):
        now = self.d.clock()
        if self._home_due is not None and now >= self._home_due:
            self._home_due = None
            self.d.tap(Action.HOME, self.source)
        if self._repeat and now >= self._repeat[2]:
            self.d.tap(self._repeat[1], self.source)
            if self._repeat:
                self._repeat[2] = now + REPEAT_INTERVAL
        axes = self._pointer_axes()
        if not axes:
            self._last_motion = None
            self._rest = [0.0, 0.0, 0.0, 0.0]
            return
        dt = TICK if self._last_motion is None else min(now - self._last_motion, 0.05)
        self._last_motion = now
        x, y, sx, sy = axes
        magnitude = math.hypot(x, y)
        if magnitude:
            curve = min(1.0, (magnitude - POINTER_DEADZONE) / (1 - POINTER_DEADZONE)) ** 2
            speed = (60 + (POINTER_SPEED - 60) * curve) / magnitude
            self._rest[0] += x * speed * dt
            self._rest[1] += y * speed * dt
        self._rest[2] += sx * abs(sx) * SCROLL_SPEED * dt
        self._rest[3] += sy * abs(sy) * SCROLL_SPEED * dt
        whole = [int(v) for v in self._rest]
        self._rest = [v - w for v, w in zip(self._rest, whole)]
        if whole[0] or whole[1]:
            self.d.move(whole[0], whole[1])
        if whole[2] or whole[3]:
            self.d.scroll(whole[2], whole[3])

    # -- lifecycle ------------------------------------------------------------------
    def set_suspended(self, suspended: bool):
        if suspended == self.suspended:
            return
        self.suspended = suspended
        self._repeat = None
        self._home_due = None
        self._armed.clear()
        self.d.release_source(self.source)

    def reset(self):
        """Forget held buttons (device lost or events dropped)."""
        self.down.clear()
        self._armed.clear()
        self._triggers.clear()
        self._repeat = None
        self._home_due = None
        self.d.release_source(self.source)

    close = reset

    @property
    def idle(self) -> bool:
        return not self.down


class _Pad:
    def __init__(self, device, mapper, grab_allowed):
        self.grab_allowed = grab_allowed
        self.device = device
        self.mapper = mapper
        self.grabbed = False
        self.task = None

    def update_grab(self):
        """Grab while we map, so other readers do not react twice; never while suspended."""
        try:
            wanted = not self.mapper.suspended and self.grab_allowed()
            if not wanted and self.grabbed:
                self.device.ungrab()
                self.grabbed = False
            elif wanted and not self.grabbed and self.mapper.idle:
                # Waiting for idle avoids other readers missing a button release.
                self.device.grab()
                self.grabbed = True
        except OSError as exc:
            log.debug("grab change failed on %s: %s", self.device.path, exc)


def _evdev_list():
    import evdev
    return evdev.list_devices()


def _evdev_open(path):
    import evdev
    return evdev.InputDevice(path)


class Manager:
    def __init__(self, dispatcher, list_devices=_evdev_list, open_device=_evdev_open, scan_interval=1.5,
                 grab_allowed=lambda: True):
        self.grab_allowed = grab_allowed
        self.d = dispatcher
        self.list_devices = list_devices
        self.open_device = open_device
        self.scan_interval = scan_interval
        self.suspended = False
        self.pads = {}
        self._ignored = set()
        self._wake = None

    def set_suspended(self, suspended: bool):
        if suspended != self.suspended:
            log.info("gamepad mapping %s", "suspended (game in foreground)" if suspended else "active")
        self.suspended = suspended
        for pad in self.pads.values():
            pad.mapper.set_suspended(suspended)
            pad.update_grab()
        self._poke()

    def _poke(self, *_):
        if self._wake is not None:
            self._wake.set()

    def scan(self):
        try:
            paths = set(self.list_devices())
        except OSError as exc:
            log.debug("cannot list input devices: %s", exc)
            return
        self._ignored &= paths
        for path in sorted(paths - self._ignored - set(self.pads)):
            try:
                device = self.open_device(path)
            except OSError:
                continue          # permissions may still be applied by udev: retry
            try:
                profile = None
                if not device.name.startswith(DEVICE_PREFIX):
                    profile = Profile.from_capabilities(device.capabilities(absinfo=True))
            except OSError:
                device.close()
                continue
            if profile is None:
                self._ignored.add(path)
                device.close()
                continue
            mapper = Mapper(profile, self.d, f"pad:{path}")
            mapper.set_suspended(self.suspended)
            pad = self.pads[path] = _Pad(device, mapper, self.grab_allowed)
            pad.update_grab()
            pad.task = asyncio.create_task(self._read(path, pad))
            log.info("gamepad connected: %s (%s)", device.name, path)

    async def _read(self, path, pad):
        try:
            async for event in pad.device.async_read_loop():
                pad.mapper.handle(event.type, event.code, event.value)
                if event.type == e.EV_SYN:
                    pad.update_grab()
                    self._poke()
        except OSError:
            log.info("gamepad disconnected: %s", path)
        except Exception:
            log.exception("gamepad %s failed", path)
        finally:
            self._drop(path, pad)

    def _drop(self, path, pad):
        if self.pads.get(path) is pad:
            del self.pads[path]
            pad.mapper.close()
            try:
                pad.device.close()
            except OSError:
                pass

    async def _ticker(self):
        while True:
            self._wake.clear()
            busy = [p for p in self.pads.values() if p.mapper.needs_tick()]
            if not busy:
                await self._wake.wait()
                continue
            await asyncio.sleep(TICK)
            for pad in list(self.pads.values()):
                pad.mapper.tick()

    async def run(self):
        self._wake = asyncio.Event()
        # pointer mode may be toggled elsewhere while a stick is deflected
        self.d.on_pointer_change(self._poke)
        ticker = asyncio.create_task(self._ticker())
        try:
            while True:
                self.scan()
                for pad in self.pads.values():
                    pad.update_grab()
                await asyncio.sleep(self.scan_interval)
        finally:
            self.d.remove_pointer_listener(self._poke)
            ticker.cancel()
            tasks = [p.task for p in self.pads.values()]
            for path, pad in list(self.pads.items()):
                pad.task.cancel()
                self._drop(path, pad)
            await asyncio.gather(ticker, *tasks, return_exceptions=True)
