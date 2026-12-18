"""
tests/test_certificate_designer_more.py — UPG-543..556: the certificate
designer, round 2, on the server side. The Event name and Event date boxes
print; the QR code prints where it was put in the designer and the
Certificates page keeps it or puts it back in a corner; the last 10 saves are
kept and any of them opens again; a PDF proof on A4 or US Letter; the page has
the new tools (logo clean-up, colours, templates, arrange, zoom, versions,
download, help) and the Kannada and Hindi fonts are served. What happens in
the browser is driven in tests/js/designer_smoke.js (test_certificate_designer).
"""
import json
import re

import certificate_pdf
import services_certificate_design as design
from tests import test_certificate_design as _cd
from tests.test_certificate_design import _cert, _event, _images, _issue, _settings, _upload, artwork
from tests.test_certificate_designer import BOXES, _page_jpeg
from utils_storage import get_private

site = _cd.site
W, H = 841.89, 595.28


def _save(client, event_id, **extra):
    payload = dict({'page': _page_jpeg(), 'boxes': BOXES, 'canvasWidth': 1123,
                    'layout': {'orientation': 'landscape', 'canvas': {'objects': []}}}, **extra)
    return client.post(f'/certificates/events/{event_id}/designer', json=payload)


# ── UPG-552: Event name and Event date boxes ────────────────────────────────

def test_the_event_name_and_date_boxes_print_on_each_certificate(site):
    d = site
    event_id = d['event']()
    title = _event(d, event_id)['title']
    email = d['person'](event_id, 'Meera Iyer')
    _upload(d['clients']['owner'], event_id, artwork())
    _settings(d['clients']['owner'], event_id, event_on='1', event_y=25, date_on='1', date_y=75)
    _issue(d, event_id)
    text = certificate_pdf.text_of(get_private(_cert(event_id, email)['pdf_key']))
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
    people = json.loads(re.search(r'id="cdz-people">(.*?)</script>', page, re.S).group(1))
    samples = json.loads(re.search(r'id="cdz-samples">(.*?)</script>', page, re.S).group(1))
    person = next(p for p in people if p['name'] == 'Arjun Rao')
    assert person['event'] == 'Hack Night 2031' and person['date'] == '8 August 2031'
    assert samples['event'] == 'Hack Night 2031' and samples['date'] == '8 August 2031'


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


def test_the_qr_prints_where_it_was_put_and_the_certificates_page_keeps_or_resets_it(site):
    d = site
    owner = d['clients']['owner']
    event_id = d['event']()
    email = d['person'](event_id, 'Meera Iyer')
    resp = _save(owner, event_id, qrBox={'x': 45, 'y': 70, 'size': 10})
    assert resp.status_code == 200, resp.get_json()
    saved = _event(d, event_id)['cert_design']
    assert saved['qr'] == {'corner': 'br', 'box': {'x': 45.0, 'y': 70.0, 'size': 10.0}}
    _issue(d, event_id)
    qr = [b for b in _images(get_private(_cert(event_id, email)['pdf_key'])) if b[2] - b[0] < W / 2]
    assert len(qr) == 1
    left, bottom, right, top = qr[0]
    assert abs(left - W * 0.45) < 2 and abs((right - left) - W * 0.10) < 2 and abs(top - H * 0.30) < 2
    # The Certificates page offers "where you put it", which keeps the box
    manage = owner.get(f'/certificates/events/{event_id}').get_data(as_text=True)
    assert 'value="box" selected' in manage and 'data-size="10.0"' in manage
    _settings(owner, event_id, qr_corner='box')
    assert _event(d, event_id)['cert_design']['qr']['box'] == {'x': 45.0, 'y': 70.0, 'size': 10.0}
    # Choosing a corner puts it back in the corner
    _settings(owner, event_id, qr_corner='tl')
    assert _event(d, event_id)['cert_design']['qr'] == {'corner': 'tl'}
    # No QR box from the designer: the corner, as before
    _save(owner, event_id, qrCorner='bl', qrBox=None)
    assert _event(d, event_id)['cert_design']['qr'] == {'corner': 'bl'}


# ── UPG-555: the last 10 saves ──────────────────────────────────────────────

def test_the_last_ten_saves_are_kept_and_open_again(site):
    d = site
    owner = d['clients']['owner']
    event_id = d['event']()
    assert owner.get(f'/certificates/events/{event_id}/designer/versions.json').get_json() == {'versions': []}
    for n in range(12):
        layout = {'orientation': 'landscape', 'canvas': {'objects': [{'type': 'textbox', 'text': f'Save {n}'}]}}
        assert _save(owner, event_id, layout=layout).status_code == 200
    listed = owner.get(f'/certificates/events/{event_id}/designer/versions.json').get_json()['versions']
    assert len(listed) == design.KEEP_VERSIONS == 10
    assert all(v['saved_at'] and v['saved_by'] for v in listed)
    newest, oldest = listed[0]['id'], listed[-1]['id']
    first = owner.get(f'/certificates/events/{event_id}/designer/layout.json?version={oldest}').get_json()
    assert first['canvas']['objects'][0]['text'] == 'Save 2'                    # saves 0 and 1 dropped
    latest = owner.get(f'/certificates/events/{event_id}/designer/layout.json').get_json()
    assert latest['canvas']['objects'][0]['text'] == 'Save 11'
    assert owner.get(f'/certificates/events/{event_id}/designer/layout.json?version={newest}').get_json() == latest
    assert owner.get(f'/certificates/events/{event_id}/designer/layout.json?version=nope').status_code == 404
    other = d['clients']['other']
    assert other.get(f'/certificates/events/{event_id}/designer/versions.json').status_code == 403
    assert other.get(f'/certificates/events/{event_id}/designer/layout.json?version={newest}').status_code == 403


def test_a_layout_saved_before_versions_counts_as_one():
    meta = {'layout_key': 'k', 'saved_by': 'u', 'saved_at': '2031-01-01T00:00:00+00:00'}
    assert design.versions({design.LAYOUT_FIELD: meta}) == [{'id': 'current', 'layout_key': 'k', 'saved_by': 'u',
                                                             'saved_at': '2031-01-01T00:00:00+00:00'}]
    assert design.versions({}) == []


# ── UPG-556: a PDF proof ────────────────────────────────────────────────────

def _page_size(pdf):
    import pypdfium2 as pdfium
    doc = pdfium.PdfDocument(pdf)
    try:
        return tuple(round(v) for v in doc[0].get_size())
    finally:
        doc.close()


def test_a_pdf_proof_on_a4_or_letter(site):
    d = site
    owner = d['clients']['owner']
    event_id = d['event']()
    url = f'/certificates/events/{event_id}/designer/proof.pdf'
    a4 = owner.post(url, json={'page': _page_jpeg(), 'paper': 'a4'})
    assert a4.status_code == 200 and a4.mimetype == 'application/pdf'
    assert 'attachment' in a4.headers['Content-Disposition']
    assert _page_size(a4.data) == (842, 595)                                    # turned to match the design
    edge = _images(a4.data)
    assert len(edge) == 1 and edge[0][0] < 1 and edge[0][2] > W - 1            # edge to edge
    framed = owner.post(url, json={'page': _page_jpeg(), 'paper': 'a4', 'margin': True})
    left, bottom, right, top = _images(framed.data)[0]
    assert left >= design.PRINT_MARGIN - 1 and right <= W - design.PRINT_MARGIN + 1
    letter = owner.post(url, json={'page': _page_jpeg(), 'paper': 'letter'})
    assert _page_size(letter.data) == (792, 612)
    portrait = owner.post(url, json={'page': _page_jpeg(1131, 1600), 'paper': 'a4'})
    assert _page_size(portrait.data) == (595, 842)
    assert owner.post(url, json={'page': 'data:text/html;base64,PHNjcmlwdD4=', 'paper': 'a4'}).status_code == 400
    assert owner.post(url, json={}).status_code == 400
    assert d['clients']['other'].post(url, json={'page': _page_jpeg()}).status_code == 403


# ── UPG-543..551, 554: the page has the new tools ───────────────────────────

def test_the_designer_page_has_the_new_tools_and_fonts(site):
    d = site
    owner = d['clients']['owner']
    event_id = d['event']()
    page = owner.get(f'/certificates/events/{event_id}/designer').get_data(as_text=True)
    for act in ('remove-bg', 'erase', 'restore', 'tap-remove', 'erase-reset', 'eyedropper', 'theme-from-logo',
                'theme-apply', 'add-colour', 'text-kn', 'text-hi', 'signature', 'qr', 'vignette', 'star', 'ribbon',
                'badge', 'corners', 'divider', 'align', 'distribute', 'front', 'back', 'lock', 'zoom-in', 'zoom-out',
                'zoom-fit', 'snap', 'guides', 'versions', 'export-png', 'export-pdf', 'help', 'tool-done'):
        assert f'data-act="{act}"' in page, act
    for hook in ('data-eraser-size', 'data-brush-soft', 'data-bg-tolerance', 'data-logo-palette', 'data-swatches',
                 'data-tab-panel="templates"', 'data-help', 'data-hints', 'data-restore', 'data-step="4"',
                 'data-issue-link', 'data-saved-at', 'data-page-grad', 'data-fill-mode'):
        assert hook in page, hook
    assert len(re.findall(r'data-act="template" data-template="', page)) == 11                 # 10 designs and blank
    for field in ('event', 'date'):
        assert f'data-act="placeholder" data-field="{field}"' in page
    assert '<script>' not in page.split('id="cdz"', 1)[1]                                      # nothing inline
    js = owner.get('/static/js/pages/certificates__designer.js').get_data(as_text=True)
    assert "'Noto Sans Kannada': 'NotoSansKannada'" in js and '/static/fonts/certificate/' in js
    for font in ('NotoSans-Regular', 'NotoSansKannada-Bold', 'NotoSansDevanagari-Regular'):
        resp = owner.get(f'/static/fonts/certificate/{font}.ttf')
        assert resp.status_code == 200 and len(resp.data) > 10_000
        resp.close()
