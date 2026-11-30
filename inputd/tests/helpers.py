"""Shared fakes for the test-suite."""
import asyncio

from polaris_inputd.dispatcher import Dispatcher
from polaris_inputd.outputs import RecordingBackend


class Clock:
    def __init__(self, t=1000.0):
        self.t = t

    def __call__(self):
        return self.t


def make_dispatcher():
    out = RecordingBackend()
    clock = Clock()
    return Dispatcher(out, clock=clock), out, clock


def run(coro, timeout=20):
    async def wrapper():
        return await asyncio.wait_for(coro, timeout)

    return asyncio.run(wrapper())


async def until(predicate, timeout=5.0):
    loop = asyncio.get_running_loop()
    end = loop.time() + timeout
    while not predicate():
        if loop.time() > end:
            raise AssertionError("condition not reached")
        await asyncio.sleep(0.01)
