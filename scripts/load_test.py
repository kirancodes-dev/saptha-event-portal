"""
scripts/load_test.py — event-day peaks on one app process (UPG-523).

    python scripts/load_test.py                       # the default sizes
    python scripts/load_test.py --people 600 --at-once 100

Runs the real app on a throwaway SQLite database behind a real HTTP server
(werkzeug, threaded) and sends four bursts at it, many at the same moment:

  1. registering: new people open the form and submit it;
  2. QR check-in: scanners check in confirmed tickets;
  3. hackathon submissions: team leads submit their projects;
  4. peak pages: the event page, dashboards and the organiser's lists.

For every request it records the time and how many database reads and writes
the request made. Reads per request matter most on Firestore, where each one is
a round trip: a page that reads once per registration slows down as the event
grows. Nothing leaves the machine: email and WhatsApp are counted, not sent.

The rate limits (a campus behind one Wi-Fi address) are turned off for the
bursts, because every request here comes from 127.0.0.1; the report says what
they would allow. This is one process; production runs several (gunicorn.conf.py).
"""
import argparse
import os
import statistics
import sys
import tempfile
import threading
import time
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

_tmp = tempfile.mkdtemp(prefix='saptha-load-')
os.environ.update({
    'TZ': 'Asia/Kolkata', 'FLASK_ENV': 'development', 'FORCE_HTTPS': 'false',
    'DATABASE_URL': f"sqlite:///{os.path.join(_tmp, 'load.db')}", 'DATABASE_TYPE': 'postgres',
    'SECRET_KEY': 'load-test-secret-key-0123456789abcdef', 'MASTER_SECRET_KEY': 'load-test-master',
    'CELERY_BROKER_URL': 'memory://', 'CELERY_RESULT_BACKEND': 'cache+memory://',
    'PRIVATE_STORAGE_DIR': os.path.join(_tmp, 'private'), 'LOG_LEVEL': 'warning',
})
for _name in ('MAIL_USER', 'MAIL_PASS', 'MAIL_PASSWORD', 'BREVO_API_KEY', 'RESEND_API_KEY',
              'TWILIO_ACCOUNT_SID', 'TWILIO_AUTH_TOKEN', 'GEMINI_API_KEY', 'GOOGLE_API_KEY',
              'RAZORPAY_KEY_ID', 'RAZORPAY_KEY_SECRET', 'SENTRY_DSN', 'REDIS_URL',
              'FIREBASE_CREDENTIALS', 'GOOGLE_APPLICATION_CREDENTIALS', 'STORAGE_TYPE'):
    os.environ[_name] = ''
time.tzset()

import logging  # noqa: E402
logging.disable(logging.WARNING)

import requests  # noqa: E402
from werkzeug.security import generate_password_hash  # noqa: E402
from werkzeug.serving import make_server  # noqa: E402

import app as app_module  # noqa: E402
import db_adapter  # noqa: E402
import utils_email  # noqa: E402

PASSWORD = 'Str0ng!Pass#1'
flask_app, db = app_module.app, app_module.db
flask_app.config.update(WTF_CSRF_ENABLED=False)
from extensions import limiter  # noqa: E402
limiter.enabled = False
MAIL = []
utils_email._send = lambda to, subject, html, *a, **k: MAIL.append(to) or True
try:
    import utils_whatsapp
    utils_whatsapp.send_whatsapp = lambda *a, **k: True
except Exception:
    pass

# ── Count database calls per request ──────────────────────────────────────
_local = threading.local()


def _counted(cls, name, kind):
    original = getattr(cls, name)

    def wrapper(self, *a, **k):
        if getattr(_local, 'on', False):
            setattr(_local, kind, getattr(_local, kind, 0) + 1)
        return original(self, *a, **k)
    setattr(cls, name, wrapper)


for _cls, _name, _kind in ((db_adapter.SQLDocumentReference, 'get', 'reads'),
                           (db_adapter.SQLQuery, 'stream', 'reads'),
                           (db_adapter.SQLCollectionReference, 'stream', 'reads'),
                           (db_adapter.SQLDocumentReference, 'set', 'writes'),
                           (db_adapter.SQLDocumentReference, 'update', 'writes'),
                           (db_adapter.SQLDocumentReference, 'delete', 'writes')):
    if hasattr(_cls, _name):
        _counted(_cls, _name, _kind)

SERVER_SIDE = defaultdict(list)   # route -> [(reads, writes)]


@flask_app.before_request
def _count_start():
    _local.on, _local.reads, _local.writes, _local.t = True, 0, 0, time.perf_counter()


@flask_app.after_request
def _count_end(resp):
    from flask import request
    rule = request.url_rule.rule if request.url_rule else request.path
    SERVER_SIDE[f"{request.method} {rule}"].append((getattr(_local, 'reads', 0), getattr(_local, 'writes', 0),
                                                    (time.perf_counter() - getattr(_local, 't', time.perf_counter())) * 1000))
    _local.on = False
    return resp


# ── Setup ─────────────────────────────────────────────────────────────────
def _user(email, role, name='Load User'):
    db.collection('users').document(email).set({
        'name': name, 'role': role, 'category': 'Technical', 'is_active': True,
        'password': generate_password_hash(PASSWORD, method='pbkdf2:sha256:1000')})


def _session(base, email, role):
    s = requests.Session()
    data = {'role': role, 'email': email, 'password': PASSWORD}
    r = s.post(f'{base}/login', data=data, allow_redirects=False)
    assert r.status_code == 302 and r.headers['Location'] != '/login', f'login failed for {email}'
    return s


def _event(spoc, base, title, team, max_people, kind=''):
    import datetime
    today = datetime.date.today().isoformat()
    r = spoc.post(f'{base}/spoc/create_event', data={
        'title': title, 'category': 'Technical', 'description': 'desc', 'rules': 'rules',
        'date': today, 'time': '10:00', 'reg_deadline': today, 'venue': 'Hall A',
        'participation_type': 'Team' if team else 'Individual',
        'team_min': '1', 'team_max': '4' if team else '1',
        'max_participants': str(max_people), 'reg_fee': '0', 'visibility': 'public'}, allow_redirects=False)
    assert r.status_code == 302, r.text[:300]
    [doc] = list(db.collection('events').where('title', '==', title).stream())
    db.collection('events').document(doc.id).update({'status': 'active', **({'event_type': kind} if kind else {})})
    return doc.id


def _confirmed(event_id, n, prefix):
    out = []
    for i in range(n):
        lead = f'{prefix}{i}@load.test'
        _user(lead, 'Student', name=f'{prefix} {i}')
        reg_id = f'REG-{prefix}-{i:05d}'
        db.collection('registrations').document(reg_id).set({
            'event_id': event_id, 'lead_email': lead, 'lead_name': f'{prefix} {i}', 'lead_phone': '9876543210',
            'team_name': f'{prefix} team {i}', 'status': 'Confirmed', 'payment_status': 'Free',
            'attendance': 'Pending', 'current_round': 1, 'is_eliminated': False, 'members': []})
        out.append((lead, reg_id))
    return out


# ── Bursts ────────────────────────────────────────────────────────────────
def _burst(name, jobs, at_once):
    """Run every job (a callable returning a requests.Response) with `at_once` in flight."""
    times, codes = [], defaultdict(int)

    def one(job):
        t = time.perf_counter()
        try:
            code = job().status_code
        except Exception as exc:   # a dropped connection counts as a failure
            code = type(exc).__name__
        times.append(time.perf_counter() - t)
        codes[code] += 1

    start = time.perf_counter()
    with ThreadPoolExecutor(max_workers=at_once) as pool:
        list(pool.map(one, jobs))
    wall = time.perf_counter() - start
    times.sort()
    pct = (lambda p: times[min(len(times) - 1, int(p * len(times)))] * 1000)
    return {'burst': name, 'requests': len(times), 'at_once': at_once, 'seconds': round(wall, 2),
            'per_second': round(len(times) / wall, 1), 'p50_ms': round(pct(0.5)), 'p95_ms': round(pct(0.95)),
            'max_ms': round(times[-1] * 1000), 'mean_ms': round(statistics.mean(times) * 1000),
            'codes': dict(codes)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--people', type=int, default=300, help='registrations, tickets and teams per burst')
    ap.add_argument('--at-once', type=int, default=50, help='requests in flight at the same moment')
    ap.add_argument('--slots', type=int, default=4,
                    help='requests the app works on at once; 4 = gunicorn.conf.py (2 workers x 2 threads)')
    args = ap.parse_args()

    slots = threading.BoundedSemaphore(args.slots)

    def limited(environ, start_response):   # the rest wait, as in gunicorn's queue
        with slots:
            return list(flask_app(environ, start_response))

    server = make_server('127.0.0.1', 0, limited, threaded=True)
    base = f'http://127.0.0.1:{server.server_port}'
    threading.Thread(target=server.serve_forever, daemon=True).start()

    spoc_email = 'spoc@load.test'
    _user(spoc_email, 'ClubSPOC', name='Load SPOC')
    spoc = _session(base, spoc_email, 'ClubSPOC')
    reg_event = _event(spoc, base, 'Load: registering', team=False, max_people=args.people * 2)
    gate_event = _event(spoc, base, 'Load: check-in', team=False, max_people=args.people * 2)
    hack_event = _event(spoc, base, 'Load: hackathon', team=True, max_people=args.people * 2, kind='hackathon')
    tickets = _confirmed(gate_event, args.people, 'gate')
    teams = _confirmed(hack_event, args.people, 'hack')

    # The hackathon's submission form, open now
    import datetime
    now = datetime.datetime.now()
    form = {'opens_at': (now - datetime.timedelta(hours=1)).strftime('%Y-%m-%dT%H:%M'),
            'closes_at': (now + datetime.timedelta(hours=5)).strftime('%Y-%m-%dT%H:%M'),
            'field_0_label': 'Project title', 'field_0_kind': 'text', 'field_0_required': 'on',
            'field_1_label': 'GitHub repository', 'field_1_kind': 'link', 'field_1_required': 'on'}
    assert spoc.post(f'{base}/spoc/hackathon/{hack_event}/form', data=form,
                     allow_redirects=False).status_code in (200, 302)
    import services_hackathon as hk
    ids = {f['label']: f['id'] for f in hk.form(db.collection('events').document(hack_event).get().to_dict())['fields']}
    print(f"Set up: 3 events, {args.people} tickets, {args.people} teams. Bursts of {args.at_once} people at once; "
          f"the app works on {args.slots} requests at a time.\n")

    results = []
    SERVER_SIDE.clear()

    # 1. Registering
    def register(i):
        def job():
            s = requests.Session()
            s.get(f'{base}/forms/register/{reg_event}')
            return s.post(f'{base}/forms/submit/{reg_event}', allow_redirects=False, data={
                'privacy_consent': 'yes', 'full_name': f'New Person {i}', 'email': f'new{i}@load.test',
                'phone': f'98{i:08d}', 'usn': f'1SN24CS{i:04d}'})
        return job
    results.append(_burst('Registering (form page + submit)', [register(i) for i in range(args.people)],
                          args.at_once))
    registered = len(list(db.collection('registrations').where('event_id', '==', reg_event).stream()))

    # 2. QR check-in: 10 scanners, every ticket once
    scanners = [_session(base, spoc_email, 'ClubSPOC') for _ in range(10)]

    def scan(i, reg_id):
        return lambda: scanners[i % 10].post(f'{base}/spoc/api/checkin/{gate_event}/{reg_id}', json={'round': 1})
    results.append(_burst('QR check-in (10 scanners)', [scan(i, r) for i, (_, r) in enumerate(tickets)],
                          min(args.at_once, 10)))
    present = sum(1 for d in db.collection('registrations').where('event_id', '==', gate_event).stream()
                  if d.to_dict().get('attendance') == 'Present')

    # 3. Hackathon submissions
    leads = [_session(base, lead, 'Student') for lead, _ in teams]

    def submit(i):
        return lambda: leads[i].post(f'{base}/hackathon/{hack_event}/submit', allow_redirects=False, data={
            f"f_{ids['Project title']}": f'Project {i}', f"f_{ids['GitHub repository']}": f'https://github.com/t/p{i}'})
    results.append(_burst('Hackathon submissions', [submit(i) for i in range(len(leads))], args.at_once))
    submitted = len({d.to_dict().get('registration_id') for d in db.collection('project_submissions').stream()
                     if str(d.to_dict().get('event_id')) == str(hack_event)})

    # 4. Peak pages while the event runs
    pages = ([lambda: requests.get(f'{base}/events', timeout=120)] * 50
             + [lambda: requests.get(f'{base}/event/{gate_event}', timeout=120)] * 50
             + [lambda i=i: leads[i % len(leads)].get(f'{base}/participant/dashboard') for i in range(50)]
             + [lambda i=i: leads[i % len(leads)].get(f'{base}/hackathon/{hack_event}') for i in range(50)]
             + [lambda: spoc.get(f'{base}/coordinator/registrations/{gate_event}')] * 10
             + [lambda: spoc.get(f'{base}/spoc/dashboard')] * 10)
    results.append(_burst('Peak pages (event, dashboards, lists)', pages, args.at_once))

    # One request at a time: how long each page takes with nobody else waiting
    solo = {}
    for label, fn in (('Event page', lambda: requests.get(f'{base}/event/{gate_event}', timeout=120)),
                      ('Events list', lambda: requests.get(f'{base}/events', timeout=120)),
                      ('Student dashboard', lambda: leads[0].get(f'{base}/participant/dashboard')),
                      ('Hackathon portal', lambda: leads[0].get(f'{base}/hackathon/{hack_event}')),
                      ('Organiser dashboard', lambda: spoc.get(f'{base}/spoc/dashboard')),
                      (f'Registrations list ({args.people} teams)', lambda: spoc.get(f'{base}/coordinator/registrations/{gate_event}')),
                      ('Scanner check-in', lambda: scanners[0].post(f'{base}/spoc/api/checkin/{gate_event}/{tickets[0][1]}',
                                                                    json={'round': 1}))):
        ts = []
        for _ in range(5):
            t = time.perf_counter()
            fn()
            ts.append((time.perf_counter() - t) * 1000)
        solo[label] = round(statistics.median(ts))

    for r in results:
        print(f"{r['burst']}: {r['requests']} requests, {r['at_once']} at once, {r['per_second']}/s, "
              f"p50 {r['p50_ms']} ms, p95 {r['p95_ms']} ms, max {r['max_ms']} ms, answers {r['codes']}")
    print("\nOne request at a time (median of 5): " + ", ".join(f"{k} {v} ms" for k, v in solo.items()))
    print(f"\nRegistered {registered} of {args.people}; checked in {present} of {len(tickets)}; "
          f"submissions saved {submitted} of {len(leads)}; emails {len(MAIL)}.")

    print("\nPer page, slowest first (time inside the app, while the burst ran; database reads and writes):")
    rows = []
    for route, calls in SERVER_SIDE.items():
        reads, writes, ms = [c[0] for c in calls], [c[1] for c in calls], sorted(c[2] for c in calls)
        rows.append((statistics.median(ms), route, len(calls), round(statistics.mean(reads), 1), max(reads),
                     round(statistics.mean(writes), 1)))
    for med, route, n, mean_r, max_r, mean_w in sorted(rows, reverse=True)[:15]:
        print(f"  {route}: {n} calls, median {round(med)} ms, reads {mean_r} (max {max_r}), writes {mean_w}")
    server.shutdown()


if __name__ == '__main__':
    main()
