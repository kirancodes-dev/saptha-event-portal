"""
tests/test_event_details_kept_on_save.py — UPG-682: saving the Edit form of the
coordinator's or the admin's dashboard changes what the person edited and
nothing else. Each test posts the form as the page shows it, like a browser.
"""
from html.parser import HTMLParser

import pytest
from werkzeug.datastructures import MultiDict

from tests.test_integration_flow import _create_event, _login, _unique, _user

LONG = 'Bring a laptop, a charger and your college card. ' * 8
PRIZES = {'1st': '5000', '2nd': '3000', '3rd': 'Trophy'}
KEPT = ('title', 'date', 'deadline', 'venue', 'overview', 'description', 'rules', 'prizes', 'judging_criteria',
        'media_urls', 'banner_url', 'entry_fee', 'is_team_event')


class _Form(HTMLParser):
    """The fields of the form that posts to `action`, as a browser sends them."""

    def __init__(self, action):
        super().__init__()
        self.action, self.inside, self.sent, self.box, self.required = action, False, [], None, set()

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == 'form':
            self.inside = a.get('action') == self.action
        if not self.inside or not a.get('name'):
            return
        if 'required' in a:
            self.required.add(a['name'])
        if tag == 'textarea':
            self.box = [a['name'], '']
        elif tag == 'input' and (a.get('type') != 'checkbox' or 'checked' in a):
            self.sent.append((a['name'], a.get('value') or ('on' if a.get('type') == 'checkbox' else '')))

    def handle_data(self, data):
        if self.box:
            self.box[1] += data

    def handle_endtag(self, tag):
        if tag == 'textarea' and self.box:
            self.sent.append((self.box[0], self.box[1].replace('\n', '\r\n')))
            self.box = None
        if tag == 'form':
            self.inside = False


@pytest.fixture(params=['coordinator', 'admin'])
def details(request, real_app):
    """An event, and the Edit form of one of the two dashboards."""
    app, db = real_app
    spoc = f"{_unique('details')}@test.edu"
    _user(db, spoc, 'ClubSPOC')
    owner = _login(app, spoc, 'ClubSPOC')
    title = _unique('Details')
    event_id = _create_event(owner, db, title, '2031-03-20', team=True)
    event = db.collection('events').document(event_id)
    event.update({'status': 'active', 'description': LONG, 'prizes': PRIZES, 'banner_url': 'https://example.test/b.png'})
    editor, page = owner, '/coordinator/dashboard'
    if request.param == 'admin':
        admin = f"{_unique('details-admin')}@test.edu"
        _user(db, admin, 'SuperAdmin')
        editor, page = _login(app, admin, 'SuperAdmin'), f'/admin/dashboard?q={title}'

    def form():
        found = _Form(f'/coordinator/edit_event/{event_id}')
        found.feed(editor.get(page).get_data(as_text=True))
        assert found.sent, 'the Edit form is on the page'
        return found

    def save(**typed):
        sent = [(k, typed.pop(k, v)) for k, v in form().sent]
        assert not typed, f'the form asks for {list(typed)}'
        assert editor.post(f'/coordinator/edit_event/{event_id}', data=MultiDict(sent)).status_code == 302
        return now()

    def now():
        stored = event.get().to_dict()
        return {k: stored.get(k) for k in KEPT}

    return {'app': app, 'owner': owner, 'id': event_id, 'event': event, 'who': request.param,
            'form': form, 'save': save, 'now': now}


def _public_prizes(d):
    page = d['app'].test_client().get(f"/event/{d['id']}").get_data(as_text=True)
    return [part.split('<')[0] for part in page.split('<div class="prize-val">')[1:]]


@pytest.mark.parametrize('kind', ['judged', 'not judged', 'older text prizes', 'a gallery'])
def test_saving_the_form_untouched_changes_nothing(details, kind):
    d = details
    d['event'].update({
        'judged': {'judging_criteria': [{'name': 'Idea', 'max_score': 40}, {'name': 'Demo', 'max_score': 10}]},
        'not judged': {'judging_criteria': [], 'is_team_event': False},
        'older text prizes': {'prizes': 'Winner: Rs 5000\nRunner-up: Rs 3000'},
        'a gallery': {'media_urls': ['https://example.test/1.png', 'https://example.test/2.png']},
    }[kind])
    before = d['now']()
    assert before['overview'] == LONG.strip() or before['overview'] == LONG
    assert d['save']() == before


def test_the_public_page_and_the_setup_steps_still_open_as_before(details):
    d = details
    d['save']()
    assert _public_prizes(d) == ['₹5,000', '₹3,000', 'Trophy']
    setup = d['owner'].get(f"/spoc/event/{d['id']}/setup")
    assert setup.status_code == 200 and 'name="prize_2" value="3000"' in setup.get_data(as_text=True)


def test_an_event_without_judging_saves_without_a_criterion(details):
    d = details
    d['event'].update({'judging_criteria': []})
    assert 'criteria' not in d['form']().required
    assert d['save'](venue='Lab 9')['judging_criteria'] == []
    d['event'].update({'judging_criteria': ['Idea']})
    assert 'criteria' in d['form']().required                       # one that is judged still needs one


def test_what_is_typed_is_saved(details):
    d = details
    after = d['save'](prize_1='6000', prize_3='', overview='Short and new.', criteria='Idea, Demo', venue='Lab 9')
    assert after['prizes'] == {'1st': '6000', '2nd': '3000'}
    assert after['overview'] == after['description'] == 'Short and new.'
    assert after['judging_criteria'] == ['Idea', 'Demo'] and after['venue'] == 'Lab 9'
    assert after['banner_url'] == 'https://example.test/b.png' and after['is_team_event'] is True
    assert _public_prizes(d) == ['₹6,000', '₹3,000', '—']


def test_the_team_tick_and_the_pictures_can_be_changed_where_the_form_has_them(details):
    d = details
    if d['who'] == 'admin':
        assert not {'is_team', 'media_urls[]'} & {k for k, _ in d['form']().sent}
        return
    sent = [(k, v) for k, v in d['form']().sent if k not in ('is_team', 'media_urls[]')]
    d['owner'].post(f"/coordinator/edit_event/{d['id']}", data=MultiDict(sent + [('media_urls[]', '')]))
    after = d['now']()
    assert after['is_team_event'] is False and after['media_urls'] == [] and after['banner_url'] == ''


def test_prizes_an_earlier_save_turned_into_text_are_read_again(details):
    """{'1st': '5000', …} was stored as that text: the steps answered 500."""
    d = details
    d['event'].update({'prizes': str(PRIZES)})
    assert _public_prizes(d) == ['₹5,000', '₹3,000', 'Trophy']
    assert d['owner'].get(f"/spoc/event/{d['id']}/setup").status_code == 200
    assert dict(d['form']().sent)['prize_2'] == '3000'
    d['event'].update({'prizes': '1st Place: ₹10,000'})             # an older event's own words
    assert _public_prizes(d) == ['1st Place: ₹10,000', '—', '—']
    assert d['owner'].get(f"/spoc/event/{d['id']}/setup").status_code == 200
