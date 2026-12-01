"""polaris-accountsd: started by systemd through polaris-accounts.socket."""
import logging
import resource
import sys

from .paths import Paths
from .server import Server
from .service import Service
from .system import RealSystem


def main():
    logging.basicConfig(level=logging.INFO, format="%(message)s", stream=sys.stderr)
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    server = Server.from_systemd(Service(Paths(), RealSystem()))
    server.serve_forever()
    return 0
