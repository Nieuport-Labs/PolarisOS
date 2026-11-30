"""Abstract remote-control actions shared by every input source."""
from enum import Enum


class Action(str, Enum):
    UP = "up"
    DOWN = "down"
    LEFT = "left"
    RIGHT = "right"
    OK = "ok"
    BACK = "back"
    HOME = "home"
    MENU = "menu"
    VOLUME_UP = "volume_up"
    VOLUME_DOWN = "volume_down"
    MUTE = "mute"
    PLAY_PAUSE = "play_pause"
    STOP = "stop"
    NEXT = "next"
    PREV = "prev"
    REWIND = "rewind"
    FORWARD = "forward"
    ENTER = "enter"          # always a real Enter, even in pointer mode
    BACKSPACE = "backspace"
    POINTER_TOGGLE = "pointer_toggle"


DIRECTIONS = {Action.UP: (0, -1), Action.DOWN: (0, 1), Action.LEFT: (-1, 0), Action.RIGHT: (1, 0)}
REPEATABLE = frozenset(DIRECTIONS) | {Action.VOLUME_UP, Action.VOLUME_DOWN}
