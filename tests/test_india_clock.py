"""UPG-657: the portal keeps India's time on a server set to another zone."""
import datetime
import importlib
import os
import subprocess
import sys
import time

import pytest

from tests.test_integration_flow import _create_event, _login, _unique, _user

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
IST = datetime.timezone(datetime.timedelta(hours=5, minutes=30))
SHOW = "import datetime, time; print('OFFSET', time.localtime().tm_gmtoff, datetime.datetime.now().strftime('%Y-%m-%d %H:%M'))"

pytestmark = pytest.mark.skipif(not hasattr(time, 'tzset'), reason='Windows keeps the computer\'s own clock')


def _started(code, zone, tmp_path):
    """What a new process on a server set to `zone` prints after `code`."""
    env = {**os.environ, 'TZ': zone, 'DATABASE_URL': f"sqlite:///{tmp_path / 'clock.db'}"}
    env.pop('TEST_DATABASE_URL', None)
    r = subprocess.run([sys.executable, '-c', f'{code}\n{SHOW}'], cwd=ROOT, env=env, capture_output=True, text=True, timeout=120)
    line = [x for x in r.stdout.splitlines() if x.startswith('OFFSET')]
    assert line, r.stderr[-800:]
    _, offset, day, clock = line[0].split()
    return int(offset), datetime.datetime.fromisoformat(f'{day} {clock}')


def _is_india_now(when):
    now = datetime.datetime.now(IST).replace(tzinfo=None)
    return abs((now - when).total_seconds()) < 180


@pytest.fixture
def utc_server():
    """This process as a server set to UTC, on which the app then starts."""
    before = os.environ['TZ']
    os.environ['TZ'] = 'UTC'
    time.tzset()
    assert time.localtime(0).tm_gmtoff == 0
    import india_clock
    importlib.reload(india_clock)
    yield
    os.environ['TZ'] = before
    time.tzset()


def test_the_app_and_the_worker_start_on_indias_time(tmp_path):
    for code, zone in (('import app', 'UTC'), ('import celery_app', 'America/New_York')):
        offset, clock = _started(code, zone, tmp_path)
        assert offset == 19800, (code, zone, offset)
        assert _is_india_now(clock), (code, zone, clock)


def test_it_needs_no_time_zone_files(tmp_path):
    offset, clock = _started("import os, india_clock\nos.environ['TZ'] = 'UTC'\nindia_clock.ZONE = 'No/Such_Place'\n"
                             "india_clock.keep_india_time()", 'UTC', tmp_path)
    assert offset == 19800 and _is_india_now(clock)


def test_a_volunteer_on_shift_may_scan_and_a_check_in_has_indias_time(utc_server, real_app):
    import services_volunteer
    flask_app, db = real_app
    now = datetime.datetime.now(IST).replace(tzinfo=None)
    window = {'start': (now - datetime.timedelta(hours=1)).isoformat(timespec='minutes'),
              'end': (now + datetime.timedelta(hours=1)).isoformat(timespec='minutes')}
    email = f"{_unique('vol')}@test.edu"
    event = {'staff': [{'email': email, 'source': 'volunteer_rota', 'shift_windows': [window]}]}
    assert services_volunteer.rota_entry(event, email), 'the sample volunteer is on the rota'
    assert services_volunteer.in_shift(event, email)

    owner = f"{_unique('spoc')}@test.edu"
    _user(db, owner, 'ClubSPOC')
    today = now.date().isoformat()
    spoc = _login(flask_app, owner, 'ClubSPOC')
    event_id = _create_event(spoc, db, _unique('Clock check'), today, team=False)
    ref = db.collection('registrations').document()
    ref.set({'event_id': event_id, 'lead_name': 'Asha', 'lead_email': f"{_unique('stu')}@test.edu", 'status': 'Confirmed',
             'payment_status': 'Free', 'members': []})
    try:
        r = spoc.post(f'/spoc/api/checkin/{event_id}/{ref.id}', json={'round': 1})
        assert r.status_code == 200, r.data[:300]
        kept = db.collection('registrations').document(ref.id).get().to_dict()['checkin_time']
        assert _is_india_now(datetime.datetime.fromisoformat(f'{datetime.datetime.now(IST).date()} {kept}'))
    finally:
        ref.delete()
        db.collection('events').document(event_id).delete()


def test_last_updated_is_in_words(real_app):
    flask_app, db = real_app
    student = f"{_unique('stu')}@test.edu"
    _user(db, student, 'Student')
    before = datetime.datetime.now(IST)
    page = _login(flask_app, student, 'Student').get('/participant/dashboard').get_data(as_text=True)
    shown = page.split('Last updated ')[1].split('<')[0].strip()
    around = [before + datetime.timedelta(minutes=m) for m in (0, 1, 2)]
    assert shown in [f"{d.day} {d.strftime('%b %Y, %H:%M')}" for d in around], shown
