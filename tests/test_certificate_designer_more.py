"""
tests/test_certificate_designer_more.py — what the designer's second round
promised (UPG-543..556), asked of the studio since UPG-801: the Event name and
Event date print; the QR code prints where it was put, and one put there by the
first designer stays until it is moved; earlier saves open again; a PDF proof on
A4 or US Letter; the Kannada and Hindi fonts are served. The tools themselves
are driven in a real browser in tests/test_certificate_studio_editor.py.
"""
import json
import re

import certificate_pdf
import services_certificate_design as design
from tests import test_certificate_studio_designs as _sd
from tests.test_certificate_design import _images, _settings, _upload, artwork
from tests.test_certificate_designer import H, W, left_by_the_first_designer
from utils_storage import get_private

site = _sd.site


def _issue(d, event_id):
    return _sd.certs.issue_event(d['db'], event_id, d['people']['owner'], only=['participation'])


# ── UPG-552: Event name and Event date ──────────────────────────────────────

def test_the_event_name_and_date_boxes_print_on_each_certificate(site):
    d = site
    event_id = d['event']()
    title = _sd._event(d, event_id)['title']
    email = d['person'](event_id, 'Meera Iyer')
    _upload(d['clients']['owner'], event_id, artwork())
    _settings(d['clients']['owner'], event_id, event_on='1', event_y=25, date_on='1', date_y=75)
    _issue(d, event_id)
    text = certificate_pdf.text_of(get_private(_sd._cert(event_id, email)['pdf_key']))
    assert 'Meera Iyer' in text and title in text
    assert '8 August 2031' in text
    assert design.date_text({'date': '2031-08-08', 'end_date': '2031-08-09'}) == '8 August 2031 to 9 August 2031'
    assert design.date_text({'date': '2031-08-08'}) == '8 August 2031'
    assert design.date_text({'date': '', 'end_date': ''}) == ''
    assert design.LABELS['event'] == 'Event name' and design.LABELS['date'] == 'Event date'
    # off by default, so designs made before keep printing as they did
    assert not design.DEFAULT_FIELDS['event']['on'] and not design.DEFAULT_FIELDS['date']['on']


def test_the_designer_previews_with_the_event_name_and_date(site):
    d = site
    event_id = d['event'](title='Hack Night 2031')
    d['person'](event_id, 'Arjun Rao')
    page = d['clients']['owner'].get(f'/certificates/events/{event_id}/designer').get_data(as_text=True)
    data = json.loads(re.search(r'<script type="application/json" id="studio-data"[^>]*>(.*?)</script>', page, re.S).group(1))
    person = next(p['values'] for p in data['people'] if p['values']['name'] == 'Arjun Rao')
    assert person['event'] == 'Hack Night 2031' and person['date'] == '8 August 2031'
    assert data['values']['event'] == 'Hack Night 2031' and data['values']['date'] == '8 August 2031'


# ── UPG-553: the QR code where it was put ───────────────────────────────────

def test_qr_box_is_clamped_to_the_page():
    assert design.qr_box({'x': 5, 'y': 70, 'size': 8}) == {'x': 5.0, 'y': 70.0, 'size': 8.0}
    assert design.qr_box({'x': -10, 'y': 99, 'size': 50})['size'] == 17.0       # not over 17% of the width
    big = design.qr_box({'x': 99, 'y': 99, 'size': 50})
    assert big['x'] == 83.0 and big['y'] < 100 - 17                               # stays on the page
    assert design.qr_box({'x': 1, 'y': 1, 'size': 1})['size'] == 5.0              # still scannable
    for bad in (None, 'tl', {'x': 'a', 'y': 1, 'size': 8}, {'x': 1}, {'x': float('nan'), 'y': 1, 'size': 8}):
        assert design.qr_box(bad) is None
    # the default corner is unchanged
    assert certificate_pdf.qr_place({'corner': 'br'}, 842, 595) == (842 - 24 - 62, 34, 62)
    x, y, side = certificate_pdf.qr_place({'corner': 'br', 'box': {'x': 10, 'y': 20, 'size': 10}}, 842, 595)
    assert (round(x, 1), round(side, 1)) == (84.2, 84.2) and round(y, 1) == round(595 - 119 - 84.2, 1)


def _qr_place(pdf):
    found = [b for b in _images(pdf) if b[2] - b[0] < W / 2]
    assert len(found) == 1
    return found[0]


def test_the_qr_prints_where_it_was_put_and_the_certificates_page_keeps_or_resets_it(site):
    d = site
    owner = d['clients']['owner']
    event_id = d['event']()
    email = d['person'](event_id, 'Meera Iyer')
    left_by_the_first_designer(d, event_id, qr={'x': 45, 'y': 70, 'size': 10})
    kept = design.get(_sd._event(d, event_id))['qr']
    assert kept['corner'] == 'br' and kept['box'] == {'x': 45.0, 'y': 70.0, 'size': 10.0}
    _issue(d, event_id)
    left, bottom, right, top = _qr_place(get_private(_sd._cert(event_id, email)['pdf_key']))
    assert abs(left - W * 0.45) < 2 and abs((right - left) - W * 0.10) < 2 and abs(top - H * 0.30) < 2
    # The Certificates page offers "where you put it", which keeps the box
    manage = owner.get(f'/certificates/events/{event_id}').get_data(as_text=True)
    assert 'value="box" selected' in manage and 'data-size="10.0"' in manage
    _settings(owner, event_id, qr_corner='box')
    assert _sd._event(d, event_id)['cert_design']['qr']['box'] == {'x': 45.0, 'y': 70.0, 'size': 10.0}
    # Choosing a corner puts it back in the corner
    _settings(owner, event_id, qr_corner='tl')
    assert _sd._event(d, event_id)['cert_design']['qr'] == {'corner': 'tl'}


def test_the_studios_qr_code_prints_where_it_is_put(site):
    from PIL import Image
    import io
    d = site
    me, event_id = d['clients']['owner'], d['event']()
    email = d['person'](event_id, 'Meera Iyer')
    doc = _sd.drawing()
    next(i for i in doc['items'] if i['t'] == 'qr').update(x=400, y=420, w=80, h=80)
    saved = _sd.made(me, doc, event=event_id)
    _sd.post(me, '/use', {'design': saved['id'], 'event': event_id, 'kinds': ['all'], 'rev': 1})
    _issue(d, event_id)
    seen = Image.open(io.BytesIO(certificate_pdf.to_png(get_private(_sd._cert(event_id, email)['pdf_key'])))).convert('L')
    k = seen.width / W
    inside = seen.crop([round(v * k) for v in (400, 420, 480, 500)]).point(lambda v: 255 if v < 128 else 0)
    share = inside.histogram()[255] / (inside.width * inside.height)
    assert 0.25 < share < 0.6                                                          # black and white squares, all of it here
    left, top, right, bottom = inside.getbbox()
    assert max(left, top) < 12 * k and min(right, bottom) > 68 * k
    around = seen.crop([round(v * k) for v in (500, 400, 560, 520)])
    assert around.getextrema()[0] > 200                                                # nothing of it beside its place


# ── UPG-555: earlier saves ──────────────────────────────────────────────────

def test_the_last_saves_are_kept_and_open_again(site):
    """Ten were kept; the studio keeps 30, and says who saved each and when."""
    import services_certificate_studio as studio
    d = site
    me = d['clients']['owner']
    saved = _sd.made(me, _sd.drawing(' Save 0'))
    address, rev = f"/designs/{saved['id']}", saved['rev']
    assert _sd.get(me, address + '/versions')['versions'] == []
    for n in range(1, studio.KEEP_VERSIONS + 4):
        rev = _sd.post(me, address, {'rev': rev, 'doc': _sd.drawing(f' Save {n}'), 'keep': True})['rev']
    listed = _sd.get(me, address + '/versions')['versions']
    assert len(listed) == studio.KEEP_VERSIONS >= 10
    assert all(v['at'] and v['by'] == 'Owner Person' for v in listed)
    numbers = [v['n'] for v in listed]
    assert numbers == sorted(numbers, reverse=True)                                    # newest first
    oldest = _sd.get(me, f"{address}/versions/{numbers[-1]}")
    assert ' Save 4"' in json.dumps(oldest['doc'])                                     # saves 0 to 3 dropped
    assert f' Save {studio.KEEP_VERSIONS + 3}"' in json.dumps(_sd.get(me, address)['doc'])
    _sd.get(me, f'{address}/versions/9999', 404)
    other = d['clients']['other']
    assert not other.get('/certificates/studio' + address + '/versions').get_json()['ok']
    assert not other.get(f'/certificates/studio{address}/versions/{numbers[0]}').get_json()['ok']


# ── UPG-556: a PDF proof ────────────────────────────────────────────────────

def test_a_pdf_proof_on_a4_or_letter(site):
    """The papers and the blank edge themselves: test_a_proof_on_a4_or_letter_with_or_without_the_printers_edge."""
    from tests.test_certificate_design import _boxes
    d = site
    me, event_id = d['clients']['owner'], d['event']()

    def proof(client=me, status=200, **asked):
        resp = client.post('/certificates/studio/proof.pdf', json=dict({'doc': _sd.drawing(), 'event': event_id,
                                                                        'values': {'name': 'Meera Iyer'}}, **asked))
        assert resp.status_code == status, resp.get_data(as_text=True)[:300]
        return resp
    a4 = proof(paper='a4')
    assert a4.mimetype == 'application/pdf' and 'attachment' in a4.headers['Content-Disposition']
    full, framed = _boxes(a4.data, 'Meera Iyer'), _boxes(proof(paper='a4', margin=True).data, 'Meera Iyer')
    assert framed[2] - framed[0] < full[2] - full[0] and abs(sum(framed[::2]) - sum(full[::2])) < 2   # smaller, still in the middle
    letter = _boxes(proof(paper='letter').data, 'Meera Iyer')
    assert abs((letter[2] - letter[0]) / (full[2] - full[0]) - 792 / W) < 0.01          # scaled, never stretched
    proof(status=400, doc='data:text/html;base64,PHNjcmlwdD4=')
    proof(status=400, doc=None)
    proof(d['clients']['other'], 403)


# ── UPG-554: fonts of our own languages ─────────────────────────────────────

def test_the_designer_has_kannada_and_hindi_fonts(site):
    owner = site['clients']['owner']
    listed = owner.get('/static/certstudio/fonts.json').get_data(as_text=True)
    for font in ('NotoSans-Regular', 'NotoSansKannada-Bold', 'NotoSansDevanagari-Regular'):
        assert font in listed
        resp = owner.get(f'/static/fonts/certificate/{font}.ttf')
        assert resp.status_code == 200 and len(resp.data) > 10_000
        resp.close()
