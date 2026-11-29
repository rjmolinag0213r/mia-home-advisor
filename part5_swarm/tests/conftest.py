import pathlib
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from swarm.blackboard import Blackboard
from swarm.world import World


@pytest.fixture
def world():
    return World.load()


@pytest.fixture
def bb():
    return Blackboard("test")
