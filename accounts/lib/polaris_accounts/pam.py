"""PAM check run by pam_exec for the polaris-login service only.

  nopin  succeeds for a PolarisOS account that has no PIN (asks nothing)
  pin    reads the PIN from standard input and checks it, rate limited

Anything unexpected is a refusal."""
import logging
import sys
import syslog

from . import auth, validate

SERVICE = "polaris-login"


def check(mode, environ, token, service):
    if environ.get("PAM_SERVICE") != SERVICE or environ.get("PAM_TYPE") != "auth":
        return False
    record = service.managed(environ.get("PAM_USER"))
    if record is None:
        return False
    if mode == "nopin":
        return record["pin"] is None
    if mode != "pin" or record["pin"] is None:
        return False
    token = token.removesuffix(b"\n").removesuffix(b"\0")
    try:
        pin = token.decode("ascii")
    except UnicodeError:
        return False
    if not validate.PIN_RE.fullmatch(pin):
        return False
    return service.limiter.attempt(
        record["id"], lambda: auth.verify_pin(pin, record["pin"])).status == "ok"


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    import os

    from .paths import Paths
    from .service import Service
    from .system import RealSystem
    logging.disable(logging.CRITICAL)
    try:
        mode = argv[0] if len(argv) == 1 else ""
        token = sys.stdin.buffer.read(256) if mode == "pin" else b""
        allowed = check(mode, os.environ, token, Service(Paths(), RealSystem()))
    except BaseException as error:
        syslog.syslog(syslog.LOG_AUTHPRIV | syslog.LOG_ERR,
                      f"polaris-pam: {type(error).__name__}")
        return 1
    return 0 if allowed else 1
