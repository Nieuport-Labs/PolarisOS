"""Turns actions into virtual input, including the global pointer ("cursor") mode."""
import time

from evdev import ecodes as e

from .actions import DIRECTIONS, Action
from .outputs import ACTION_KEYS

_STEP = 12          # pixels per arrow press in pointer mode
_STEP_MAX = 72
_ACCEL_WINDOW = 0.35
_BUTTON_NAMES = {"left": e.BTN_LEFT, "right": e.BTN_RIGHT, "middle": e.BTN_MIDDLE}


class Dispatcher:
    def __init__(self, out, clock=time.monotonic):
        self.out = out
        self.clock = clock
        self.pointer = False
        self._held = {}           # (kind, code) -> set of sources
        self._pointer_listeners = []
        self._activity_listeners = []
        self._last_dir = (None, 0.0, 0)

    # -- listeners ---------------------------------------------------------
    def on_pointer_change(self, callback):
        self._pointer_listeners.append(callback)

    def remove_pointer_listener(self, callback):
        if callback in self._pointer_listeners:
            self._pointer_listeners.remove(callback)

    def on_activity(self, callback):
        self._activity_listeners.append(callback)

    def activity(self):
        for callback in list(self._activity_listeners):
            callback()

    # -- mode ----------------------------------------------------------------
    def set_pointer(self, enabled: bool):
        enabled = bool(enabled)
        if enabled == self.pointer:
            return
        self.release_all()
        self.pointer = enabled
        for callback in list(self._pointer_listeners):
            callback(enabled)

    # -- actions ---------------------------------------------------------------
    def tap(self, action: Action, source: str = "tap"):
        self.press(action, source)
        self.release(action, source)

    def press(self, action: Action, source: str):
        self.activity()
        if action is Action.POINTER_TOGGLE:
            self.set_pointer(not self.pointer)
        elif self.pointer and action in DIRECTIONS:
            self._nudge(action)
        elif self.pointer and action is Action.OK:
            self._set_held(("button", e.BTN_LEFT), source, True)
        else:
            self._set_held(("key", ACTION_KEYS[action]), source, True)

    def release(self, action: Action, source: str):
        if action is Action.POINTER_TOGGLE:
            return
        if action is Action.OK:
            self._set_held(("button", e.BTN_LEFT), source, False)
        self._set_held(("key", ACTION_KEYS[action]), source, False)

    def _nudge(self, action):
        now = self.clock()
        last, when, count = self._last_dir
        count = count + 1 if last is action and now - when < _ACCEL_WINDOW else 0
        self._last_dir = (action, now, count)
        step = min(_STEP + 10 * max(0, count - 1), _STEP_MAX)
        dx, dy = DIRECTIONS[action]
        self.out.move(dx * step, dy * step)

    # -- raw pointer -------------------------------------------------------------
    def move(self, dx: int, dy: int):
        self.activity()
        self.out.move(dx, dy)

    def scroll(self, dx: int, dy: int):
        self.activity()
        self.out.scroll(dx, dy)

    def click(self, name: str):
        self.activity()
        item = ("button", _BUTTON_NAMES[name])
        self._set_held(item, "click", True)
        self._set_held(item, "click", False)

    def hold_button(self, code: int, source: str, down: bool):
        if down:
            self.activity()
        self._set_held(("button", code), source, down)

    # -- held state ----------------------------------------------------------------
    def _set_held(self, item, source, down):
        holders = self._held.get(item)
        emit = self.out.key if item[0] == "key" else self.out.button
        if down:
            if holders is None:
                self._held[item] = {source}
                emit(item[1], 1)
            else:
                holders.add(source)
        elif holders is not None and source in holders:
            holders.discard(source)
            if not holders:
                del self._held[item]
                emit(item[1], 0)

    def release_source(self, source: str):
        for item in [i for i, holders in self._held.items() if source in holders]:
            self._set_held(item, source, False)

    def release_all(self):
        for item, holders in list(self._held.items()):
            for source in list(holders):
                self._set_held(item, source, False)
