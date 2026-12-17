import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parents[1]))


@pytest.fixture(scope="session")
def app():
    from app import create_app
    return create_app()


@pytest.fixture(scope="session")
def k(app):
    return app.tutor.k
