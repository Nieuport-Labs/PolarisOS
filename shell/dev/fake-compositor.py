#!/usr/bin/env python3
"""Development stand-in for the compositor IPC socket.

Usage: fake-compositor.py /tmp/polaris.sock   (then POLARIS_SOCKET=/tmp/polaris.sock)
Type "home" or "menu" + Enter to send that event to subscribed clients.
"""
import json
import os
import socket
import sys
import threading

path = sys.argv[1] if len(sys.argv) > 1 else "/tmp/polaris-compositor.sock"
state = {
    "output": {"width": 1920, "height": 1080},
    "overscan": {"top": 0, "right": 0, "bottom": 0, "left": 0},
    "surround": {}, "calibration": False, "active": 1,
    "windows": [
        {"id": 1, "pid": 1, "app_id": "polaris-shell", "title": "PolarisOS", "active": True, "home": True},
        {"id": 2, "pid": 2, "app_id": "polaris-netflix", "title": "Netflix", "active": False, "home": False},
        {"id": 3, "pid": 3, "app_id": "polaris-spotify", "title": "Spotify", "active": False, "home": False},
    ],
}
subscribers = []


def send(conn, message):
    conn.sendall((json.dumps(message) + "\n").encode())


def serve(conn):
    for line in conn.makefile("r", encoding="utf-8"):
        request = json.loads(line)
        print("<-", request, flush=True)
        cmd, reply = request.get("cmd"), {"ok": True}
        if cmd == "get_state":
            reply.update(state)
        elif cmd == "list_windows":
            reply["windows"] = state["windows"]
        elif cmd == "set_overscan":
            state["overscan"] = {k: request.get(k, 0) for k in ("top", "right", "bottom", "left")}
            reply["overscan"] = state["overscan"]
        elif cmd == "set_calibration":
            state["calibration"] = request.get("enabled", False)
        elif cmd == "subscribe":
            subscribers.append(conn)
        elif cmd == "close":
            state["windows"] = [w for w in state["windows"] if w["home"] or w["id"] != request.get("id")]
        send(conn, reply)
        if cmd == "close":
            for s in subscribers:
                send(s, {"event": "windows", "windows": state["windows"]})
    if conn in subscribers:
        subscribers.remove(conn)


def accept(server):
    while True:
        conn, _ = server.accept()
        threading.Thread(target=serve, args=(conn,), daemon=True).start()


if os.path.exists(path):
    os.unlink(path)
server = socket.socket(socket.AF_UNIX)
server.bind(path)
server.listen()
threading.Thread(target=accept, args=(server,), daemon=True).start()
print("listening on", path, flush=True)
for line in sys.stdin:
    for s in subscribers:
        send(s, {"event": line.strip()})
threading.Event().wait()
