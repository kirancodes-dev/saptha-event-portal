"""
tests/test_small_leftovers.py — faults left open from earlier work, closed
together (Dec 2026).

UPG-303: someone who came alone is called by name, never "Individual".
UPG-247: a cancelled seat from the waitlist no longer reads "Accepted".
UPG-390: a sort by unconfirmed members is offered only where members confirm.
UPG-458: an event's id typed without its dashes is the same event.
UPG-340: the certificate page looks at the viewer's own attendance.
UPG-430, UPG-428: an event's member settings hold without a saved form, and
the form's outline lists what a sports team is asked.
UPG-223: a USN or phone question added by hand is the lead's USN or phone.
UPG-401: two teams with one name are named before they confuse the fixtures.
UPG-406: a player who joins later gives a jersey number too.
UPG-575: a certificate goes on a LinkedIn profile in one tap.
UPG-580: the filtered list's download and WhatsApp message hold what the page
shows, with what to fix.
"""
import csv
import datetime
import io
import re
from urllib.parse import parse_qs, urlparse

import pytest

import services_export
import services_registration_filters as filters
import services_sports as sports
import services_team_members as team_members
from scripts.fill_lead_details import fill
from tests.test_certificate_delivery import _issue, mail, site  # noqa: F401
from tests.test_entry_selection import _flashes, gate  # noqa: F401
from tests.test_fixture_sheet_upload import _upload
from tests.test_integration_flow import _create_event, _login, _unique, _user
from tests.test_sports_team_details import SPORTS, sports_form, stored  # noqa: F401
from tests.test_sports_tournament import _t, cup  # noqa: F401
from tests.test_spoc_waitlist import _accept, _full_event, _join, _page, _regs_of, host  # noqa: F401
from tests.test_team_member_confirm import team  # noqa: F401
from tests.test_waitlist_standing import _card, _get, _student
from tests.tidy import no_events_left  # noqa: F401

pytestmark = pytest.mark.usefixtures('no_events_left')


def _said(client):
    text = _flashes(client)
    with client.session_transaction() as sess:
        sess.pop('_flashes', None)
    return text


# ── UPG-303: by name, not "Individual" ──────────────────────────────────────

def test_someone_who_came_alone_is_called_by_name(host):  # noqa: F811
    h = host
    event_id = _full_event(h)
    limits = h['db'].collection('events').document(event_id).get().to_dict().get('limits') or {}
    h['db'].collection('events').document(event_id).update({            # one by one, no teams
        'limits': dict(limits, team_min=1, team_max=1), 'is_team_event': False, 'min_team_size': 1, 'max_team_size': 1})
    lead = f"{_unique('alone')}@test.edu"
    h['app'].test_client().post(f'/forms/submit/{event_id}', data={
        'privacy_consent': 'yes', 'full_name': 'Wanda Wait', 'email': lead, 'phone': '9123456780', 'usn': '1SN22CS410'})
    [wl_id] = [d.id for d in h['db'].collection('waitlists').where('event_id', '==', event_id).stream()]
    entry = h['db'].collection('waitlists').document(wl_id).get().to_dict()
    assert (entry.get('reg_data') or {}).get('team_name') == 'Individual'          # what is stored stays

    html = _page(h['owner'], event_id)
    row = html[html.index(f'data-waitlist-entry="{wl_id}"'):]
    row = row[:row.index('</tr>')]
    assert 'Wanda Wait' in row and 'Individual' not in row
    # A search for "individual" finds nobody by it; their name still does
    found = h['owner'].get(f'/coordinator/registrations/{event_id}?wq=individual').get_data(as_text=True)
    assert f'data-waitlist-entry="{wl_id}"' not in found
    found = h['owner'].get(f'/coordinator/registrations/{event_id}?wq=wanda').get_data(as_text=True)
    assert f'data-waitlist-entry="{wl_id}"' in found

    _said(h['owner'])
    _accept(h['owner'], event_id, wl_id)
    said = _said(h['owner'])
    assert 'Wanda Wait is accepted and registered' in said and 'Individual' not in said
    [reg] = _regs_of(h, event_id, lead)
    html = _page(h['owner'], event_id)
    row = html[html.index(f'<tr data-reg="{reg["id"]}"'):] if f'<tr data-reg="{reg["id"]}"' in html else ''
    assert 'Individual' not in row[:row.find('</tr>')]
    h['cancel'](h['owner'], event_id, reg['id'])
    said = _said(h['owner'])
    assert 'Wanda Wait' in said and 'Individual' not in said


# ── UPG-247: a cancelled seat from the waitlist ─────────────────────────────

def test_a_cancelled_seat_from_the_waitlist_says_so(host):  # noqa: F811
    h = host
    event_id = _full_event(h)
    wl_id, lead, mate = _join(h, event_id, 'Came And Went')
    _accept(h['owner'], event_id, wl_id)
    client = _student(h, lead)
    mine = '/participant/my_events?tab=waitlisted'
    assert 'Accepted' in _get(client, mine)
    [reg] = _regs_of(h, event_id, lead)
    h['cancel'](h['owner'], event_id, reg['id'])
    for who in (client, _student(h, mate)):
        card = _card(_get(who, mine), 'ended')
        assert 'No longer registered' in card and 'was cancelled since' in card
        assert 'Accepted' not in card and 'See your registration' not in card


# ── UPG-390: no sort by what nobody is asked ────────────────────────────────

def test_the_unconfirmed_sort_is_offered_only_where_members_confirm():
    def sorts(confirm):
        return [v for v, _ in filters.choices(confirm, team_event=True, any_late=False)['sort']]
    assert 'waiting' in sorts(True) and 'waiting' not in sorts(False)
    assert {'most', 'fewest'} <= set(sorts(False))


# ── UPG-458: an id without its dashes ───────────────────────────────────────

def test_an_event_id_without_its_dashes_is_the_same_event(cup):  # noqa: F811
    from tests.test_live_match import _kabaddi_knockout, _tap
    d = cup
    event_id, _, m = _kabaddi_knockout(d)
    d['coord'].get(f"/tournament/{event_id}/match/{m['id']}/score")
    assert _tap(d['coord'], event_id, m['id'], op='phase', action='start')[0] == 200
    short = event_id.replace('-', '')
    assert len(short) == 32
    anon = d['app'].test_client()
    for page in ('/tournament/screen/{}/body', '/tournament/fixtures/{}'):
        full, typed = (anon.get(page.format(x)).get_data(as_text=True) for x in (event_id, short))
        assert f'/tournament/live/{event_id}/{m["id"]}' in full or 'LIVE' in full.upper()
        strip = lambda text: re.sub(r'(nonce|csrf[\w-]*)="[^"]*"|\d+:\d\d(:\d\d)?', '', text)   # noqa: E731
        assert ('data-live' in typed) == ('data-live' in full)
        assert strip(typed).upper().count('LIVE') == strip(full).upper().count('LIVE')
    # And it opens nothing its full form wouldn't
    other = f"{_unique('ospoc')}@test.edu"
    _user(d['db'], other, 'ClubSPOC')
    stranger = _login(d['app'], other, 'ClubSPOC')
    assert stranger.get(f'/coordinator/registrations/{short}').status_code == 403


# ── UPG-340: the viewer's own attendance ────────────────────────────────────

def test_the_certificate_page_looks_at_the_viewers_own_attendance(gate):  # noqa: F811
    g = gate
    event_id = g['event']()
    t = g['register'](event_id, 'Half Here')
    reg = g['reg'](t)
    members = [dict(m, attendance='Absent' if m.get('email') == t['mate'] else 'Present') for m in reg['members']]
    g['db'].collection('registrations').document(t['id']).update({'attendance': 'Present', 'members': members})
    g['db'].collection('events').document(event_id).update({'status': 'completed'})
    if not g['db'].collection('users').document(t['mate']).get().exists:
        _user(g['db'], t['mate'], 'Student', name='Mo Mate')
    from werkzeug.security import generate_password_hash
    from tests.test_integration_flow import PASSWORD
    g['db'].collection('users').document(t['mate']).update(
        {'password': generate_password_hash(PASSWORD), 'needs_password_reset': False})
    mate = _login(g['app'], t['mate'], 'Student')
    page = f"/participant/certificate/{t['id']}"
    refused = mate.get(page)
    assert refused.status_code == 302 and 'attend' in _said(mate).lower()
    assert t['client'].get(page).status_code == 200                                 # the lead came
    # Marked present themselves, they see their own name on it
    members = [dict(m, attendance='Present') for m in members]
    g['db'].collection('registrations').document(t['id']).update({'members': members})
    shown = mate.get(page)
    assert shown.status_code == 200 and 'Mo Mate' in shown.get_data(as_text=True)


# ── UPG-430, UPG-428: the form as it really is ──────────────────────────────

def test_an_event_without_a_saved_form_keeps_its_member_settings(team):  # noqa: F811
    t = team
    fields = {'jersey_name': 'required', 'usn': 'off', 'phone': 'required'}
    event_id = t['event'](**dict(SPORTS, form_member_fields=fields))
    for doc in t['db'].collection('event_forms').where('event_id', '==', event_id).stream():
        t['db'].collection('event_forms').document(doc.id).delete()
    t['db'].collection('event_forms').document(event_id).delete()
    from routes_forms import _get_form
    event = dict(t['db'].collection('events').document(event_id).get().to_dict(), id=event_id)
    assert not _get_form(event_id, event)                                           # nothing saved
    page = t['app'].test_client().get(f'/forms/register/{event_id}').get_data(as_text=True)
    assert 'name="lead_jersey_name"' in page and 'name="member_1_jersey_name"' in page
    assert 'name="member_1_phone"' in page and 'name="member_1_usn"' not in page


def test_the_outline_lists_what_a_sports_team_is_asked(team):  # noqa: F811
    t = team
    outline = t['owner'].get(f"/spoc/event/{t['event'](**SPORTS)}/setup").get_data(as_text=True)
    assert 'Team logo (asked of every sports team)' in outline
    assert 'Jersey number (required)' in outline and 'Date of birth (optional)' in outline
    plain = t['owner'].get(f"/spoc/event/{t['event']()}/setup").get_data(as_text=True)
    assert 'Team logo (asked' not in plain and 'Jersey number (required)' not in plain


# ── UPG-223: a USN or phone question added by hand ──────────────────────────

HAND_FORM = [
    {'id': 'full_name', 'type': 'text', 'label': 'Full Name', 'required': True},
    {'id': 'email', 'type': 'email', 'label': 'Email Address', 'required': True},
    {'id': 'f_par001', 'type': 'tel', 'label': "Parent's phone number"},
    {'id': 'f_usn001', 'type': 'text', 'label': 'USN'},
    {'id': 'f_mob001', 'type': 'tel', 'label': 'Phone Number'},
]


def _hand_form(db, event_id):
    db.collection('event_forms').document(event_id).set({'event_id': event_id, 'fields': HAND_FORM})
    db.collection('events').document(event_id).update({'form_chosen': True})        # built in the builder


def test_a_usn_or_phone_question_added_by_hand_is_the_leads(gate):  # noqa: F811
    g = gate
    event_id = g['event']()
    _hand_form(g['db'], event_id)
    lead = f"{_unique('lead')}@test.edu"
    resp = g['app'].test_client().post(f'/forms/submit/{event_id}', data={
        'privacy_consent': 'yes', 'full_name': 'Hana Hand', 'email': lead, 'team_name': 'By Hand',
        'f_par001': '9000000001', 'f_usn001': '1sn22cs777', 'f_mob001': '9123456789',
        'member_1_name': 'Mo Mate', 'member_1_email': f"{_unique('mate')}@test.edu", 'member_1_usn': '1SN22CS701'})
    assert resp.status_code == 302, resp.data[:300]
    [reg] = [d.to_dict() for d in g['db'].collection('registrations').where('event_id', '==', event_id).stream()
             if d.to_dict().get('lead_email') == lead]
    assert (reg['lead_usn'].upper(), reg['lead_phone']) == ('1SN22CS777', '9123456789')

    # Somebody else's number is never taken for theirs, and the portal's own questions aren't read as added ones
    own = services_export.own_details
    assert own([{'id': 'f1', 'type': 'tel', 'label': 'Emergency contact number'},
                {'id': 'f2', 'type': 'text', 'label': "Faculty mentor's phone"},
                {'id': 'member_1_usn', 'type': 'text', 'label': 'USN'}],
               {'f1': '9000000001', 'f2': '9000000002', 'member_1_usn': '1SN22CS1'}) == {'usn': '', 'phone': ''}


def test_the_builder_offers_usn_and_phone_as_ready_questions(gate):  # noqa: F811
    g = gate
    page = g['owner'].get(f"/forms/builder/{g['event']()}").get_data(as_text=True)
    assert 'data-ready="usn"' in page and 'data-ready="phone"' in page
    ready = page[page.index('const READY'):page.index('function addReady')]
    assert re.search(r'\busn:', ready) and re.search(r'\bphone:', ready)            # the ids the portal reads


def test_the_one_off_script_fills_what_is_empty_and_nothing_else(gate):  # noqa: F811
    g = gate
    event_id = g['event']()
    _hand_form(g['db'], event_id)

    def saved(**fields):
        reg_id = _unique('REG')
        g['db'].collection('registrations').document(reg_id).set(dict({
            'event_id': event_id, 'lead_name': 'Olda Entry', 'lead_email': f"{reg_id.lower()}@test.edu",
            'status': 'Confirmed', 'lead_usn': '', 'lead_phone': '',
            'form_answers': {'f_usn001': '1sn21cs001', 'f_mob001': '9111111111', 'f_par001': '9000000001'}}, **fields))
        return next(d.id for d in g['db'].collection('registrations').where('event_id', '==', event_id).stream()
                    if d.to_dict().get('lead_email') == f"{reg_id.lower()}@test.edu")

    def read(reg_id):
        return g['db'].collection('registrations').document(reg_id).get().to_dict()
    empty, kept, none = saved(), saved(lead_usn='1SN21CS999', lead_phone='9222222222'), saved(form_answers={})
    mine = lambda rows: [r for r in rows if r[0] in (empty, kept, none)]            # noqa: E731
    before = {i: read(i) for i in (empty, kept, none)}
    assert mine(fill(g['db'])) == [(empty, {'lead_usn': '1SN21CS001', 'lead_phone': '9111111111'})]
    assert {i: read(i) for i in before} == before                                   # shown, not saved
    assert len(mine(fill(g['db'], save=True))) == 1
    after = read(empty)
    assert (after['lead_usn'], after['lead_phone']) == ('1SN21CS001', '9111111111')
    ignore = ('lead_usn', 'lead_phone', 'leadUsn', 'leadPhone', 'updated_at', 'updatedAt')
    assert {k: v for k, v in after.items() if k not in ignore} == \
        {k: v for k, v in before[empty].items() if k not in ignore}
    assert read(kept) == before[kept] and read(none) == before[none]
    assert mine(fill(g['db'], save=True)) == []                                     # again: nothing more


# ── UPG-401: two teams, one name ────────────────────────────────────────────

def _twins(d):
    event_id, _ids = d['event'](['Saptha Raiders', 'saptha  raiders', 'Vajra'])
    page = d['owner'].get(f'/tournament/{event_id}').get_data(as_text=True)
    return event_id, page


def test_teams_that_share_a_name_are_pointed_out(cup):  # noqa: F811
    d = cup
    event_id, page = _twins(d)
    warned = page[page.index('data-same-names'):]
    assert 'Saptha Raiders' in warned[:warned.index('</div>')] and 'Vajra' not in warned[:warned.index('</div>')]
    d['owner'].post(f'/tournament/{event_id}/generate', data={'format': 'league'})
    assert 'data-same-names' in d['owner'].get(f'/tournament/{event_id}').get_data(as_text=True)
    other, _ = d['event'](['Garuda', 'Vajra', 'Neuro'])
    assert 'data-same-names' not in d['owner'].get(f'/tournament/{other}').get_data(as_text=True)


def test_a_sheet_never_guesses_between_two_teams_of_one_name(cup):  # noqa: F811
    d = cup
    event_id, _ = _twins(d)
    d['owner'].post(f'/tournament/{event_id}/generate', data={'format': 'league'})
    t = _t(d, event_id)
    names = {x['id']: x['name'] for x in t['teams']}
    sides = {m['id']: (m['home'], m['away']) for m in t['matches']}
    assert len(sides) == 3

    # The exported sheet, uploaded as it is, changes no team
    sheet = d['owner'].get(f'/tournament/{event_id}/schedule.csv')
    assert sheet.status_code == 200
    said = _upload(d['owner'], event_id, sheet.data, 'schedule.csv')
    assert {m['id']: (m['home'], m['away']) for m in _t(d, event_id)['matches']} == sides, said

    # Naming one of them somewhere else is refused, with what to do
    vajra = next(i for i, n in names.items() if n == 'Vajra')
    m = next(m for m in t['matches'] if vajra in (m['home'], m['away']))
    side = 'home' if m['home'] == vajra else 'away'
    rows = [{'Match': sports.match_no(m), 'Team 1' if side == 'home' else 'Team 2': 'Saptha Raiders'}]
    with pytest.raises(sports.TournamentError) as refused:
        sports.apply_schedule(t, rows)
    assert 'two teams are called "Saptha Raiders"; rename one' in str(refused.value)


# ── UPG-406: a player who joins later ───────────────────────────────────────

def _sports_team(t, **fields):
    event_id = t['event'](**dict(SPORTS, **fields))
    lead, reg_id = t['register'](event_id, t['mates'](1), extra=dict(
        sports_form(1), lead_jersey_name='LENA', member_1_jersey_name='MATE'))
    return event_id, lead, reg_id


def _joiner(t):
    email = f"{_unique('joiner')}@test.edu"
    _user(t['db'], email, 'Student', name='Jo Joiner')
    return email, _login(t['app'], email, 'Student')


def test_a_player_who_joins_with_the_code_gives_a_jersey_number(team, stored):  # noqa: F811
    t = team
    _event_id, _lead, reg_id = _sports_team(t, form_member_fields={'jersey_name': 'required'})
    code = t['reg'](reg_id)['team_code']
    email, client = _joiner(t)
    asked = client.post('/teams/join', data={'join_code': code})
    page = asked.get_data(as_text=True)
    assert asked.status_code == 200 and 'data-join-player' in page and 'Byte Force' in page
    assert 'name="jersey"' in page and 'name="jersey_name"' in page and 'name="dob"' in page
    assert not any(m.get('email') == email for m in t['reg'](reg_id)['members'])    # not in yet

    wrong = client.post('/teams/join', data={'join_code': code, 'player': '1', 'jersey': '1000', 'jersey_name': 'JO'})
    assert wrong.status_code == 400 and 'A jersey number is a whole number from 0 to 999.' in wrong.get_data(as_text=True)
    assert 'value="JO"' in wrong.get_data(as_text=True)                             # what they typed is kept
    assert client.post('/teams/join', data={'join_code': code, 'player': '1', 'jersey': '9'}).status_code == 400

    done = client.post('/teams/join', data={'join_code': code, 'player': '1', 'jersey': '07', 'jersey_name': 'JO',
                                            'dob': '2004-05-06'})
    assert done.status_code == 302
    m = t['member'](reg_id, email)
    assert (m['jersey'], m['jersey_name'], m['dob']) == ('7', 'JO', '2004-05-06')
    # A wrong code asks nothing
    assert 'data-join-player' not in client.post('/teams/join', data={'join_code': 'NOPE99'},
                                                 follow_redirects=True).get_data(as_text=True)


def test_a_player_the_lead_adds_gives_a_jersey_number(team, stored):  # noqa: F811
    t = team
    _event_id, lead, reg_id = _sports_team(t)
    client = t['lead_client'](lead)
    page = client.get(f'/teams/{reg_id}').get_data(as_text=True)
    assert 'id="am-jersey"' in page and 'name="jersey"' in page
    new = {'name': 'Nia New', 'email': f"{_unique('nia')}@test.edu", 'usn': '1SN22CS888', 'phone': '9876500000'}
    said = client.post(f'/teams/{reg_id}/members/add', data=new, follow_redirects=True).get_data(as_text=True)
    assert 'Jersey number' in said and len(t['reg'](reg_id)['members']) == 2        # refused without one
    # A number a teammate has is allowed: two players may share one (UPG-460)
    client.post(f'/teams/{reg_id}/members/add', data=dict(new, jersey='7'))
    assert t['member'](reg_id, new['email'])['jersey'] == '7'


def test_other_events_ask_a_new_member_nothing_more(team):  # noqa: F811
    t = team
    event_id = t['event']()
    _lead, reg_id = t['register'](event_id, t['mates'](1))
    assert team_members.player_questions(t['db'].collection('events').document(event_id).get().to_dict()) == []
    email, client = _joiner(t)
    assert client.post('/teams/join', data={'join_code': t['reg'](reg_id)['team_code']}).status_code == 302
    assert 'jersey' not in t['member'](reg_id, email)


# ── UPG-575: on a LinkedIn profile ──────────────────────────────────────────

def test_a_certificate_goes_on_a_linkedin_profile_in_one_tap(site):  # noqa: F811
    import certificate_pdf
    import services_certificates as certs
    d = site
    event_id = d['event']()
    asha = d['person'](event_id, 'Asha Rao')
    _issue(d, event_id)
    [cert] = [c for c in certs.for_event(event_id) if c['email'] == asha]
    client = _login(d['app'], asha, 'Student')
    page = client.get('/certificates/mine').get_data(as_text=True)
    href = re.search(r'<a href="([^"]+)"[^>]*data-linkedin-add', page).group(1).replace('&amp;', '&')
    link, given = urlparse(href), {k: v[0] for k, v in parse_qs(urlparse(href).query).items()}
    assert (link.scheme, link.netloc, link.path) == ('https', 'www.linkedin.com', '/profile/add')
    title = d['db'].collection('events').document(event_id).get().to_dict()['title']
    now = datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=5, minutes=30)))
    assert given['startTask'] == 'CERTIFICATION_NAME' and title in given['name']
    assert given['organizationName'] == certificate_pdf.branding()['name']
    assert (given['issueYear'], given['issueMonth']) == (str(now.year), str(now.month))
    assert given['certId'] == cert['number'] and urlparse(given['certUrl']).path == f"/verify/{cert['number']}"
    assert asha not in href                                                         # no address goes to LinkedIn
    public = d['app'].test_client().get(f"/verify/{cert['number']}")                   # anyone may check it, only its holder adds it
    assert public.status_code == 200 and 'data-linkedin-add' not in public.get_data(as_text=True)

    d['owner'].post(f'/certificates/events/{event_id}/revoke', data={'number': cert['number'], 'reason': 'Issued by mistake'})
    assert certs.for_event(event_id)[0]['status'] == 'revoked'
    assert 'data-linkedin-add' not in client.get('/certificates/mine').get_data(as_text=True)


# ── UPG-580: the filtered list, downloaded and sent on WhatsApp ─────────────

@pytest.fixture()
def listed(real_app):
    """A team event of 2 to 4 with one full team, two short ones and their SPOC."""
    flask_app, db = real_app
    spoc = f"{_unique('listspoc')}@test.edu"
    _user(db, spoc, 'ClubSPOC')
    client = _login(flask_app, spoc, 'ClubSPOC')
    day = (datetime.date.today() + datetime.timedelta(days=20)).isoformat()
    event_id = _create_event(client, db, _unique('Listed Teams'), day)
    for team_name, phone, others in (('Whole Team', '9800000001', [{'name': 'Mina', 'email': 'mina@test.edu'}]),
                                     ('Short Falcons', '9800000002', []), ('Short Eagles', '9800000003', [])):
        name, email = f'Lead of {team_name}', f"{_unique('listlead')}@test.edu"
        db.collection('registrations').add({
            'event_id': event_id, 'team_name': team_name, 'lead_name': name, 'lead_phone': phone, 'lead_email': email,
            'members': [{'name': name, 'email': email}] + others, 'status': 'confirmed'})
    return {'app': flask_app, 'db': db, 'spoc': client, 'event': event_id}


def test_the_filtered_download_holds_the_teams_shown_and_what_to_fix(listed):  # noqa: F811
    url = f"/coordinator/registrations/{listed['event']}/export_filtered"

    def teams(query):
        got = listed['spoc'].get(url + query)
        assert got.status_code == 200 and got.mimetype == 'text/csv'
        rows = [r for r in csv.reader(io.StringIO(got.get_data(as_text=True).lstrip('\ufeff'))) if any(r)]
        return rows[0], [dict(zip(rows[0], r)) for r in rows[1:]]

    columns, everyone = teams('')
    assert {r['Team'] for r in everyone} == {'Whole Team', 'Short Falcons', 'Short Eagles'}
    _, short = teams('?size=below_min')
    assert {r['Team'] for r in short} == {'Short Falcons', 'Short Eagles'}
    assert {r['What to fix'] for r in short} == {'team has 1 of at least 2'}
    _, one = teams('?size=below_min&q=Eagles')
    assert [r['Team'] for r in one] == ['Short Eagles']
    # every column of the full file is there, and the one that says what to fix
    full, _ = services_export.registration_table(listed['db'], listed['event'])
    assert set(full) <= set(columns) and 'What to fix' in columns and 'What to fix' not in full

    for role in ('Judge', 'Student', 'ClubSPOC'):      # a judge, a student, another event's SPOC
        email = f"{_unique('nolist')}@test.edu"
        _user(listed['db'], email, role)
        refused = _login(listed['app'], email, role).get(url)
        assert refused.status_code in (302, 403) and 'Short Falcons' not in refused.get_data(as_text=True), role


def test_the_whatsapp_message_lists_each_team_and_is_cut_to_fit(listed):  # noqa: F811
    page = listed['spoc'].get(f"/coordinator/registrations/{listed['event']}?size=below_min").get_data(as_text=True)
    [link] = {h.replace('&amp;', '&') for h in re.findall(r'href="(https://wa\.me/[^"]+)"', page) if 'Short' in h}
    text = parse_qs(urlparse(link).query)['text'][0]
    for team_name, phone in (('Short Falcons', '9800000002'), ('Short Eagles', '9800000003')):
        assert f'{team_name} – Lead of {team_name} ({phone})\n   • team has 1 of at least 2' in text
    assert 'Whole Team' not in text and text.startswith('*Listed Teams') and '(2)' in text.split('\n')[0]

    event = dict(listed['db'].collection('events').document(listed['event']).get().to_dict(), id=listed['event'])
    many = [{'team_name': f'Team {n:03}', 'lead_name': f'Lead {n:03}', 'lead_phone': '9800000009', 'status': 'confirmed'}
            for n in range(1, 101)]
    text = filters.whatsapp_text(many, event, {'size': 'below_min'}, '', False)
    named = len(re.findall(r'^\d+\. Team', text, re.M))
    assert len(text) <= 1800 and 0 < named < 100
    assert text.split('\n')[-1].startswith(f'…and {100 - named} more')
