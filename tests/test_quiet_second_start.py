"""UPG-659: starting again on the same SQLite file reports no failed index."""
import os
import sqlite3
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
START = 'import db_pg; db_pg.init_db(); print("STARTED")'
INDEX = 'uq_registrations_active_lead'


def _start(path):
    env = dict(os.environ, DATABASE_URL=f'sqlite:///{path}', FLASK_ENV='development', CLOUD_SQL_INSTANCE='')
    env.pop('TEST_DATABASE_URL', None)
    r = subprocess.run([sys.executable, '-c', START], cwd=ROOT, env=env, capture_output=True, text=True, timeout=120)
    assert 'STARTED' in r.stdout, r.stderr[-1500:]
    return r.stderr


def _has_index(path):
    with sqlite3.connect(path) as conn:
        return conn.execute("SELECT count(*) FROM sqlite_master WHERE name = ?", (INDEX,)).fetchone()[0] == 1


def test_a_second_start_reports_nothing(tmp_path):
    path = tmp_path / 'portal.db'
    _start(path)
    assert _has_index(path)
    said = _start(path)
    assert INDEX not in said and "couldn't add index" not in said, said


def test_a_missing_index_is_still_added(tmp_path):
    path = tmp_path / 'portal.db'
    _start(path)
    with sqlite3.connect(path) as conn:
        conn.execute(f'DROP INDEX {INDEX}')
    _start(path)
    assert _has_index(path)
