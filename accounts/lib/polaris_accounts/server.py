"""The Unix socket in front of Service: one request line, one reply line.

The socket is world-writable; who is asking comes only from SO_PEERCRED."""
import json
import logging
import os
import socket
import socketserver
import struct
import threading
import time

from .errors import reply

log = logging.getLogger("polaris.accounts")

MAX_REQUEST = 6 * 1024 * 1024  # a surround image in base64
MAX_STRANGER_REQUEST = 4096
MAX_CONNECTIONS, MAX_PER_USER = 32, 4


def peer_uid(connection):
    data = connection.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED,
                                 struct.calcsize("3i"))
    return struct.unpack("3i", data)[1]


def _no_constants(name):
    raise ValueError(name)


class Handler(socketserver.BaseRequestHandler):
    def handle(self):
        uid = peer_uid(self.request)
        limit = MAX_REQUEST if self.server.service.caller(uid).role else MAX_STRANGER_REQUEST
        deadline = time.monotonic() + self.server.timeout_seconds
        data = bytearray()
        try:
            while True:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    return
                self.request.settimeout(remaining)
                chunk = self.request.recv(65536)
                if not chunk:
                    return self._send(reply("bad_request"))
                end = chunk.find(b"\n")
                data += chunk if end < 0 else chunk[:end]
                if len(data) > limit:
                    return self._send(reply("too_large"))
                if end >= 0:
                    break
            try:
                request = json.loads(data.decode("utf-8"), parse_constant=_no_constants)
            except (ValueError, RecursionError):
                return self._send(reply("bad_request"))
            self._send(self.server.service.handle(uid, request))
        except OSError:
            return

    def _send(self, message):
        self.request.settimeout(self.server.timeout_seconds)
        try:
            self.request.sendall(json.dumps(message).encode() + b"\n")
        except OSError:
            pass


class Server(socketserver.ThreadingMixIn, socketserver.UnixStreamServer):
    daemon_threads = True
    request_queue_size = 32

    def __init__(self, address, service, timeout, bind):
        super().__init__(address, Handler, bind_and_activate=bind)
        self.service, self.timeout_seconds = service, timeout
        self._count_lock = threading.Lock()
        self._open = {}  # connection -> uid

    @classmethod
    def bind(cls, path, service, timeout=10.0):
        server = cls(path, service, timeout, True)
        os.chmod(path, 0o666)
        return server

    @classmethod
    def from_systemd(cls, service, timeout=10.0):
        """Takes over the listening socket passed by polaris-accounts.socket."""
        if os.environ.get("LISTEN_PID") != str(os.getpid()) or \
                os.environ.get("LISTEN_FDS") != "1":
            raise RuntimeError("not started through polaris-accounts.socket")
        server = cls("", service, timeout, False)
        server.socket.close()
        server.socket = socket.socket(fileno=3)
        server.socket.set_inheritable(False)
        return server

    def process_request(self, request, client_address):
        try:
            uid = peer_uid(request)
        except OSError:
            return self.shutdown_request(request)
        with self._count_lock:
            full = (len(self._open) >= MAX_CONNECTIONS
                    or list(self._open.values()).count(uid) >= MAX_PER_USER)
            if not full:
                self._open[request] = uid
        if full:
            try:
                request.settimeout(1)
                request.sendall(json.dumps(reply("overloaded")).encode() + b"\n")
            except OSError:
                pass
            return self.shutdown_request(request)
        super().process_request(request, client_address)

    def shutdown_request(self, request):
        with self._count_lock:
            self._open.pop(request, None)
        super().shutdown_request(request)

    def handle_error(self, request, client_address):
        log.error("connection handler failed")  # no traceback: it may quote input
