"""UPG-804 and the server's side of UPG-801 on the real database layer: designs are
saved without overwriting each other, kept in versions, shared by the right
people, and used at an event for all or some kinds of certificates, frozen."""
import io
import json

import pytest
from PIL import Image

import certificate_pdf
import services_certificate_studio as studio
import services_certificates as certs
from certstudio import document
from tests.test_integration_flow import _create_event, _login, _unique, _user
from utils_storage import get_private

TEXTS = [('title', '{{title}}', 40, 34), ('person', '{{name}}', 150, 40), ('line', '{{phrase}} {{event}}[ on {{date}}]', 230, 16),
         ('place', '[Place: {{position}}]', 270, 14), ('extra', '[Topic: {{topic}}] [Grade: {{grade}}] [Note: {{note}}]', 300, 12),
         ('number', 'No. {{number}}', 540, 9)]


def drawing(mark='', page='landscape', signs=False, qr=True, **theme):
    """A small, complete design."""
    items = [{'id': key, 't': 'text', 'text': text + (mark if key == 'title' else ''), 'x': 100, 'y': y, 'w': 390 if page ==
              'portrait' else 640, 'h': 60 if size > 20 else 26, 'size': size, 'fill': '#101010', 'al': 'c'}
             for key, text, y, size in TEXTS]
    if qr:
        items.append({'id': 'qr', 't': 'qr', 'x': 20, 'y': 460, 'w': 70, 'h': 70, 'fg': '#000000', 'bg': '#ffffff'})
    if signs:
        items.append({'id': 'signs', 't': 'signs', 'x': 200, 'y': 400, 'w': 440, 'h': 100})
    return dict(document.blank(page), bg='#ffffff', items=items, **theme)


def picture(size=(600, 400), colour=(180, 20, 40), fmt='JPEG', **kw):
    out = io.BytesIO()
    Image.new('RGBA' if len(colour) == 4 else 'RGB', size, colour).save(out, fmt, **kw)
    return out.getvalue()


@pytest.fixture
def site(real_app):
    flask_app, db = real_app
    roles = {'owner': 'ClubSPOC', 'other': 'ClubSPOC', 'admin': 'SuperAdmin', 'student': 'Student'}
    people = {k: f"{_unique('st' + k)}@test.edu" for k in roles}
    for key, role in roles.items():
        _user(db, people[key], role, name=f'{key.capitalize()} Person')
    clients = {k: _login(flask_app, people[k], role) for k, role in roles.items()}

    def event(who='owner', **fields):
        event_id = _create_event(clients[who], db, _unique('Studio Event'), '2031-08-08', team=True)
        db.collection('events').document(event_id).update(dict({'status': 'completed'}, **fields))
        return event_id

    def person(event_id, name, **fields):
        email = f"{_unique('p')}@test.edu"
        db.collection('registrations').document(_unique('REG')).set(dict({
            'event_id': event_id, 'lead_name': name, 'lead_email': email, 'lead_usn': '1SG22CS042', 'status': 'Confirmed',
            'attendance': 'Present', 'team_name': 'Individual'}, **fields))
        return email
    return {'app': flask_app, 'db': db, 'people': people, 'clients': clients, 'event': event, 'person': person}


def post(client, address, body=None, status=200):
    resp = client.post('/certificates/studio' + address, json=body or {})
    assert resp.status_code == status, (resp.status_code, resp.get_data(as_text=True)[:400])
    answer = resp.get_json()
    assert answer['ok'] is (status == 200)
    return answer


def get(client, address, status=200):
    resp = client.get('/certificates/studio' + address)
    assert resp.status_code == status, (resp.status_code, resp.get_data(as_text=True)[:400])
    return resp.get_json()


def made(client, doc=None, name='My design', **more):
    return post(client, '/designs', dict({'name': name, 'doc': doc or drawing()}, **more))


def _event(d, event_id):
    return dict(d['db'].collection('events').document(event_id).get().to_dict() or {}, id=event_id)


def _signed(d, event_id):
    """A signatory with a signature, as services_signatories keeps one."""
    from utils_storage import put_private
    key = put_private(picture((300, 100), (0, 0, 60, 255), 'PNG'), f'signatures/{event_id}/{_unique("s")}.png', 'image/png')
    d['db'].collection('events').document(event_id).update({'cert_signatories': [
        {'id': 'sig1', 'name': 'Dr. Meera Rao', 'title': 'Dean', 'order': 1, 'image_key': key}]})


def _cert(event_id, email, kind='participation'):
    return next(c for c in certs.for_event(event_id) if c['email'] == email and c['cert_type'] == kind)


def says(cert):
    return ' '.join(certificate_pdf.text_of(get_private(cert['pdf_key'])).split())


# ── Saving ──────────────────────────────────────────────────────────────────

def test_a_design_is_saved_opened_renamed_and_cleaned(site):
    me = site['clients']['owner']
    doc = drawing()
    doc['items'].append({'id': 'bad', 't': 'text', 'text': 'x', 'fill': 'url(javascript:alert(1))', 'font': 'no-such-font'})
    doc['evil'] = '<script>'
    first = made(me, doc, name='  Tech   fest  ')
    opened = get(me, f"/designs/{first['id']}")
    assert (opened['name'], opened['rev'], opened['mine'], opened['can_edit']) == ('Tech fest', 1, True, True)
    assert 'evil' not in opened['doc'] and 'javascript' not in json.dumps(opened['doc'])
    assert opened['doc']['items'][-1]['font'] in certificate_pdf.FACES or opened['doc']['items'][-1]['font'].startswith('@')

    assert post(me, f"/designs/{first['id']}", {'rev': 1, 'doc': drawing('!')})['rev'] == 2
    assert post(me, f"/designs/{first['id']}", {'name': 'New name'})['rev'] == 2       # a name alone is no new state
    row = next(r for r in get(me, '/designs')['designs'] if r['id'] == first['id'])
    assert row['name'] == 'New name' and row['by'] == 'You' and row['url'].endswith('/studio/d/' + first['id'])
    assert post(me, '/designs', {'name': 'x', 'doc': {'items': 'no'}}, 400)['error']
    assert post(me, '/designs', {'name': 'x', 'doc': dict(drawing(), items=[{'t': 'line'}] * 401)}, 400)['error']


def test_two_people_saving_never_overwrite_each_other_silently(site):
    d = site
    event_id = d['event']()
    one, two = d['clients']['owner'], d['clients']['admin']
    design = made(one, event=event_id)['id']
    assert get(two, f'/designs/{design}')['can_edit']
    assert post(two, f'/designs/{design}', {'rev': 1, 'doc': drawing(' by admin')})['rev'] == 2
    refused = post(one, f'/designs/{design}', {'rev': 1, 'doc': drawing(' by owner')}, 409)
    assert refused['conflict'] and refused['rev'] == 2 and refused['by'] == 'Admin Person'
    assert 'by admin' in json.dumps(get(one, f'/designs/{design}')['doc'])              # nothing was lost
    assert post(one, f'/designs/{design}', {'rev': 1, 'doc': drawing(' by owner'), 'force': True})['rev'] == 3
    kept = get(one, f'/designs/{design}/versions')['versions']                          # the admin's state is still there
    assert any('by admin' in json.dumps(get(one, f"/designs/{design}/versions/{v['n']}")['doc']) for v in kept)
    # The same save again, after an answer that got lost, is no conflict
    assert post(one, f'/designs/{design}', {'rev': 2, 'doc': drawing(' by owner')})['rev'] == 3


def test_the_swap_in_the_database_lets_only_one_of_two_through(site):
    me = {'user_id': 'a@test.edu', 'name': 'A'}
    row = studio._state(1, drawing(), me)
    design = _unique('x').replace('-', '').ljust(32, '0')[:32]
    studio._start(design, row)
    assert studio._swap(design, 1, studio._state(2, drawing('a'), me)) is True
    assert studio._swap(design, 1, studio._state(2, drawing('b'), me)) is False
    assert studio._row(design)['doc']['items'][0]['text'] == '{{title}}a'


def test_versions_are_kept_and_brought_back(site):
    me = site['clients']['owner']
    design = made(me, drawing(' first'))['id']
    post(me, f'/designs/{design}', {'rev': 1, 'doc': drawing(' second'), 'keep': True})
    post(me, f'/designs/{design}', {'rev': 2, 'doc': drawing(' third')})
    versions = get(me, f'/designs/{design}/versions')['versions']
    assert len(versions) == 1 and versions[0]['by'] == 'Owner Person' and versions[0]['at']
    back = post(me, f"/designs/{design}/versions/{versions[0]['n']}/restore")
    assert back['rev'] == 4 and ' second' in json.dumps(back['doc'])
    kept = [json.dumps(get(me, f"/designs/{design}/versions/{v['n']}")['doc'])
            for v in get(me, f'/designs/{design}/versions')['versions']]
    assert any(' third' in k for k in kept)                                             # what it replaced is kept too
    post(me, f'/designs/{design}/versions/99/restore', status=404)


def test_the_list_shows_a_picture_of_each_design_that_follows_it(site):
    me = site['clients']['owner']
    design = made(me)['id']
    first = me.get(f'/certificates/studio/designs/{design}/thumb.webp')
    assert first.status_code == 200 and first.mimetype == 'image/webp'
    assert Image.open(io.BytesIO(first.data)).size[0] == 480
    post(me, f'/designs/{design}', {'rev': 1, 'doc': dict(drawing(), bg='#ff0000')})
    second = me.get(f'/certificates/studio/designs/{design}/thumb.webp')
    red = Image.open(io.BytesIO(second.data)).convert('RGB').getpixel((5, 5))
    assert red[0] > 200 and red[1] < 60


# ── Whose designs ───────────────────────────────────────────────────────────

def test_only_organisers_get_in_and_a_private_design_stays_private(site):
    d = site
    owner, other, admin, student = (d['clients'][k] for k in ('owner', 'other', 'admin', 'student'))
    design = made(owner, name='Private one')['id']
    assert get(student, '/designs', 403)['ok'] is False
    assert student.get('/certificates/studio').status_code == 403
    out = d['app'].test_client()
    assert out.get('/certificates/studio/designs').get_json()['signed_out'] is True
    assert out.get('/certificates/studio').status_code == 302

    assert design not in [r['id'] for r in get(other, '/designs')['designs']]
    get(other, f'/designs/{design}', 404)
    for address, body in ((f'/designs/{design}', {'rev': 1, 'doc': drawing()}), (f'/designs/{design}/copy', {}),
                          (f'/designs/{design}/delete', {}), (f'/designs/{design}/versions/1/restore', {})):
        post(other, address, body, 404)
    assert other.get(f'/certificates/studio/designs/{design}/thumb.webp').status_code == 404
    mine = d['event']('other')
    post(other, '/use', {'design': design, 'event': mine, 'kinds': ['all'], 'rev': 1}, 404)
    assert not _event(d, mine).get('cert_studio')
    assert get(admin, f'/designs/{design}')['can_edit']                                 # the admin can help


def test_a_university_design_is_for_every_organiser_to_use_but_not_to_change(site):
    d = site
    owner, other, admin = (d['clients'][k] for k in ('owner', 'other', 'admin'))
    design = made(admin, name=_unique('House style'))['id']
    post(owner, f'/designs/{design}/share', {'on': True}, 403)
    post(admin, f'/designs/{design}/share', {'on': True})
    row = next(r for r in get(other, '/designs')['designs'] if r['id'] == design)
    assert row['shared'] and not row['mine'] and row['by'] == 'Admin Person'
    opened = get(other, f'/designs/{design}')
    assert opened['can_edit'] is False
    refused = post(other, f'/designs/{design}', {'rev': 1, 'doc': drawing('x')}, 403)
    assert 'copy' in refused['error']
    event_id = d['event']('other')
    post(other, '/use', {'design': design, 'event': event_id, 'kinds': ['all'], 'rev': 1})
    copy = post(other, f'/designs/{design}/copy', {'event': event_id})['id']
    assert get(other, f'/designs/{copy}')['can_edit']
    post(admin, f'/designs/{design}/share', {'on': False})
    assert design not in [r['id'] for r in get(owner, '/designs')['designs']]
    actions = [a.to_dict().get('action') for a in d['db'].collection('audit_log').stream()
               if design in json.dumps(a.to_dict(), default=str)]
    assert {'CERT_DESIGN_SHARED', 'CERT_DESIGN_UNSHARED', 'CERT_DESIGN_USED'} <= set(actions)


def test_a_saved_design_is_used_again_at_another_event_and_deleting_it_changes_nothing_there(site):
    d = site
    me = d['clients']['owner']
    one, two = d['event'](), d['event']()
    design = made(me, event=one)['id']
    for event_id in (one, two):
        post(me, '/use', {'design': design, 'event': event_id, 'kinds': ['all'], 'rev': 1})
    email = d['person'](two, 'Kavya Rao')
    post(me, f'/designs/{design}/delete')
    get(me, f'/designs/{design}', 404)
    certs.issue_event(d['db'], two, 'x', only=['participation'])
    assert 'Kavya Rao' in says(_cert(two, email))
    assert studio.opened_for(d['db'], {'user_id': d['people']['owner']}, _event(d, two), 'all')['id'] is None


# ── Using a design ──────────────────────────────────────────────────────────

def test_one_design_prints_each_kind_and_a_kind_of_its_own_comes_first(site):
    d = site
    me, event_id = d['clients']['owner'], d['event']()
    everyone, winners = made(me, drawing(' common'))['id'], made(me, drawing(' gold'))['id']
    post(me, '/use', {'design': everyone, 'event': event_id, 'kinds': ['all'], 'rev': 1})
    answer = post(me, '/use', {'design': winners, 'event': event_id, 'kinds': ['winner', 'nonsense'], 'rev': 1})
    uses = {k['key']: (k['uses'], k['own']) for k in answer['kinds']}
    assert uses['winner'] == ('My design', True) and uses['runner_up'] == ('My design', False) and uses['all'][0] == 'My design'

    title = _event(d, event_id)['title']
    for n, (kind, extra) in enumerate((('participation', {}), ('winner', {'position': 1}), ('runner_up', {'position': 2}),
                                       ('position', {'position': 3}), ('volunteer', {'role': 'Stage'}))):
        person = dict({'person_key': f'k{n}', 'cert_type': kind, 'name': f'Person {n}', 'email': f"{_unique('k')}@test.edu",
                       'topic': 'Water', 'grade': 'A+', 'note': 'Well done', 'usn': ''}, **extra)
        cert = certs.issue_one(event_id, _event(d, event_id), person, 'x')
        text = says(certs.by_number(cert['number']))
        assert f"{certs.TYPES[kind]['title']}{' gold' if kind == 'winner' else ' common'}" in text
        assert title in text and f'Person {n}' in text and cert['number'] in text and '8 August 2031' in text
        assert certs.wording(_event(d, event_id), person)['phrase'] in text
        assert ('Place: 1st place' in text) is (kind == 'winner')
        assert 'Topic: Water' in text and 'Grade: A+' in text and 'Note: Well done' in text
        assert '{{' not in text and '[' not in text

    post(me, '/unuse', {'event': event_id, 'kind': 'winner'})
    assert studio.slot(_event(d, event_id), 'winner')['design'] == everyone
    post(me, '/unuse', {'event': event_id, 'kind': 'all'})
    assert studio.slot(_event(d, event_id), 'winner') is None and studio.slots(_event(d, event_id)) == []


def test_certificates_made_already_keep_their_design_and_the_page_says_how_many(site):
    d = site
    me, event_id = d['clients']['owner'], d['event']()
    first, second = made(me, drawing(' first'))['id'], made(me, drawing(' second'))['id']
    use = lambda design, kinds: post(me, '/use', {'design': design, 'event': event_id, 'kinds': kinds, 'rev': 1})['made']  # noqa: E731
    page = lambda: me.get(f'/certificates/events/{event_id}').get_data(as_text=True)      # noqa: E731
    assert use(first, ['all']) == 0
    emails = [d['person'](event_id, name) for name in ('Asha Rao', 'Vikram Shetty')]
    certs.issue_event(d['db'], event_id, 'x', only=['participation'])
    assert use(first, ['all']) == 0 and 'data-made-before' not in page()                 # the same design again
    assert use(second, ['winner']) == 0 and 'data-made-before' not in page()             # none of that kind is made
    assert use(second, ['all']) == 2
    assert '2 certificates that are made already keep the design they were made on.' in page()
    certs.update(_cert(event_id, emails[0])['id'], status='revoked')
    assert '1 certificate that is made already keeps the design it was made on.' in page()
    assert ' first' in says(_cert(event_id, emails[1]))


def test_a_design_that_cannot_be_checked_or_read_is_refused_with_the_reason(site):
    d = site
    me, event_id = d['clients']['owner'], d['event']()
    design = made(me, drawing(qr=False))['id']
    refused = post(me, '/use', {'design': design, 'event': event_id, 'kinds': ['all'], 'rev': 1}, 422)
    assert 'QR code' in refused['error'] and refused['problems'][0]['level'] == 'stop'
    assert not _event(d, event_id).get('cert_studio')
    assert any('QR' in p['text'] for p in post(me, '/check', {'doc': drawing(qr=False), 'event': event_id})['problems'])
    good = made(me)['id']
    post(me, f'/designs/{good}', {'rev': 1, 'doc': drawing('2')})
    post(me, '/use', {'design': good, 'event': event_id, 'kinds': ['all'], 'rev': 1}, 409)     # somebody saved since
    post(me, '/use', {'design': good, 'event': event_id, 'kinds': []}, 400)
    post(d['clients']['other'], '/use', {'design': good, 'event': event_id, 'kinds': ['all']}, 403)


def test_a_place_for_signatures_needs_a_signatory_and_prints_them(site):
    d = site
    me, event_id = d['clients']['owner'], d['event']()
    email = d['person'](event_id, 'Ravi Kumar')
    plain, signed = made(me)['id'], made(me, drawing(signs=True))['id']
    post(me, '/use', {'design': plain, 'event': event_id, 'kinds': ['all'], 'rev': 1})
    assert certs.can_issue_type(_event(d, event_id), 'winner')                          # nothing on it to sign
    problems = post(me, '/use', {'design': signed, 'event': event_id, 'kinds': ['all'], 'rev': 1})['problems']
    assert any('no signature yet' in p['text'] for p in problems)
    assert not certs.can_issue_type(_event(d, event_id), 'participation')
    _signed(d, event_id)
    assert certs.can_issue_type(_event(d, event_id), 'participation')
    certs.issue_event(d['db'], event_id, 'x', only=['participation'])
    text = says(_cert(event_id, email))
    assert 'Dr. Meera Rao' in text and 'Dean' in text


def test_a_certificate_keeps_the_design_it_was_issued_with(site):
    d = site
    me, event_id = d['clients']['owner'], d['event']()
    early = d['person'](event_id, 'Early Bird')
    design = made(me, drawing(' old'))['id']
    post(me, '/use', {'design': design, 'event': event_id, 'kinds': ['all'], 'rev': 1})
    certs.issue_event(d['db'], event_id, 'x', only=['participation'])
    first = _cert(event_id, early)
    post(me, f'/designs/{design}', {'rev': 1, 'doc': drawing(' new')})
    assert ' old' in json.dumps(studio.for_event(_event(d, event_id), 'participation'))  # only "Use" changes the event
    assert studio.slots(_event(d, event_id), d['db'])[0]['changed'] is True
    post(me, '/use', {'design': design, 'event': event_id, 'kinds': ['all'], 'rev': 2})
    assert studio.slots(_event(d, event_id), d['db'])[0]['changed'] is False
    late = d['person'](event_id, 'Late Comer')
    certs.issue_event(d['db'], event_id, 'x', only=['participation'])
    assert ' new' in says(_cert(event_id, late)) and ' old' in says(_cert(event_id, early))
    again = certs.render(_event(d, event_id), first)                                    # drawn again, it is the same page
    assert ' old' in certificate_pdf.text_of(again)
    with pytest.raises(studio.StudioError):
        studio.frozen(first['data']['design']['key'], '0' * 64)                         # a changed file is refused


def test_pictures_fonts_and_the_logo_stay_with_a_design_in_use(site, monkeypatch):
    d = site
    me, event_id = d['clients']['owner'], d['event']()
    import certificate_pdf as base
    with open(f"{base.FONT_DIR}/{base.FACES['cinzel'][1]}", 'rb') as f:
        font = me.post('/certificates/studio/fonts', data={'file': (io.BytesIO(f.read()), 'Club.ttf')},
                       content_type='multipart/form-data').get_json()['font']
    asset = me.post('/certificates/studio/assets', data={'file': (io.BytesIO(picture()), 'wall.jpg')},
                    content_type='multipart/form-data').get_json()['asset']
    assert font['own'] and font['key'].startswith('up-') and asset['name'] == 'wall'
    doc = drawing()
    doc['items'][0]['font'] = font['key']
    doc['items'] = [{'id': 'wall', 't': 'image', 'src': f"asset:{asset['id']}", 'x': 0, 'y': 0, 'w': 842, 'h': 30},
                    {'id': 'logo', 't': 'image', 'src': 'logo', 'x': 600, 'y': 480, 'w': 200, 'h': 60}] + doc['items']
    design = made(me, doc)['id']
    assert get(me, f'/designs/{design}')['doc']['items'][2]['font'] == font['key']
    post(me, '/use', {'design': design, 'event': event_id, 'kinds': ['all'], 'rev': 1})
    post(me, f"/assets/{asset['id']}/delete")
    post(me, f"/fonts/{font['key']}/delete")
    assert get(me, '/assets')['assets'] == []
    assert me.get(asset['url']).status_code == 200                                       # designs that use it still show it
    from certstudio import logos
    monkeypatch.setattr(logos, 'pictures', lambda: {})                                   # the university changes its logo
    pdf = studio.render(number='SE-1', name='Asha', verify_url='https://x/verify/SE-1',
                        data=certs.wording(_event(d, event_id), {'cert_type': 'participation', 'name': 'Asha'}))
    page = Image.open(io.BytesIO(certificate_pdf.to_png(pdf, 1))).convert('RGB')
    assert page.getpixel((420, 10))[0] > 150 and page.getpixel((420, 10))[1] < 60
    assert len({page.getpixel((x, y)) for x in range(610, 790, 7) for y in range(485, 535, 5)}) > 5     # the logo
    assert 'Cinzel' in pdf.decode('latin-1')


# ── Pictures people bring ───────────────────────────────────────────────────

def test_an_uploaded_picture_is_checked_cleaned_and_kept_once(site):
    d = site
    me, other = d['clients']['owner'], d['clients']['other']

    def up(data, name='a.jpg', status=200, who=me):
        resp = who.post('/certificates/studio/assets', data={'file': (io.BytesIO(data), name)},
                        content_type='multipart/form-data')
        assert resp.status_code == status, resp.get_data(as_text=True)[:300]
        return resp.get_json()
    exif = Image.Exif()
    exif[0x010F], exif[0x0112] = 'SecretCamera', 6                                       # its maker; lying on its side
    side = up(picture((400, 200), exif=exif))['asset']
    assert (side['w'], side['h']) == (200, 400)
    assert b'SecretCamera' not in me.get(side['url']).data
    assert up(picture((400, 200), exif=exif))['asset']['id'] == side['id']
    clear = up(picture((3000, 100), (10, 20, 30, 0), 'PNG'), 'b.png')['asset']
    assert clear['w'] == 2000 and me.get(clear['url']).mimetype == 'image/png'
    assert 'JPG' in up(b'<svg xmlns="http://www.w3.org/2000/svg"/>', 'x.svg', 400)['error']
    assert up(picture((30, 30), fmt='GIF'), 'x.gif', 400)['error'] and up(b'', 'x.png', 400)['error']
    post(other, f"/assets/{side['id']}/delete", status=404)
    assert [a['id'] for a in get(other, '/assets')['assets']] == []
    assert d['clients']['student'].get(side['url']).status_code == 403


# ── Events made from another, and older designs ─────────────────────────────

def test_a_copy_and_a_template_bring_the_design_but_not_its_owners_own(site):
    d = site
    import services_event_templates as templates
    me, event_id = d['clients']['owner'], d['event']()
    design = made(me, drawing(' brought'))['id']
    post(me, '/use', {'design': design, 'event': event_id, 'kinds': ['all'], 'rev': 1})
    print_ = templates.blueprint(_event(d, event_id))
    kept = print_['cert_studio']['slots']['all']
    assert not {'by', 'at', 'design'} & set(kept) and d['people']['owner'] not in json.dumps(print_)
    other = d['event']('other', cert_studio=print_['cert_studio'])
    email = d['person'](other, 'Nila Das')
    certs.issue_event(d['db'], other, 'x', only=['participation'])
    assert ' brought' in says(_cert(other, email))
    user = {'user_id': d['people']['other'], 'role': 'ClubSPOC'}
    opened = studio.opened_for(d['db'], user, _event(d, other), 'all')
    assert opened['id'] is None and ' brought' in json.dumps(opened['doc'])              # theirs to change from here on
    get(d['clients']['other'], f'/designs/{design}?event={other}', 404)


def test_an_older_uploaded_design_opens_in_the_studio_where_everything_was(site):
    from tests.test_certificate_design import _settings, _upload, artwork
    d = site
    me, event_id = d['clients']['owner'], d['event']()
    email = d['person'](event_id, 'Ravi Kumar')
    _upload(me, event_id, artwork(size=(1754, 1240)))
    _settings(me, event_id, name_y=40, number_on='1')
    event = _event(d, event_id)
    assert studio.slot(event, 'participation') is None                                   # still printed as before
    user = {'user_id': d['people']['owner'], 'role': 'ClubSPOC'}
    opened = studio.opened_for(d['db'], user, event, 'participation')
    assert opened['id'] is None and opened['rev'] == 0
    old = certs.render(event, {'data': certs.wording(event, {'cert_type': 'participation', 'name': 'Ravi Kumar'}),
                               'number': 'SE-1', 'name': 'Ravi Kumar'})
    design = made(me, opened['doc'], event=event_id)['id']
    post(me, '/use', {'design': design, 'event': event_id, 'kinds': ['participation'], 'rev': 1})
    new = certs.render(_event(d, event_id), {'data': certs.wording(_event(d, event_id), {
        'cert_type': 'participation', 'name': 'Ravi Kumar'}), 'number': 'SE-1', 'name': 'Ravi Kumar'})
    from PIL import ImageChops, ImageFilter
    a, b = (Image.open(io.BytesIO(certificate_pdf.to_png(p, 1))).convert('L').filter(ImageFilter.GaussianBlur(3))
            for p in (old, new))
    assert ImageChops.difference(a, b).point(lambda v: 255 if v > 60 else 0).getbbox() is None
    _upload(me, event_id, artwork(colour=(230, 240, 255)))                                # a new upload is meant to be used
    assert studio.slot(_event(d, event_id), 'participation') is None
    certs.issue_event(d['db'], event_id, 'x', only=['participation'])
    assert not _cert(event_id, email)['data']['design'].get('studio')


def test_the_proof_and_the_preview_show_the_events_own_details(site):
    d = site
    me, event_id = d['clients']['owner'], d['event']()
    d['person'](event_id, 'Venkatanarasimharajuvaripeta Subramanyam')
    resp = me.post('/certificates/studio/proof.pdf', json={'doc': drawing(), 'event': event_id, 'kind': 'winner',
                                                            'values': {'name': 'Test Name', 'bad': 'x'}})
    text = ' '.join(certificate_pdf.text_of(resp.data).split())
    assert resp.mimetype == 'application/pdf' and 'Test Name' in text and _event(d, event_id)['title'] in text
    assert '1st place' in text
    design = made(me)['id']
    post(me, '/use', {'design': design, 'event': event_id, 'kinds': ['all'], 'rev': 1})
    assert me.get(f'/certificates/events/{event_id}/preview.png?type=winner').mimetype == 'image/png'
    seen = me.get(f'/certificates/events/{event_id}/designer/all.webp')
    assert seen.status_code == 200 and seen.mimetype == 'image/webp'
    assert d['clients']['other'].get(f'/certificates/events/{event_id}/designer/all.webp').status_code == 403
    drawn = studio.drawing(_event(d, event_id))
    assert drawn['qr'] and drawn['files']['fonts'].startswith('/static/certstudio/fonts.json')


def test_a_proof_on_a4_or_letter_with_or_without_the_printers_edge(site):
    """As the older designer could (UPG-556): A4 edge to edge, or the whole page inside a blank edge, or on Letter."""
    import pypdfium2
    me, colour = site['clients']['owner'], (12, 130, 90)

    def proof(page='landscape', **asked):
        resp = me.post('/certificates/studio/proof.pdf', json=dict({'doc': dict(drawing(page=page), bg='#0c825a')}, **asked))
        assert resp.status_code == 200 and 'attachment' in resp.headers['Content-Disposition']
        opened = pypdfium2.PdfDocument(resp.data)
        size = tuple(round(v) for v in opened[0].get_size())
        opened.close()
        shown = Image.open(io.BytesIO(certificate_pdf.to_png(resp.data))).convert('RGB')
        k = shown.width / size[0]
        box = [(x, y) for x, y in ((3, size[1] / 2), (size[0] - 4, size[1] / 2), (size[0] / 2, 3), (size[0] / 2, size[1] - 4))
               if shown.getpixel((int(x * k), int(y * k))) != colour]
        return size, len(box), shown.getpixel((int(60 * k), int(60 * k))) == colour
    assert proof() == ((842, 595), 0, True)                                        # the colour reaches all four edges
    assert proof(margin=True) == ((842, 595), 4, True)                             # none
    assert proof(paper='letter') == ((792, 612), 2, True)                          # another shape: two sides stay white
    assert proof('portrait') == ((595, 842), 0, True)
    assert proof('portrait', paper='letter', margin=True)[:2] == ((612, 792), 4)


# ── The student's page ──────────────────────────────────────────────────────

def test_a_student_sees_the_certificate_issued_and_never_the_built_in_page(site):
    import services_signatories
    from tests.test_certificate_types import _signature
    d = site
    event_id = d['event']()
    email = d['person'](event_id, 'Asha Student')
    [reg] = [doc for doc in d['db'].collection('registrations').where('event_id', '==', event_id).stream()]
    _user(d['db'], email, 'Student', name='Asha Student')
    student = _login(d['app'], email, 'Student')
    design = made(d['clients']['owner'])['id']
    post(d['clients']['owner'], '/use', {'design': design, 'event': event_id, 'kinds': ['all'], 'rev': 1})
    # nothing issued yet: said so, instead of a page that will never be the certificate
    resp = student.get(f'/participant/certificate/{reg.id}')
    assert resp.status_code == 302 and resp.headers['Location'].endswith('/participant/dashboard')
    services_signatories.add(d['db'], event_id, name='Dr. A. Kumar', title='Principal', image=_signature(), actor='x')
    certs.issue_event(d['db'], event_id, d['people']['owner'], only=['participation'])
    number = _cert(event_id, email)['number']
    page = student.get(f'/participant/certificate/{reg.id}')
    assert page.status_code == 200
    assert 'data-issued-certificate' in page.get_data(as_text=True)
    assert f'src="/certificates/c/{number}/png"' in page.get_data(as_text=True)
    assert student.get(f'/certificates/c/{number}/png').mimetype == 'image/png'
