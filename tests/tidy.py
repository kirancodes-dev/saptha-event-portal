"""tests/tidy.py — one test database serves a whole run, so a test that makes
events takes them away again: the home page of a later test lists what is
coming up."""
import pytest


def _ids(db):
    return {d.id for d in db.collection('events').stream()}


@pytest.fixture
def no_events_left(real_app):
    _app, db = real_app
    before = _ids(db)
    yield
    for event_id in _ids(db) - before:
        db.collection('events').document(event_id).delete()
