"""
tests/test_background_worker.py — UPG-766: a separate background worker
(Celery with Redis, docker-compose.yml and the college server) loads the
portal, keeps to its own database connections, and gets every scheduled job.
"""
import os
import subprocess
import sys
import types

import pytest
from flask import current_app

import celery_app
import routes_cron

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

FORK = '''
import os
from sqlalchemy import text
import db_pg
engine = db_pg.get_engine()
postgres = engine.dialect.name == 'postgresql'
who = lambda c: c.execute(text('select pg_backend_pid()' if postgres else 'select 7')).scalar()
with engine.connect() as c:
    parents = who(c)
assert engine.pool.checkedin() == 1          # the worker opened a connection before it copies itself
child = os.fork()
if child == 0:
    try:
        assert engine.pool.checkedin() == 0      # not the parent's one
        with engine.connect() as c:
            mine = who(c)
        assert not postgres or mine != parents
    except BaseException:
        import traceback; traceback.print_exc(); os._exit(1)
    os._exit(0)
_, status = os.waitpid(child, 0)
assert status == 0
with engine.connect() as c:
    assert who(c) == parents                  # and the parent's still works
print('fine')
'''


@pytest.mark.skipif(not hasattr(os, 'fork'), reason='this system never copies a process')
def test_a_copied_process_opens_its_own_database_connection(tmp_path):
    """Two processes on one connection read each other's answers: the event
    lifecycle job failed with a database error in one of the worker's processes."""
    for url in {f"sqlite:///{tmp_path / 'a.db'}", os.environ.get('TEST_DATABASE_URL') or f"sqlite:///{tmp_path / 'a.db'}"}:
        done = subprocess.run([sys.executable, '-c', FORK], cwd=ROOT, env={**os.environ, 'DATABASE_URL': url},
                              capture_output=True, text=True, timeout=60)
        assert (done.returncode, done.stdout.strip()) == (0, 'fine'), done.stderr[-2000:]


def test_the_worker_loads_the_portal_before_it_starts():
    from celery.signals import worker_init
    assert any(getattr(ref, '__call__', None) and ref() is celery_app._load_portal for _, ref in worker_init.receivers)


def test_a_worker_that_cannot_load_the_portal_stops_and_says_why(monkeypatch):
    class Refuses:
        def find_spec(self, name, path=None, target=None):
            if name == 'app':
                raise RuntimeError('Refusing to start in production. Fix these settings: BASE_URL')
    monkeypatch.delitem(sys.modules, 'app', raising=False)
    monkeypatch.setattr(sys, 'meta_path', [Refuses(), *sys.meta_path])
    with pytest.raises(SystemExit, match='could not load the portal: .*BASE_URL'):
        celery_app._load_portal()


def test_a_task_made_before_the_portal_was_loaded_still_runs_inside_it(monkeypatch):
    from flask import Flask

    @celery_app.celery.task(name='tests.which_settings')
    def which_settings():
        return current_app.config['MARK']
    assert which_settings.name == 'tests.which_settings'      # touching it builds the task class
    portal = Flask('portal')
    portal.config['MARK'] = 'the portal'
    monkeypatch.setattr(celery_app, '_flask_app', portal)
    assert which_settings.apply().get() == 'the portal'


def test_every_scheduled_job_runs_with_celery_beat_too():
    beat = celery_app.celery.conf.beat_schedule
    celery_app.celery.loader.import_default_modules()
    assert {e['task'] for e in beat.values()} <= set(celery_app.celery.tasks)

    named = [e['args'][0] for e in beat.values() if e['task'] == 'tasks.scheduled_tasks.run_job']
    assert sorted(named) == sorted(routes_cron.BEAT_JOBS)                     # each one once
    # The other three: reminders and lifecycle are tasks of their own, and with
    # a broker the outbox is empty.
    assert set(routes_cron.JOBS) - set(named) == {'reminders', 'lifecycle', 'outbox'}
    own = {e['task'].rsplit('.', 1)[1] for e in beat.values()}
    assert {'send_24h_reminders', 'send_3day_reminders', 'run_event_lifecycle'} <= own


def test_a_scheduled_job_is_run_by_its_name(monkeypatch):
    from tasks.scheduled_tasks import run_job
    monkeypatch.setitem(routes_cron.BEAT_JOBS, 'cleanup', lambda: {'sessions': 3})
    assert run_job.apply(args=('cleanup',)).get() == {'sessions': 3}
    assert run_job.apply(args=('no such job',)).failed()


def test_the_hourly_follow_ups_are_part_of_the_reminders_job(monkeypatch):
    fake = types.SimpleNamespace(send_24h_reminders=lambda: 'a', send_3day_reminders=lambda: 'b')
    monkeypatch.setitem(sys.modules, 'tasks.scheduled_tasks', fake)
    monkeypatch.setattr(routes_cron, '_followups', lambda: {'waitlist_seat': 'c', 'team_windows': 'd'})
    assert routes_cron._reminders() == {'day_before': 'a', 'three_days': 'b', 'waitlist_seat': 'c', 'team_windows': 'd'}
