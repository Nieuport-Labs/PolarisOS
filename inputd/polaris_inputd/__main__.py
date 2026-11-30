"""Command line entry point of polaris-inputd."""
import argparse
import asyncio
import logging
import sys

from . import __version__


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="polaris-inputd", description="PolarisOS input daemon")
    parser.add_argument("command", nargs="?", default="run", choices=["run", "forget-devices"],
                        help="run the daemon (default) or unpair all phones")
    parser.add_argument("-v", "--verbose", action="store_true")
    parser.add_argument("--version", action="version", version=__version__)
    args = parser.parse_args(argv)
    if args.command == "forget-devices":
        from .remote_auth import TokenStore
        TokenStore().forget_all()
        print("All paired phones have been removed.")
        return 0
    logging.basicConfig(level=logging.DEBUG if args.verbose else logging.INFO,
                        format="%(levelname)s %(name)s: %(message)s")
    from .daemon import main as run_daemon
    asyncio.run(run_daemon())
    return 0


if __name__ == "__main__":
    sys.exit(main())
