"""
tests/test_apple_devices.py — UPG-536: SapthaEvent on iPhone, iPad and Mac
Safari, checked statically (a real device is still the final check).

  1. Every page draws edge to edge (viewport-fit=cover) and keeps clear of
     the notch and home bar; fields are 16px on iOS so Safari doesn't zoom.
  2. The home-screen icon is a 180×180 opaque PNG, linked on every page, at
     the site root and in the manifest.
  3. Every QR scanner marks its camera video playsinline (iOS needs it).
  4. Every frosted-glass effect has Safari's -webkit- form (Safari before 18).
  5. No script uses regex lookbehind (Safari before 16.4 can't parse it, and
     the whole file would fail).
"""
import glob
import io
import json
import re

from PIL import Image

ROOT = __file__.rsplit('/tests/', 1)[0]


def _read(path):
    with open(f'{ROOT}/{path}', encoding='utf-8') as fh:
        return fh.read()


def test_every_page_is_edge_to_edge_with_safe_areas_and_no_zoom_on_focus(client):
    page = client.get('/login').get_data(as_text=True)
    assert 'viewport-fit=cover' in page
    assert 'font-size: max(16px, 1em)' in page and '-webkit-touch-callout: none' in page
    assert '-webkit-text-size-adjust: 100%' in page
    css = _read('static/css/global.css')
    assert 'env(safe-area-inset-left)' in css and '.app-bar { padding-top: env(safe-area-inset-top); }' in css
    assert 'min-height: 100dvh' in css


def test_home_screen_icon_is_180_and_opaque_everywhere(client):
    page = client.get('/login').get_data(as_text=True)
    assert '<link rel="apple-touch-icon" sizes="180x180" href="/static/apple-touch-icon.png">' in page
    for path in ('/apple-touch-icon.png', '/apple-touch-icon-precomposed.png'):
        resp = client.get(path)
        assert resp.status_code == 200 and resp.mimetype == 'image/png'
        icon = Image.open(io.BytesIO(resp.data))
        assert icon.size == (180, 180) and icon.mode == 'RGB'   # iOS turns transparency black
    manifest = json.loads(_read('static/manifest.webmanifest'))
    assert {'src': '/static/apple-touch-icon.png', 'sizes': '180x180', 'type': 'image/png',
            'purpose': 'any'} in manifest['icons']


def test_every_qr_scanner_keeps_the_camera_inline_on_ios():
    scanners = [p for p in glob.glob(f'{ROOT}/templates/**/*.html', recursive=True)
                if 'html5-qrcode' in open(p, encoding='utf-8').read()]
    assert len(scanners) >= 3
    for path in scanners:
        text = open(path, encoding='utf-8').read()
        assert text.index('/static/js/ios-video.js') > text.index('html5-qrcode.min.js'), path
    js = _read('static/js/ios-video.js')
    assert 'playsinline' in js and 'video.muted = true' in js and 'MutationObserver' in js


def test_every_backdrop_filter_has_the_safari_prefix():
    files = glob.glob(f'{ROOT}/static/css/*.css') + glob.glob(f'{ROOT}/templates/**/*.html', recursive=True)
    missing = []
    for path in files:
        text = open(path, encoding='utf-8').read()
        for m in re.finditer(r'(?m)^[ \t]*backdrop-filter:', text):
            start, end = text.rfind('{', 0, m.start()), text.find('}', m.end())
            if '-webkit-backdrop-filter' not in text[start:end]:
                missing.append(f"{path.rsplit('/', 1)[-1]}:{text.count(chr(10), 0, m.start()) + 1}")
    assert not missing, missing


def test_no_script_uses_regex_lookbehind():
    scripts = [p for p in glob.glob(f'{ROOT}/static/js/**/*.js', recursive=True) if '/vendor/' not in p]
    offenders = [p for p in scripts if re.search(r'\(\?<[!=]', open(p, encoding='utf-8').read())]
    assert not offenders, offenders
