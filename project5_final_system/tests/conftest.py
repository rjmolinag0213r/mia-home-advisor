import pathlib
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


@pytest.fixture(scope="session")
def quick_run(tmp_path_factory):
    """One quick end-to-end run (tiny epochs) into a temp outputs folder, shared by the API + smoke tests."""
    from src.integration import orchestrate
    out = tmp_path_factory.mktemp("outputs")
    report = orchestrate.run(["all"], outputs=str(out), quick=True)
    return out, report
