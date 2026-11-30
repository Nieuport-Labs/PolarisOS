"""The refresh lock and the detached refresh (light enough for `continue`)."""
import fcntl
import os
import subprocess
import sys
from pathlib import Path

from .util import lock_file


def _try_lock():
    """A descriptor holding the refresh lock, or None if a refresh is running."""
    fd = lock_file("refresh")
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        os.close(fd)
        return None
    return fd


def running():
    fd = _try_lock()
    if fd is None:
        return True
    os.close(fd)
    return False


def start_background():
    """Start `refresh` detached; the child inherits the lock, so it counts at once."""
    fd = _try_lock()
    if fd is None:
        return True
    code = ("import sys; sys.path.insert(0, sys.argv.pop(1)); "
            "from polaris_media.cli import main; sys.exit(main())")
    library = str(Path(__file__).resolve().parents[1])
    try:
        subprocess.Popen(
            [sys.executable, "-I", "-B", "-c", code, library, "refresh", "--quiet",
             "--lock-fd", str(fd)],
            pass_fds=[fd], start_new_session=True, cwd="/", stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return True
    except OSError:
        return False
    finally:
        os.close(fd)
