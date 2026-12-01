import os
import sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "lib"))
sys.path.insert(0, HERE)

from fakes import GREETER_UID, Env  # noqa: E402


@pytest.fixture
def env(tmp_path):
    return Env(tmp_path)


@pytest.fixture
def family(env):
    """Admin with a PIN, a normal user with a PIN, a user without PIN, a child."""
    env.ok(GREETER_UID, op="create_first_admin", name="Jirka", pin="1234")
    env.ok(0, op="create", name="Anna", pin="5678")
    env.ok(0, op="create", name="Host")
    env.ok(0, op="create", name="Děti", child=True)
    return env
