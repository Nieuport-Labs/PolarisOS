"""CEC through libcec's Python binding, for USB adapters without a kernel driver."""
import asyncio
import logging

log = logging.getLogger(__name__)

# The SWIG binding keeps raw pointers into a configuration that has callbacks
# registered.  Freeing such an object crashes the interpreter on the next use,
# so every one we create stays referenced for the life of the process.
_KEEP_ALIVE = []


class LibCecAdapter:
    reply = False            # libcec answers protocol messages itself

    def __init__(self, module=None):
        self.module = module
        self.description = "libcec adapter"
        self._lib = None
        self._emit = None
        self._loop = None

    def open(self):
        """Blocking; run in a thread.  Raises OSError if there is no usable adapter."""
        if self.module is None:
            import cec
            self.module = cec
        # Probe without callbacks first: that object can safely be thrown away.
        probe = self._create(self._configuration())
        try:
            ports = [found.strComName for found in probe.DetectAdapters()]
        finally:
            probe.Close()
        if not ports:
            raise OSError("libcec found no adapter")
        config = self._configuration()
        config.SetKeyPressCallback(self._on_key)
        config.SetCommandCallback(self._on_command)
        lib = self._create(config)
        _KEEP_ALIVE.append((config, lib))
        for port in ports:
            if lib.Open(port):
                self._lib = lib
                self.description = f"libcec adapter {port}"
                return
        lib.Close()
        raise OSError("libcec could not open its adapter")

    def _configuration(self):
        cec = self.module
        config = cec.libcec_configuration()
        config.clientVersion = cec.LIBCEC_VERSION_CURRENT
        config.strDeviceName = "PolarisOS"
        config.bActivateSource = 0
        config.deviceTypes.Add(cec.CEC_DEVICE_TYPE_PLAYBACK_DEVICE)
        # We decide about TV power ourselves; opening/closing must not touch it.
        config.wakeDevices.Clear()
        config.powerOffDevices.Clear()
        return config

    def _create(self, config):
        lib = self.module.ICECAdapter.Create(config)
        if not lib:
            raise OSError("libcec could not be initialised")
        return lib

    def start(self, emit):
        self._loop = asyncio.get_running_loop()
        self._emit = emit

    # callbacks arrive on libcec's own thread
    def _post(self, *event):
        if self._emit is not None:
            try:
                self._loop.call_soon_threadsafe(self._emit, *event)
            except RuntimeError:          # event loop is shutting down
                pass

    def _on_key(self, key, duration):
        if duration:
            self._post("release")
        else:
            self._post("press", int(key))
        return 0

    def _on_command(self, command):
        direction, _, payload = str(command).strip().partition(" ")
        if direction == ">>":
            try:
                self._post("message", bytes.fromhex(payload.replace(":", "")))
            except ValueError:
                pass
        return 0

    def address(self):
        return 0xF, 0xFFFF                # unused: libcec builds the messages

    def send(self, data):
        pass

    def wake_tv(self):
        if self._lib is not None:
            self._lib.PowerOnDevices(self.module.CECDEVICE_TV)
            self._lib.SetActiveSource()

    def close(self):
        self._emit = None
        if self._lib is not None:
            lib, self._lib = self._lib, None
            lib.Close()
