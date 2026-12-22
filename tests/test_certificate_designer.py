"""
tests/test_certificate_designer.py — UPG-532: the certificate designer.

The organiser builds the certificate in the portal (Fabric.js 5.3.0, vendored
with its MIT licence; no Canva). Save sends the page as one A4 image without
the placeholders, where each placeholder sits, and the editable layout. The
design then works exactly like an uploaded one: the name is printed where the
Name placeholder was, and certificates are issued in bulk the usual way.
"""
import base64
import io
import json
import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest

import services_certificate_design as design
from tests import test_spoc_waitlist as _wl
from tests.test_integration_flow import _login, _unique, _user

host = _wl.host
ROOT = Path(__file__).resolve().parent.parent


def _page_jpeg(w=1600, h=1131):
    from PIL import Image
    buf = io.BytesIO()
    Image.new('RGB', (w, h), (250, 247, 235)).save(buf, format='JPEG')
    return 'data:image/jpeg;base64,' + base64.b64encode(buf.getvalue()).decode()


BOXES = {'name': {'left': 224.6, 'top': 333.48, 'width': 674.8, 'height': 50.72, 'fontSize': 44,
                  'fill': '#1f2a44', 'textAlign': 'center', 'fontWeight': 'bold'},
         'team': {'left': 321, 'top': 385.2, 'width': 481, 'height': 23.6, 'fontSize': 20,
                  'fill': '#1f2a44', 'textAlign': 'center', 'fontWeight': 'normal'}}


def test_placeholder_boxes_become_page_percentages_and_points():
    form = design.boxes_to_form(BOXES, 1123, 'landscape')
    assert form['name_x'] == 20.0 and form['name_w'] == 60.09
    assert form['name_y'] == 45.19              # the box's centre line, as certificate_pdf reads it
    assert form['name_size'] == 33.0            # 44 px on a 1123 px page = 33 pt on 842 pt
    assert form['name_bold'] == '1' and form['team_on'] == '1' and form['team_bold'] == ''
    fields = design.parse_fields(form)
    assert fields['team']['on'] and not fields['usn']['on']


def test_save_from_the_designer_makes_the_events_design(host):
    h = host
    event_id = h['event'](title='Designer Fest')
    resp = h['owner'].get(f'/certificates/events/{event_id}/designer/layout.json')
    assert resp.status_code == 404                       # nothing saved yet
    payload = {'page': _page_jpeg(), 'boxes': BOXES, 'canvasWidth': 1123, 'qrCorner': 'bl',
               'layout': {'orientation': 'landscape', 'canvas': {'objects': [{'type': 'textbox', 'text': 'CERTIFICATE'}]}}}
    resp = h['owner'].post(f'/certificates/events/{event_id}/designer', json=payload)
    assert resp.status_code == 200 and resp.get_json()['ok']
    ev = h['db'].collection('events').document(event_id).get().to_dict()
    saved = ev['cert_design']
    assert saved['filename'] == 'Made in the portal designer' and saved['orientation'] == 'landscape'
    assert saved['fields']['name']['y'] == 45.19 and saved['fields']['team']['on']
    assert saved['qr'] == {'corner': 'bl'}
    # The layout opens again as it was left
    layout = h['owner'].get(f'/certificates/events/{event_id}/designer/layout.json')
    assert layout.status_code == 200 and layout.get_json()['canvas']['objects'][0]['text'] == 'CERTIFICATE'
    assert 'no-store' in layout.headers['Cache-Control']
    # The preview prints a real name on it, as bulk issuing will
    preview = h['owner'].get(f'/certificates/events/{event_id}/preview.png')
    assert preview.status_code == 200 and preview.mimetype == 'image/png'


def test_save_needs_the_name_placeholder_and_a_real_image(host):
    h = host
    event_id = h['event']()
    no_name = h['owner'].post(f'/certificates/events/{event_id}/designer',
                              json={'page': _page_jpeg(), 'boxes': {'team': BOXES['team']}, 'canvasWidth': 1123})
    assert no_name.status_code == 400 and 'Name placeholder' in no_name.get_json()['error']
    bad = h['owner'].post(f'/certificates/events/{event_id}/designer',
                          json={'page': 'data:text/html;base64,PHNjcmlwdD4=', 'boxes': BOXES, 'canvasWidth': 1123})
    assert bad.status_code == 400
    # Not A4: the same check as an upload
    wrong = h['owner'].post(f'/certificates/events/{event_id}/designer',
                            json={'page': _page_jpeg(1000, 1000), 'boxes': BOXES, 'canvasWidth': 1123})
    assert wrong.status_code == 400 and 'A4' in wrong.get_json()['error']
    assert not (h['db'].collection('events').document(event_id).get().to_dict() or {}).get('cert_design')


def test_only_the_events_organisers_use_the_designer(host, real_app):
    h = host
    event_id = h['event']()
    flask_app, db = real_app
    other = f"{_unique('spoc')}@snpsu.edu.in"
    _user(db, other, 'ClubSPOC')
    stranger = _login(flask_app, other, 'ClubSPOC')
    assert stranger.get(f'/certificates/events/{event_id}/designer').status_code == 403
    assert stranger.post(f'/certificates/events/{event_id}/designer',
                         json={'page': _page_jpeg(), 'boxes': BOXES, 'canvasWidth': 1123}).status_code == 403
    page = h['owner'].get(f'/certificates/events/{event_id}/designer').get_data(as_text=True)
    assert '/static/vendor/fabric/fabric-5.3.0.min.js' in page
    assert '/static/js/pages/certificates__designer.js' in page
    for act in ('text', 'placeholder', 'rect', 'frame', 'crop', 'erase', 'group', 'ungroup', 'undo', 'redo', 'preview', 'save'):
        assert f'data-act="{act}"' in page, act
    assert 'data-layers' in page and 'data-shadow' in page and 'data-filter="Grayscale"' in page
    manage = h['owner'].get(f'/certificates/events/{event_id}').get_data(as_text=True)
    assert f'href="/certificates/events/{event_id}/designer"' in manage


def test_fabric_is_vendored_with_its_licence():
    lib = ROOT / 'static/vendor/fabric/fabric-5.3.0.min.js'
    assert lib.stat().st_size > 300_000
    assert 'MIT' in (ROOT / 'static/vendor/fabric/LICENSE').read_text()
    js = (ROOT / 'static/js/pages/certificates__designer.js').read_text()
    assert 'eval(' not in js and 'innerHTML' not in js


def _has_jsdom():
    if not shutil.which('node'):
        return False
    try:
        subprocess.run(['node', '-e', "require('jsdom');require('canvas')"], check=True, capture_output=True, timeout=30)
        return True
    except Exception:
        return False


@pytest.mark.skipif(not _has_jsdom(), reason='needs node with jsdom and canvas on NODE_PATH')
def test_the_editor_works_in_a_browser_page(host, tmp_path):
    """Drives the real editor in jsdom and sends what it saves to the server."""
    h = host
    event_id = h['event'](title='Designer Fest')
    h['register'](event_id, team_name='Kiran Riders')
    page = tmp_path / 'page.html'
    out = tmp_path / 'payload.json'
    page.write_text(h['owner'].get(f'/certificates/events/{event_id}/designer').get_data(as_text=True))
    run = subprocess.run(['node', str(ROOT / 'tests/js/designer_smoke.js'), str(page), str(out)],
                         capture_output=True, text=True, timeout=120, env=dict(os.environ))
    log = run.stdout
    # 13 since UPG-547: the templates carry the QR code too
    assert 'objects after classic 13' in log, log + run.stderr[-2000:]
    assert 'filters [ \'Grayscale\' ]' in log and 'shadow true' in log and 'merged group' in log
    assert 'preview label 1 of' in log
    payload = json.loads(out.read_text())
    assert set(payload['boxes']) == {'name', 'team'}
    # UPG-543..556: logo clean-up, the logo's colours, arrange, templates, the QR code
    assert 'bg removed true true' in log and 'palette chips 2' in log
    assert 'logo colours ["#1d4ed8","#e0a800"]' in log
    assert 'tool restore bar shown true' in log and 'restored corner true' in log and 'erased middle true' in log
    assert 'tool after done null' in log and 'theme primary #1d4ed8' in log
    assert 'aligned tops 100,100,100' in log
    gaps = re.search(r'spread gaps (-?\d+) (-?\d+)', log)
    assert gaps and abs(int(gaps.group(1)) - int(gaps.group(2))) <= 1
    templates = re.search(r'templates (.*)', log).group(1).split()
    assert len(templates) == 10 and all(t.endswith(':name+qr') for t in templates), templates
    assert payload['qrBox'] == {'x': 5.34, 'y': 75.57, 'size': 7.36}
    assert 'Saved at' in log and 'issue link /x false' in log
    resp = h['owner'].post(f'/certificates/events/{event_id}/designer', json=payload)
    assert resp.status_code == 200, resp.get_json()
