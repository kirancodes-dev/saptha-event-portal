"""
tests/test_certificate_designer.py — the certificate designer (UPG-532, on the
studio of our own since UPG-801).

The organiser builds the certificate in the portal. The first designer drew on
a borrowed library (Fabric.js) and saved a photo of the page; the studio saves
the drawing itself. What the first one promised is asked of the studio here:
the page is the event's organisers' only, it is reached from the certificates
page, a design opens again exactly as it was left, one without a name or that
isn't a design is refused with the reason, and the certificates are made on it
in bulk. Designs left by the first designer still print, and open in the studio.
"""
import json
import re
from pathlib import Path

import certificate_pdf
import services_certificate_design as design
import services_certificate_studio as studio
import services_certificates as certs
from tests import test_certificate_studio_designs as _sd
from tests.test_certificate_design import _boxes, artwork
from utils_storage import get_private, put_private

site = _sd.site
ROOT = Path(__file__).resolve().parent.parent
W, H = 841.89, 595.28

# Where the first designer said a name and a team go: boxes of 674.8 x 50.72 and
# 481 x 23.6 on a page 1123 wide, as percentages of the page and points
PLACED = {'name_on': '1', 'name_x': 20.0, 'name_y': 45.19, 'name_w': 60.09, 'name_size': 33.0, 'name_color': '#1f2a44',
          'name_align': 'center', 'name_bold': '1',
          'team_on': '1', 'team_x': 28.58, 'team_y': 50.0, 'team_w': 42.83, 'team_size': 15.0, 'team_color': '#1f2a44',
          'team_align': 'center', 'team_bold': ''}


def left_by_the_first_designer(d, event_id, qr=None, corner='br', size=(1600, 1131)):
    """The event as the first designer left it: the page as a picture, where the
    name and the team are printed, the QR code's place, and its own layout."""
    db, actor = d['db'], d['people']['owner']
    design.upload(db, event_id, artwork(size, 'JPEG'), filename='Made in the portal designer', actor=actor)
    saved = design.save_settings(db, event_id, _sd._event(d, event_id), dict(PLACED, qr_corner=corner), actor=actor)
    if qr:
        saved = dict(saved, qr={'corner': corner, 'box': qr})
        db.collection('events').document(event_id).update({'cert_design': saved})
    key = put_private(b'{"orientation": "landscape", "canvas": {"objects": []}}',
                      f'cert_designs/{event_id}/layout-old.json', 'application/json')
    db.collection('events').document(event_id).update({'cert_designer': {
        'id': 'v1', 'layout_key': key, 'saved_by': actor, 'saved_at': '2031-01-01T00:00:00+00:00'}})
    return saved


def test_a_design_from_the_first_designer_prints_as_before_and_opens_where_everything_was(site):
    d = site
    me, event_id = d['clients']['owner'], d['event'](title='Designer Fest')
    email = d['person'](event_id, 'Meera Iyer', team_name='Kiran Riders')
    saved = left_by_the_first_designer(d, event_id, corner='bl')
    assert saved['fields']['name']['y'] == 45.19 and saved['fields']['name']['bold'] and saved['qr'] == {'corner': 'bl'}
    assert saved['fields']['team']['on'] and not saved['fields']['team']['bold'] and not saved['fields']['usn']['on']
    certs.issue_event(d['db'], event_id, 'x', only=['participation'])
    cert = _sd._cert(event_id, email)
    assert not cert['data']['design'].get('studio')
    printed = get_private(cert['pdf_key'])
    left, bottom, right, top = _boxes(printed, 'Meera Iyer')
    assert abs((left + right) / 2 - W / 2) < 3 and abs((H - (bottom + top) / 2) - H * 0.4519) < 8

    # In the studio: the page is the picture behind, and the name and team are texts of their own again
    user = {'user_id': d['people']['owner'], 'role': 'ClubSPOC'}
    opened = studio.opened_for(d['db'], user, _sd._event(d, event_id), 'participation')
    assert opened['id'] is None and opened['rev'] == 0
    texts = {i['text']: i for i in opened['doc']['items'] if i['t'] == 'text'}
    name, team = (next(i for t, i in texts.items() if '{{%s}}' % key in t) for key in ('name', 'team'))
    assert abs(name['x'] - W * 0.20) < 2 and abs(name['w'] - W * 0.6009) < 2 and name['size'] == 33.0
    assert abs(name['y'] + name['h'] / 2 - H * 0.4519) < 8 and abs(team['x'] - W * 0.2858) < 2 and team['size'] == 15.0
    page = me.get(f'/certificates/events/{event_id}/designer')
    assert page.status_code == 200 and '{{name}}' in page.get_data(as_text=True)


def test_a_design_made_here_becomes_the_events_and_opens_as_it_was_left(site):
    d = site
    me, event_id = d['clients']['owner'], d['event'](title='Designer Fest')
    d['person'](event_id, 'Meera Iyer')
    assert not studio.used(_sd._event(d, event_id))                                    # nothing of its own yet
    before = me.get(f'/certificates/events/{event_id}/preview.png').data
    saved = _sd.made(me, _sd.drawing(' FEST'), event=event_id)
    _sd.post(me, '/use', {'design': saved['id'], 'event': event_id, 'kinds': ['all'], 'rev': saved['rev']})
    slot = studio.slot(_sd._event(d, event_id), 'participation')
    assert slot and slot['design'] == saved['id'] and slot['page'] == 'landscape'
    # It opens again as it was left, and is never kept by a browser or anything between
    resp = me.get(f"/certificates/studio/designs/{saved['id']}")
    assert resp.status_code == 200 and 'no-store' in resp.headers['Cache-Control']
    assert next(i for i in resp.get_json()['doc']['items'] if i['id'] == 'title')['text'] == '{{title}} FEST'
    # The preview prints a real name on it, as making them all will
    preview = me.get(f'/certificates/events/{event_id}/preview.png')
    assert preview.status_code == 200 and preview.mimetype == 'image/png' and preview.data != before


def test_a_design_needs_the_name_and_must_be_a_design(site):
    d = site
    me, event_id = d['clients']['owner'], d['event']()
    nameless = _sd.drawing()
    nameless['items'] = [i for i in nameless['items'] if i['id'] != 'person']
    saved = _sd.made(me, nameless, event=event_id)                                     # a draft may be kept unfinished
    refused = _sd.post(me, '/use', {'design': saved['id'], 'event': event_id, 'kinds': ['all'], 'rev': 1}, 422)
    assert 'name' in json.dumps(refused).lower() and refused['problems']
    for not_a_design in (None, 'data:text/html;base64,PHNjcmlwdD4=', [], {'items': 'x'}, dict(_sd.drawing(), page='square', items=7)):
        _sd.post(me, '/designs', {'name': 'x', 'doc': not_a_design}, 400)
    assert not studio.used(_sd._event(d, event_id)) and design.get(_sd._event(d, event_id)) is None


def test_only_the_events_organisers_use_the_designer(site):
    d = site
    event_id = d['event']()
    stranger, me = d['clients']['other'], d['clients']['owner']
    assert stranger.get(f'/certificates/events/{event_id}/designer').status_code == 403
    assert d['clients']['student'].get(f'/certificates/events/{event_id}/designer').status_code == 403
    theirs = _sd.made(stranger)
    _sd.post(stranger, '/use', {'design': theirs['id'], 'event': event_id, 'kinds': ['all'], 'rev': 1}, 403)
    _sd.post(stranger, '/designs', {'name': 'x', 'doc': _sd.drawing(), 'event': event_id}, 403)
    page = me.get(f'/certificates/events/{event_id}/designer').get_data(as_text=True)
    assert '/static/js/certstudio/draw.js' in page and 'id="studio-data"' in page
    manage = me.get(f'/certificates/events/{event_id}').get_data(as_text=True)
    assert re.search(rf'href="/certificates/(events/{event_id}/designer|studio\?event={event_id})', manage)


def test_the_designer_is_our_own_work():
    """No borrowed drawing library is left (Fabric.js 5.3.0 until UPG-801), and what people type is never run."""
    assert not (ROOT / 'static/vendor/fabric').exists()
    ours = sorted((ROOT / 'static/js/certstudio').glob('*.js'))
    assert len(ours) > 5
    for path in ours:
        code = path.read_text(encoding='utf-8')
        for never in ('eval(', 'new Function', 'innerHTML', 'outerHTML', 'insertAdjacentHTML', 'document.write', 'fabric'):
            assert never not in code, (path.name, never)
    for page in ('studio.html', 'studio_home.html'):
        shown = (ROOT / 'templates/certificates' / page).read_text(encoding='utf-8')
        for address in re.findall(r'<script[^>]*src="([^"]+)"', shown):
            assert '/certstudio/' in address or '{{' in address or address.startswith('/static/js/'), address


def test_what_the_designer_saves_is_made_for_everyone_in_bulk(site):
    """The name printed for each person is text in the PDF, on the drawing itself: no photo of the page."""
    from tests.test_certificate_design import _images
    d = site
    me, event_id = d['clients']['owner'], d['event'](title='Designer Fest')
    people = {name: d['person'](event_id, name) for name in ('Meera Iyer', 'Arjun Rao', 'S. Venkatanarasimharajuvaripeta')}
    saved = _sd.made(me, event=event_id)
    _sd.post(me, '/use', {'design': saved['id'], 'event': event_id, 'kinds': ['all'], 'rev': 1})
    certs.issue_event(d['db'], event_id, 'x', only=['participation'])
    for name, email in people.items():
        printed = get_private(_sd._cert(event_id, email)['pdf_key'])
        assert name in ' '.join(certificate_pdf.text_of(printed).split())
        assert not [b for b in _images(printed) if b[2] - b[0] > W / 2]
