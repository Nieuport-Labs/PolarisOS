"""Which applications are running.

Every application is started as the leader of its own session, so its helper
processes (and their windows) can be recognised even if a wrapper exits.
"""
import os
import time

from .util import read_json, runtime_dir, write_json


def _stat(pid):
    """(state, ppid, session, starttime) from /proc, or None."""
    try:
        with open(f"/proc/{int(pid)}/stat", "rb") as f:
            fields = f.read().rsplit(b")", 1)[1].split()
        return fields[0], int(fields[1]), int(fields[3]), int(fields[19])
    except (OSError, ValueError, IndexError, TypeError):
        return None


def _path(app_id):
    return runtime_dir() / f"{app_id}.json"


def record(app_id, pid):
    stat = _stat(pid)
    write_json(_path(app_id), {"pid": pid, "start": stat[3] if stat else 0, "time": time.time()})


def running(app_id):
    """The record of a still running application, or None."""
    rec = read_json(_path(app_id))
    if not rec or not isinstance(rec.get("pid"), int) or rec["pid"] <= 1:
        return None
    pid = rec["pid"]
    leader = _stat(pid)
    if leader:
        if leader[3] != rec.get("start"):
            return None  # the pid now belongs to somebody else
        if leader[0] != b"Z":
            return rec
    for name in os.listdir("/proc"):
        if name.isdigit() and int(name) != pid:
            stat = _stat(name)
            if stat and stat[2] == pid and stat[0] != b"Z":
                return rec
    return None


def belongs_to(pid, leader):
    """Is `pid` the process `leader`, in its session, or one of its descendants?"""
    for _ in range(64):
        if pid == leader:
            return True
        stat = _stat(pid)
        if not stat:
            return False
        if stat[2] == leader:
            return True
        pid = stat[1]
        if pid <= 1:
            return False
    return False


def forget(app_id):
    _path(app_id).unlink(missing_ok=True)
