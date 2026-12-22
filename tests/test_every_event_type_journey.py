"""
tests/test_every_event_type_journey.py — every kind of event the wizard offers,
end to end with the menu, approvals and budgets (the "ready for all events"
check, UPG-514).

For each type in services_event_types.TYPES:
1. The SPOC creates it in the wizard, it goes through a one-step approval
   chain, the approver approves it, and the SPOC opens registration.
2. The organiser's review page links its tools (budget, volunteers, photos,
   accommodation) and each one opens for the organiser and not for another SPOC.
3. The budget records a planned line and an expense with a bill.
4. A student finds it from the menu's Events page, opens it, and registers
   (types open to students); a fest is published with no registration of its own.
5. An individual event never asks for a team or squad (athletics used to ask a
   runner for a captain, squad size and roster).
"""
import html
import io
import re

import pytest

import services_approval
from services_event_types import TYPES
from tests.test_event_creation import _event_id, _form, spoc  # noqa: F401  (fixture)
from tests.test_integration_flow import _login, _unique, _user

PDF = b'%PDF-1.4\n%%EOF\n'


def _logo():
    from PIL import Image
    out = io.BytesIO()
    Image.new('RGB', (256, 256), (0, 24, 94)).save(out, 'PNG')
    return out.getvalue()


@pytest.fixture
def world(real_app, spoc, tmp_path, monkeypatch):  # noqa: F811
    flask_app, db = real_app
    monkeypatch.setenv('PRIVATE_STORAGE_DIR', str(tmp_path / 'private'))
    hod = f"{_unique('hod')}@test.edu"
    other = f"{_unique('ospoc')}@test.edu"
    student = f"{_unique('stu')}@test.edu"
    _user(db, hod, 'EventCoordinator')
    _user(db, other, 'ClubSPOC')
    _user(db, student, 'Student', name='Asha Rao')
    db.collection('users').document(student).update({'phone': '9876543210', 'usn': '1SN22CS101'})
    services_approval.save_chain(db, [{'name': 'Head of department', 'approvers': hod}])
    yield {'app': flask_app, 'db': db, 'spoc': spoc['client'], 'hod': _login(flask_app, hod, 'EventCoordinator'),
           'other': _login(flask_app, other, 'ClubSPOC'), 'student': _login(flask_app, student, 'Student'),
           'student_email': student}
    services_approval.save_chain(db, [])     # the test database is shared


def _status(db, eid):
    return (db.collection('events').document(eid).get().to_dict() or {}).get('status')


def _filled(page, email):
    """Answer every question the registration form asks, as a student would."""
    data = {'privacy_consent': 'yes'}
    for tag in re.findall(r'<input\b[^>]*>', page):
        name = re.search(r'name="([^"]+)"', tag)
        kind = (re.search(r'type="([^"]+)"', tag) or [None, 'text'])[1]
        if not name or kind in ('hidden', 'submit') or name[1] in data:
            continue
        name = name[1]
        if kind == 'file':                      # a sports team uploads its logo (UPG-405)
            if re.search(r'\brequired\b', tag):
                data[name] = (io.BytesIO(_logo()), 'logo.png')
            continue
        if kind == 'checkbox':
            if re.search(r'\brequired\b', tag):
                data[name] = (re.search(r'value="([^"]*)"', tag) or [None, 'yes'])[1]
            continue
        if kind == 'radio':
            data.setdefault(name, (re.search(r'value="([^"]*)"', tag) or [None, 'yes'])[1])
            continue
        if name == 'email':
            data[name] = email
        elif kind == 'email':
            data[name] = f"{_unique('mate')}@test.edu"
        elif kind == 'tel' or 'phone' in name or 'contact' in name:
            data[name] = '9876543210'
        elif kind == 'number':
            data[name] = '2'
        elif kind == 'url':
            data[name] = 'https://example.com/asha'
        elif kind == 'date':                    # a player's date of birth, never in the future
            data[name] = '2005-06-15' if 'dob' in name else '2030-01-01'
        elif name.endswith('usn'):
            data[name] = f"1SN22CS{len(data):03d}"
        else:
            data[name] = 'Asha Rao' if name == 'full_name' else 'An answer'
    for name, body in re.findall(r'<select\b[^>]*name="([^"]+)"[^>]*>(.*?)</select>', page, re.S):
        options = [v for v in re.findall(r'<option[^>]*value="([^"]*)"', body) if v]
        options = options or [o.strip() for o in re.findall(r'<option[^>]*>([^<]+)</option>', body) if o.strip()]
        if options:
            data[name] = html.unescape(options[0])
    for name in re.findall(r'<textarea\b[^>]*name="([^"]+)"', page):
        data[name] = 'An answer'
    return data


def _for_students(spec):
    return 'student' in (spec.get('audience') or ['student'])


@pytest.mark.parametrize('key', sorted(TYPES))
def test_every_event_type_runs_end_to_end(world, key):
    w, spec = world, TYPES[key]
    title = _unique(spec['name'])
    eid = _event_id(w['spoc'].post('/spoc/create_event', data=_form(key, title)))

    # 1. approval chain, then registration opens
    w['spoc'].post(f'/spoc/event/{eid}/publish')
    assert _status(w['db'], eid) == 'pending_approval', key
    assert eid in w['hod'].get('/approvals').get_data(as_text=True)
    w['hod'].post(f'/approvals/{eid}/approve')
    assert _status(w['db'], eid) == 'published', key
    if not spec['fest']:
        w['spoc'].post(f'/spoc/event/{eid}/publish')
        assert _status(w['db'], eid) == 'registration_open', key

    # 2. the organiser's tools, for the organiser only
    review = w['spoc'].get(f'/spoc/event/{eid}/review')
    assert review.status_code == 200
    page = review.get_data(as_text=True)
    tools = [f'/budgets/{eid}', f'/spoc/event/{eid}/volunteers', f'/event/{eid}/gallery/manage',
             f'/spoc/event/{eid}/stay']
    for url in tools:
        assert f'href="{url}"' in page, (key, url)
        assert w['spoc'].get(url).status_code == 200, (key, url)
        assert w['other'].get(url).status_code == 403, (key, url)

    # 3. budget with a bill
    w['spoc'].post(f'/budgets/{eid}/add', data={'kind': 'budget', 'category': 'Venue', 'amount': '2000'})
    w['spoc'].post(f'/budgets/{eid}/add', data={'kind': 'expense', 'category': 'Venue', 'amount': '1500',
                                                'bill_file': (io.BytesIO(PDF), 'venue.pdf')})
    import services_budget
    s = services_budget.summary(w['db'], eid)
    assert (s['budget'], s['actual'], s['missing_bills']) == (2000, 1500, 0), key

    # 4. a student finds it and, where it's for students, registers
    assert '/events' in w['student'].get('/participant/dashboard').get_data(as_text=True)
    if spec['fest'] or not _for_students(spec):
        assert w['student'].get(f'/event/{eid}').status_code in (200, 302, 403, 404)
        return
    listing = w['student'].get('/events').get_data(as_text=True)
    assert html.escape(title) in listing, key
    assert w['student'].get(f'/event/{eid}').status_code == 200, key
    form = w['student'].get(f'/forms/register/{eid}')
    assert form.status_code == 200, key
    w['student'].post(f'/forms/submit/{eid}', data=_filled(form.get_data(as_text=True), w['student_email']))
    regs = [d.to_dict() for d in w['db'].collection('registrations').where('event_id', '==', eid).stream()]
    assert [r.get('lead_email') for r in regs] == [w['student_email']], key


def test_an_individual_event_never_asks_for_a_team_or_squad():
    from services_event_types import TEAM_ONLY_FIELDS, apply_preset, suggested_questions
    solo = [k for k, spec in TYPES.items() if spec.get('participation') == 'Individual' and spec.get('preset')]
    assert 'athletics' in solo and 'coding_contest' in solo
    for key in solo:
        asked = {f['id'] for f in apply_preset({}, TYPES[key])} | {q['id'] for q in suggested_questions(TYPES[key])}
        assert not asked & TEAM_ONLY_FIELDS, key
    # a team sport still asks for its squad
    assert 'player_roster_names' in {q['id'] for q in suggested_questions(TYPES['sports_tournament'])}
