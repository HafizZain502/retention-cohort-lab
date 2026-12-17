import pytest

from retention_lab.pipeline import run


@pytest.fixture(scope="session")
def con():
    """Pipeline run on the checked-in sample data."""
    return run()
