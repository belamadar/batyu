import pytest

from core.catalogue import load_catalogue
from core.storage import Storage


@pytest.fixture(scope="session")
def catalogue():
    return load_catalogue()


@pytest.fixture
def store():
    with Storage(":memory:") as s:
        yield s
