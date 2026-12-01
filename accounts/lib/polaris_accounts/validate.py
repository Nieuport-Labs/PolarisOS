"""Validation of everything that arrives from a client."""
import base64
import binascii
import re
import struct
import unicodedata
import zlib

from .errors import Failure

NAME_MAX = 32
PIN_RE = re.compile(r"[0-9]{4,8}")
ID_RE = re.compile(r"[a-z][a-z0-9]{0,31}")
COLOR_RE = re.compile(r"#[0-9a-fA-F]{6}")
SURROUND_MODES = ("black", "color", "blur")
LANGUAGES = ("cs", "en")
SIDES = ("top", "right", "bottom", "left")
MARGIN_MAX = 32767

AVATAR_BYTES, AVATAR_SIDE = 512 * 1024, 1024
SURROUND_BYTES, SURROUND_SIDE = 4 * 1024 * 1024, 8192


def name(value):
    """Display name: NFC, single spaces, no control, format or private characters."""
    if not isinstance(value, str) or len(value) > 4 * NAME_MAX:
        raise Failure("bad_name")
    value = unicodedata.normalize("NFC", value)
    if any(unicodedata.category(c)[0] == "C" or (c.isspace() and c != " ") for c in value):
        raise Failure("bad_name")
    value = " ".join(value.split())
    if not 1 <= len(value) <= NAME_MAX:
        raise Failure("bad_name")
    return value


def pin(value):
    if not isinstance(value, str) or not PIN_RE.fullmatch(value):
        raise Failure("bad_pin_format")
    return value


def account_id(value):
    if not isinstance(value, str) or not ID_RE.fullmatch(value):
        raise Failure("bad_request")
    return value


def boolean(value):
    if not isinstance(value, bool):
        raise Failure("bad_request")
    return value


def color(value):
    if not isinstance(value, str) or not COLOR_RE.fullmatch(value):
        raise Failure("bad_request")
    return value.lower()


def _png_size(data):
    if not data.startswith(b"\x89PNG\r\n\x1a\n"):
        return None
    offset, size = 8, None
    while offset + 12 <= len(data):
        length = struct.unpack_from(">I", data, offset)[0]
        end = offset + 12 + length
        if end > len(data):
            return None
        kind = data[offset + 4:offset + 8]
        if zlib.crc32(data[offset + 4:end - 4]) != struct.unpack_from(">I", data, end - 4)[0]:
            return None
        if offset == 8:
            if kind != b"IHDR" or length != 13:
                return None
            size = struct.unpack_from(">II", data, offset + 8)
        if kind == b"IEND":
            return size if end == len(data) else None
        offset = end
    return None


def _jpeg_size(data):
    if not data.startswith(b"\xff\xd8") or not data.endswith(b"\xff\xd9"):
        return None
    offset, size = 2, None
    while offset + 4 <= len(data):
        if data[offset] != 0xFF:
            return None
        marker = data[offset + 1]
        if marker == 0xFF:
            offset += 1
            continue
        length = struct.unpack_from(">H", data, offset + 2)[0]
        if length < 2 or offset + 2 + length > len(data):
            return None
        if marker == 0xDA:  # image data starts; the size must be known by now
            return size
        if 0xC0 <= marker <= 0xCF and marker not in (0xC4, 0xC8, 0xCC):
            if size is not None or length < 8:
                return None
            height, width = struct.unpack_from(">HH", data, offset + 5)
            size = (width, height)
        offset += 2 + length
    return None


def image(value, max_bytes, max_side, allow_jpeg=True):
    """Base64 image sent by the client (the service never opens client paths).
    Returns (bytes, extension). Checks structure and dimensions only."""
    if not isinstance(value, str) or not value or len(value) > max_bytes * 4 // 3 + 4:
        raise Failure("bad_image")
    try:
        data = base64.b64decode(value.encode("ascii"), validate=True)
    except (UnicodeError, binascii.Error):
        raise Failure("bad_image") from None
    size, extension = _png_size(data), ".png"
    if size is None and allow_jpeg:
        size, extension = _jpeg_size(data), ".jpg"
    if (len(data) > max_bytes or size is None
            or not all(1 <= side <= max_side for side in size)):
        raise Failure("bad_image")
    return data, extension
