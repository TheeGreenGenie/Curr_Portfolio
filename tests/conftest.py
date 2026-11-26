import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

# Test runs never add to the real key-use counts in instance/.
import tempfile  # noqa: E402
os.environ['STATS_DB'] = os.path.join(tempfile.mkdtemp(prefix='swipas-stats-'), 'stats.sqlite3')

from app import app as flask_app  # noqa: E402
import content  # noqa: E402


@pytest.fixture
def app():
    flask_app.config.update(TESTING=True)
    yield flask_app


@pytest.fixture
def client(app):
    return app.test_client()


@pytest.fixture
def books():
    return flask_app.config['BOOKS']


@pytest.fixture
def raw_projects():
    import json
    with open(os.path.join(ROOT, 'data', 'projects.json'), encoding='utf-8') as f:
        return json.load(f)


@pytest.fixture
def raw_poems():
    import json
    with open(os.path.join(ROOT, 'data', 'poems.json'), encoding='utf-8') as f:
        return json.load(f)
