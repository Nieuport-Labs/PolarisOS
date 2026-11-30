"""The shared Polaris configuration (read only; read on every launch)."""
from .util import config_dir, read_json

DEFAULTS = {"engine": "auto", "adblock": True, "adblockProvider": "builtin"}
ALLOWED = {"engine": ("auto", "brave", "chromium"), "adblockProvider": ("builtin", "ublock")}


def browser():
    section = (read_json(config_dir() / "config.json") or {}).get("browser")
    result = dict(DEFAULTS)
    if isinstance(section, dict):
        if isinstance(section.get("adblock"), bool):
            result["adblock"] = section["adblock"]
        for key, allowed in ALLOWED.items():
            if section.get(key) in allowed:
                result[key] = section[key]
    return result
