"""Strict validation of messages from the phone.

Everything the phone can ask for is listed here.  There is intentionally no way
to name a key code, a program or a file.
"""
import json

from .actions import Action
from .textinput import is_safe_text

PHONE_ACTIONS = frozenset(a.value for a in Action if a is not Action.POINTER_TOGGLE)
MAX_MOVE = 500
MAX_SCROLL = 20


class Invalid(ValueError):
    pass


def _integer(limit):
    return lambda v: type(v) is int and -limit <= v <= limit


def _one_of(values):
    return lambda v: isinstance(v, str) and v in values


_SCHEMA = {
    "auth": {"token": lambda v: isinstance(v, str)},
    "key": {"k": _one_of(PHONE_ACTIONS)},
    "move": {"dx": _integer(MAX_MOVE), "dy": _integer(MAX_MOVE)},
    "scroll": {"dx": _integer(MAX_SCROLL), "dy": _integer(MAX_SCROLL)},
    "click": {"b": _one_of(("left", "right"))},
    "text": {"text": is_safe_text},
    "pointer": {"on": lambda v: type(v) is bool},
    "ping": {},
}


def parse(raw: str) -> dict:
    try:
        message = json.loads(raw)
    except (ValueError, RecursionError) as exc:
        raise Invalid("not JSON") from exc
    if not isinstance(message, dict) or not isinstance(message.get("t"), str):
        raise Invalid("not a message")
    fields = _SCHEMA.get(message["t"])
    if fields is None or set(message) != {"t", *fields}:
        raise Invalid("unknown message")
    if not all(check(message[name]) for name, check in fields.items()):
        raise Invalid("bad value")
    return message
