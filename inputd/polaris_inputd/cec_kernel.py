"""CEC through the kernel API (/dev/cecN, <linux/cec.h>) using plain ioctls."""
import asyncio
import ctypes
import errno
import fcntl
import logging
import os

log = logging.getLogger(__name__)

_u8, _u16, _u32, _u64 = ctypes.c_uint8, ctypes.c_uint16, ctypes.c_uint32, ctypes.c_uint64


class Msg(ctypes.Structure):
    _fields_ = [("tx_ts", _u64), ("rx_ts", _u64), ("len", _u32), ("timeout", _u32),
                ("sequence", _u32), ("flags", _u32), ("msg", _u8 * 16), ("reply", _u8),
                ("rx_status", _u8), ("tx_status", _u8), ("tx_arb_lost_cnt", _u8),
                ("tx_nack_cnt", _u8), ("tx_low_drive_cnt", _u8), ("tx_error_cnt", _u8)]


class Caps(ctypes.Structure):
    _fields_ = [("driver", ctypes.c_char * 32), ("name", ctypes.c_char * 32),
                ("available_log_addrs", _u32), ("capabilities", _u32), ("version", _u32)]


class LogAddrs(ctypes.Structure):
    _fields_ = [("log_addr", _u8 * 4), ("log_addr_mask", _u16), ("cec_version", _u8),
                ("num_log_addrs", _u8), ("vendor_id", _u32), ("flags", _u32),
                ("osd_name", ctypes.c_char * 15), ("primary_device_type", _u8 * 4),
                ("log_addr_type", _u8 * 4), ("all_device_types", _u8 * 4),
                ("features", (_u8 * 12) * 4)]


def _ioc(direction, number, ctype):
    return direction << 30 | ctypes.sizeof(ctype) << 16 | ord("a") << 8 | number


_WRITE, _READ = 1, 2
CEC_ADAP_G_CAPS = _ioc(_READ | _WRITE, 0, Caps)
CEC_ADAP_G_PHYS_ADDR = _ioc(_READ, 1, _u16)
CEC_ADAP_G_LOG_ADDRS = _ioc(_READ, 3, LogAddrs)
CEC_ADAP_S_LOG_ADDRS = _ioc(_READ | _WRITE, 4, LogAddrs)
CEC_TRANSMIT = _ioc(_READ | _WRITE, 5, Msg)
CEC_RECEIVE = _ioc(_READ | _WRITE, 6, Msg)
CEC_S_MODE = _ioc(_WRITE, 9, _u32)

CEC_MODE_INITIATOR = 0x1
CEC_MODE_FOLLOWER = 0x10
CEC_MODE_EXCL_FOLLOWER = 0x20
CEC_CAP_LOG_ADDRS = 1 << 1
CEC_CAP_TRANSMIT = 1 << 2
CEC_LOG_ADDRS_FL_ALLOW_RC_PASSTHRU = 1 << 1

_VERSION_1_4 = 5
_PLAYBACK_DEVTYPE, _PLAYBACK_ADDR_TYPE = 4, 3
_UNREGISTERED = 0xF


class _System:
    open = staticmethod(os.open)
    close = staticmethod(os.close)

    @staticmethod
    def ioctl(fd, request, arg):
        fcntl.ioctl(fd, request, arg, True)


class KernelAdapter:
    reply = True

    def __init__(self, path, system=_System, osd_name=b"PolarisOS"):
        self.path = path
        self.description = f"kernel adapter {path}"
        self.sys = system
        self.osd_name = osd_name
        self.fd = None
        self._configured = False
        self._loop = None

    def _ioctl(self, request, arg):
        self.sys.ioctl(self.fd, request, arg)
        return arg

    def open(self):
        self.fd = self.sys.open(self.path, os.O_RDWR | os.O_NONBLOCK)
        try:
            caps = self._ioctl(CEC_ADAP_G_CAPS, Caps()).capabilities
            if not caps & CEC_CAP_TRANSMIT:
                raise OSError(errno.ENOTSUP, "adapter cannot transmit")
            try:
                self._ioctl(CEC_S_MODE, _u32(CEC_MODE_INITIATOR | CEC_MODE_EXCL_FOLLOWER))
            except OSError as exc:
                if exc.errno != errno.EBUSY:
                    raise
                self._ioctl(CEC_S_MODE, _u32(CEC_MODE_INITIATOR | CEC_MODE_FOLLOWER))
            if caps & CEC_CAP_LOG_ADDRS:
                self._configure()
        except OSError:
            self.sys.close(self.fd)
            self.fd = None
            raise

    def _configure(self):
        current = self._ioctl(CEC_ADAP_G_LOG_ADDRS, LogAddrs())
        if current.num_log_addrs:
            if not current.flags & CEC_LOG_ADDRS_FL_ALLOW_RC_PASSTHRU:
                return                      # somebody else's working setup: keep it
            # With RC passthrough the kernel would inject the keys (including
            # power) as an input device too; take the adapter over.
            self._ioctl(CEC_ADAP_S_LOG_ADDRS, LogAddrs())
        wanted = LogAddrs()
        wanted.cec_version = _VERSION_1_4
        wanted.num_log_addrs = 1
        wanted.vendor_id = 0xFFFFFFFF
        wanted.flags = 0                    # deliberately no RC passthrough
        wanted.osd_name = self.osd_name
        wanted.primary_device_type[0] = _PLAYBACK_DEVTYPE
        wanted.log_addr_type[0] = _PLAYBACK_ADDR_TYPE
        wanted.all_device_types[0] = 0x10
        self._ioctl(CEC_ADAP_S_LOG_ADDRS, wanted)
        self._configured = True

    def address(self):
        logical = self._ioctl(CEC_ADAP_G_LOG_ADDRS, LogAddrs()).log_addr[0]
        physical = self._ioctl(CEC_ADAP_G_PHYS_ADDR, _u16()).value
        return (logical if logical <= _UNREGISTERED else _UNREGISTERED), physical

    def send(self, data: bytes):
        message = Msg()
        message.len = len(data)
        message.msg[: len(data)] = data
        try:
            self._ioctl(CEC_TRANSMIT, message)
        except OSError as exc:              # TV off, not yet configured, ...
            log.debug("CEC transmit failed: %s", exc)

    def wake_tv(self):
        try:
            logical, physical = self.address()
        except OSError as exc:
            log.debug("CEC address unavailable: %s", exc)
            return
        self.send(bytes([logical << 4, 0x04]))                       # Image View On
        if physical != 0xFFFF:
            self.send(bytes([logical << 4 | 0xF, 0x82, physical >> 8, physical & 0xFF]))

    def read(self):
        """All pending received messages; raises OSError if the adapter is gone."""
        messages = []
        for _ in range(32):
            message = Msg()
            try:
                self._ioctl(CEC_RECEIVE, message)
            except OSError as exc:
                if exc.errno in (errno.EAGAIN, errno.ETIMEDOUT):
                    break
                raise
            if message.tx_status and not message.rx_status:
                continue                    # result of our own transmission
            messages.append(bytes(message.msg[: min(message.len, 16)]))
        return messages

    def start(self, emit):
        self._loop = asyncio.get_running_loop()

        def readable():
            try:
                for data in self.read():
                    emit("message", data)
            except OSError as exc:
                log.warning("CEC adapter lost: %s", exc)
                emit("lost")

        self._loop.add_reader(self.fd, readable)

    def close(self):
        if self.fd is None:
            return
        if self._loop is not None:
            self._loop.remove_reader(self.fd)
        if self._configured:
            try:
                self._ioctl(CEC_ADAP_S_LOG_ADDRS, LogAddrs())        # leave the bus
            except OSError:
                pass
        self.sys.close(self.fd)
        self.fd = None
