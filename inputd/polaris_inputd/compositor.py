"""Read-only client for the compositor IPC socket (docs/INTERFACES.md)."""
import asyncio
import json
import logging
import os

log = logging.getLogger(__name__)
_LIMIT = 1 << 20


def socket_path() -> str:
    explicit = os.environ.get("POLARIS_SOCKET")
    if explicit:
        return explicit
    runtime = os.environ.get("XDG_RUNTIME_DIR") or f"/run/user/{os.getuid()}"
    return os.path.join(runtime, "polaris-compositor.sock")


def _decode(line: bytes):
    try:
        value = json.loads(line)
    except (ValueError, RecursionError):
        return None
    return value if isinstance(value, dict) else None


class Client:
    def __init__(self, path=None, retry=2.0, poll=2.0, timeout=3.0):
        self.path = path
        self.retry = retry
        self.poll = poll
        self.timeout = timeout

    def _path(self):
        return self.path or socket_path()

    async def request(self, cmd: str, **params):
        """One request/reply on a fresh connection; None if unavailable."""
        writer = None
        try:
            async with asyncio.timeout(self.timeout):
                reader, writer = await asyncio.open_unix_connection(self._path(), limit=_LIMIT)
                writer.write(json.dumps({"cmd": cmd, **params}).encode() + b"\n")
                await writer.drain()
                reply = _decode(await reader.readline())
        except (OSError, ValueError, TimeoutError):
            return None
        finally:
            if writer is not None:
                writer.close()
        return reply if reply and reply.get("ok") is True else None

    async def list_windows(self):
        reply = await self.request("list_windows")
        windows = reply.get("windows") if reply else None
        return windows if isinstance(windows, list) else None

    async def watch(self, callback):
        """Call ``callback(windows)`` on every change; ``None`` when unreachable.

        Events give low latency; periodic polling covers anything the events
        do not (the contract does not say focus changes always emit one).
        """
        while True:
            writer = None
            try:
                reader, writer = await asyncio.open_unix_connection(self._path(), limit=_LIMIT)
                writer.write(b'{"cmd": "subscribe"}\n')
                await writer.drain()
                callback(await self.list_windows())
                await self._follow(reader, callback)
            except (OSError, ValueError):
                pass
            finally:
                if writer is not None:
                    writer.close()
            callback(None)
            await asyncio.sleep(self.retry)

    async def _follow(self, reader, callback):
        pending = asyncio.ensure_future(reader.readline())
        try:
            while True:
                done, _ = await asyncio.wait({pending}, timeout=self.poll)
                if not done:
                    callback(await self.list_windows())
                    continue
                line = pending.result()
                if not line:
                    return
                pending = asyncio.ensure_future(reader.readline())
                message = _decode(line)
                if not message or "event" not in message:
                    continue
                windows = message.get("windows")
                callback(windows if isinstance(windows, list) else await self.list_windows())
        finally:
            pending.cancel()
