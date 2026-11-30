"""HDMI-CEC message handling, independent of how the bytes are transported."""
import logging
import time

from .actions import REPEATABLE, Action

log = logging.getLogger(__name__)

# <User Control Pressed> operands
UI_KEYS = {
    0x00: Action.OK, 0x01: Action.UP, 0x02: Action.DOWN, 0x03: Action.LEFT, 0x04: Action.RIGHT,
    0x09: Action.HOME, 0x0A: Action.MENU, 0x0B: Action.MENU, 0x10: Action.MENU, 0x11: Action.MENU,
    0x0D: Action.BACK, 0x91: Action.BACK,            # 0x91: Samsung "return"
    0x2B: Action.OK,
    0x41: Action.VOLUME_UP, 0x42: Action.VOLUME_DOWN, 0x43: Action.MUTE,
    0x44: Action.PLAY_PAUSE, 0x45: Action.STOP, 0x46: Action.PLAY_PAUSE,
    0x48: Action.REWIND, 0x49: Action.FORWARD, 0x4B: Action.NEXT, 0x4C: Action.PREV,
    0x60: Action.PLAY_PAUSE, 0x61: Action.PLAY_PAUSE,
    0x71: Action.POINTER_TOGGLE,                      # blue button
}
POWER_KEYS = frozenset({0x40, 0x6B, 0x6C, 0x6D})

TV, BROADCAST = 0x0, 0xF
FEATURE_ABORT, IMAGE_VIEW_ON, GIVE_DECK_STATUS, STANDBY = 0x00, 0x04, 0x1A, 0x36
USER_CONTROL_PRESSED, USER_CONTROL_RELEASED = 0x44, 0x45
ROUTING_CHANGE, ACTIVE_SOURCE, REQUEST_ACTIVE_SOURCE, SET_STREAM_PATH = 0x80, 0x82, 0x85, 0x86
MENU_REQUEST, MENU_STATUS, GIVE_POWER_STATUS, REPORT_POWER_STATUS = 0x8D, 0x8E, 0x8F, 0x90

LOST_RELEASE = 0.7       # a "pressed" later than this is a new press
REPEAT_DELAY, REPEAT_INTERVAL = 0.4, 0.1
LONG_BACK = 1.0


class PowerSync:
    """Follow the TV's power state.  Best effort; see README for the limits.

    TV to standby -> suspend this computer after a cancellable delay.
    Computer starts or resumes -> wake the TV.
    """

    DELAY = 30.0
    GRACE = 120.0        # never suspend this soon after start/resume

    def __init__(self, wake_tv, clock=time.monotonic):
        self.wake_tv = wake_tv
        self.clock = clock
        self.enabled = False
        self._since = 0.0
        self._deadline = None

    def enable(self, enabled: bool):
        self.enabled = enabled
        self._deadline = None
        if enabled:
            self.resumed()

    def resumed(self):
        self._deadline = None
        self._since = self.clock()
        if self.enabled:
            self.wake_tv()

    def tv_standby(self):
        if self.enabled and self._deadline is None and self.clock() - self._since >= self.GRACE:
            self._deadline = self.clock() + self.DELAY
            log.info("TV went to standby; suspending in %d s unless there is activity", self.DELAY)

    def activity(self):
        if self._deadline is not None:
            log.info("suspend cancelled")
            self._deadline = None

    tv_on = activity

    def due(self) -> bool:
        if self._deadline is None or self.clock() < self._deadline:
            return False
        self._deadline = None
        return True


class Protocol:
    def __init__(self, dispatcher, send, address, power=None, reply=True, keys=True,
                 clock=time.monotonic):
        """``reply`` is False for libcec, which answers messages and decodes keys itself."""
        self.d = dispatcher
        self._send = send
        self.address = address      # () -> (logical, physical)
        self.power = power
        self.reply = reply
        self.keys = keys
        self.clock = clock
        self.active = False
        self._held = None           # [code, first, last_seen, last_emit, went_home]

    # -- keys ---------------------------------------------------------------------
    def key_press(self, code: int):
        if code in POWER_KEYS:
            log.info("ignoring the remote's power key (0x%02x)", code)
            return
        action = UI_KEYS.get(code)
        if action is None or not self.keys:
            log.debug("unmapped CEC key 0x%02x", code)
            return
        now = self.clock()
        held = self._held
        if held and held[0] == code and now - held[2] < LOST_RELEASE:
            held[2] = now
            if (action in REPEATABLE and now - held[1] >= REPEAT_DELAY
                    and now - held[3] >= REPEAT_INTERVAL):
                held[3] = now
                self.d.tap(action, "cec")
            self._long_back(now)
            return
        self._held = [code, now, now, now, False]
        self.d.tap(action, "cec")

    def key_release(self):
        if self._held:
            self._long_back(self.clock())
            self._held = None

    def _long_back(self, now):
        held = self._held
        if UI_KEYS[held[0]] is Action.BACK and not held[4] and now - held[1] >= LONG_BACK:
            held[4] = True
            self.d.tap(Action.HOME, "cec")

    # -- messages ------------------------------------------------------------------
    def handle(self, data: bytes):
        if len(data) < 2:
            return                   # polling message
        source, destination, opcode = data[0] >> 4, data[0] & 0xF, data[1]
        params = data[2:]
        directed = destination != BROADCAST
        if opcode == USER_CONTROL_PRESSED:
            if self.reply and params:
                self.key_press(params[0])
        elif opcode == USER_CONTROL_RELEASED:
            if self.reply:
                self.key_release()
        elif opcode == STANDBY:
            if source == TV:
                self.active = False
                if self.power:
                    self.power.tv_standby()
        elif opcode == REPORT_POWER_STATUS:
            if source == TV and params[:1] == b"\x00" and self.power:
                self.power.tv_on()
        elif opcode in (SET_STREAM_PATH, ROUTING_CHANGE):
            path = params[-2:]
            if self.power:
                self.power.tv_on()
            if len(path) == 2:
                self.active = int.from_bytes(path, "big") == self.address()[1]
                if self.active and opcode == SET_STREAM_PATH:
                    self._announce()
        elif opcode == ACTIVE_SOURCE:
            self.active = False
            if self.power:
                self.power.tv_on()
        elif opcode == REQUEST_ACTIVE_SOURCE:
            if self.active:
                self._announce()
        elif directed and opcode == GIVE_POWER_STATUS:
            self._reply(source, REPORT_POWER_STATUS, 0x00)
        elif directed and opcode == MENU_REQUEST:
            self._reply(source, MENU_STATUS, 0x00)       # activated: send us keys
        elif directed and opcode == GIVE_DECK_STATUS:
            self._reply(source, FEATURE_ABORT, opcode, 0x00)

    def _reply(self, destination, *payload):
        if self.reply and destination != BROADCAST:
            logical = self.address()[0]
            self._send(bytes([logical << 4 | destination, *payload]))

    def _announce(self):
        if self.reply:
            logical, physical = self.address()
            if physical != 0xFFFF:
                self._send(bytes([logical << 4 | BROADCAST, ACTIVE_SOURCE,
                                  physical >> 8, physical & 0xFF]))
