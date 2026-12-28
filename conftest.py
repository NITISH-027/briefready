import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))


@pytest.fixture(autouse=True)
def _reset_verdict_cache():
    from api import cache

    cache.clear()
    yield
    cache.clear()
