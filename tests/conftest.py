import sys
from pathlib import Path
import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from pytutor.knowledge import OntologyKB  # noqa: E402
from baseline.baseline_kb import BaselineKB  # noqa: E402


@pytest.fixture(scope="session")
def kb():
    return OntologyKB()


@pytest.fixture(scope="session")
def kb_noreason():
    return OntologyKB(reason=False)


@pytest.fixture(scope="session")
def bkb():
    return BaselineKB()
