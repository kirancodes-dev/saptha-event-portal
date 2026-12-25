"""
tests/test_certificate_signature_pad.py — UPG-814: a signature as only its ink.
A photo of one on paper loses the paper, whatever the light was; it can be
rubbed out, brought back or drawn; who signs is added, changed, put in order and
removed from the event's page and from the editor; the check says when a
signature or a logo can't be seen on the page. In headless Chromium against the
real portal where a person does it by hand (tests/test_phone_journey.py).
"""
import base64
import io

import pytest
from PIL import Image, ImageDraw, ImageFilter

import services_signatories as sigs
from certstudio import checks, document
from tests.headless import chromium, live_server
from tests.test_certificate_issuing import site  # noqa: F401  (a fixture)
from tests.test_certificate_signatories import signature
from tests.test_certificate_studio_layers import Editor
from tests.test_phone_journey import _login_in_browser, _routes

LINE = [(400, 700), (520, 420), (600, 760), (700, 500), (820, 720), (900, 560), (1040, 690), (1200, 540), (1420, 640)]
CLEAN = '/certificates/studio/signature'


def photo(paper=(236, 232, 224), dark=0.6, table=None, ink=(28, 38, 110)):
    """A signature on a sheet, darker towards one corner, perhaps on a table."""
    image = Image.new('RGB', (1800, 1200), paper)
    ImageDraw.Draw(image).line(LINE, fill=ink, width=14, joint='curve')
    dim = image.point(lambda v: int(v * dark))
    image = Image.composite(image, dim, Image.linear_gradient('L').rotate(90).resize(image.size))
    if table:
        whole = Image.new('RGB', (2200, 1600), table)
        whole.paste(image, (200, 200))
        image = whole
    out = io.BytesIO()
    image.filter(ImageFilter.GaussianBlur(1.4)).save(out, 'JPEG', quality=88)
    return out.getvalue()


def _picture(data):
    return Image.open(io.BytesIO(data)).convert('RGBA')


def _clean(client, data, **fields):
    return client.post(CLEAN, data=dict(fields, file=(io.BytesIO(data), 'photo.jpg')), content_type='multipart/form-data')


# ── Criterion 1: the paper goes, the ink stays ──────────────────────────────

@pytest.mark.parametrize('case', [{}, {'dark': 0.45}, {'paper': (205, 222, 240)}, {'table': (74, 46, 30)}, {'ink': (120, 120, 126)}])
def test_a_photo_of_a_signature_loses_its_paper(case):
    made = _picture(sigs.clean_signature(photo(**case), trim=False))
    alpha, k = made.getchannel('A'), made.width / (2200 if 'table' in case else 1800)
    off = 200 if 'table' in case else 0
    seen = alpha.point(lambda v: 255 if v > 90 else 0).histogram()[255] / (made.width * made.height)
    assert 0.008 < seen < 0.03                                                  # the line, and nothing of the paper or the table
    for x, y in LINE[1:-1]:
        spot = [int((n + off) * k) for n in (x, y)]
        assert alpha.crop((spot[0] - 6, spot[1] - 6, spot[0] + 6, spot[1] + 6)).getextrema()[1] > 200, (x, y)
    assert all(alpha.getpixel(p) == 0 for p in ((2, 2), (made.width - 3, 2), (2, made.height - 3), (made.width - 3, made.height - 3)))


def test_the_strength_decides_how_much_goes_and_a_clear_picture_keeps_its_colours():
    faint = photo(ink=(196, 192, 190))
    weak, strong = (_picture(sigs.clean_signature(faint, n, trim=False)).getchannel('A').histogram() for n in (15, 60))
    assert sum(weak[90:]) > sum(strong[90:])
    own = Image.new('RGBA', (400, 160), (0, 0, 0, 0))
    ImageDraw.Draw(own).line([(30, 120), (200, 30), (370, 120)], fill=(170, 20, 30, 255), width=9)
    out = io.BytesIO()
    own.save(out, 'PNG')
    kept = _picture(sigs.process_signature(out.getvalue()))
    assert kept.getpixel((kept.width // 2, 4))[:3] == (170, 20, 30)


# ── Criterion 2: the addresses ──────────────────────────────────────────────

def test_the_addresses_clean_add_change_order_and_remove(site):  # noqa: F811
    d, event_id = site, site['event']()
    owner, root = d['owner'], f'/certificates/studio/signs/{event_id}'
    answer = _clean(owner, photo())
    assert answer.status_code == 200 and answer.mimetype == 'image/png' and 'no-store' in answer.headers['Cache-Control']
    assert _picture(answer.data).size == (1600, 1067)                           # as large as the photo: the eraser is laid over it
    assert _clean(owner, b'not a picture').status_code == 400
    assert 'PNG or JPG' in _clean(owner, b'not a picture').get_json()['error']

    [first] = sigs.listing(d['db'], event_id)
    given = {'name': 'Prof. B', 'title': 'Dean', 'signature': (io.BytesIO(signature()), 's.png')}
    signs = owner.post(root, data=given, content_type='multipart/form-data').get_json()['signs']
    assert [s['name'] for s in signs] == ['Dr. A. Kumar', 'Prof. B']
    old = signs[0]['image']
    signs = owner.post(f"{root}/{first['id']}", data={'name': 'Dr. Asha Kumar', 'title': 'Principal',
                       'signature': (io.BytesIO(signature(ink=(150, 0, 0))), 's.png')}, content_type='multipart/form-data').get_json()['signs']
    assert signs[0]['name'] == 'Dr. Asha Kumar' and signs[0]['image'] != old     # another address, so no old picture is shown
    assert owner.get(signs[0]['image']).status_code == 200
    signs = owner.post(f"{root}/{first['id']}", data={'name': 'Dr. Asha Kumar', 'title': 'Director'}).get_json()['signs']
    assert signs[0]['title'] == 'Director' and signs[0]['image']                 # without a new picture the old one stays
    signs = owner.post(f'{root}/order', json={'ids': [s['id'] for s in reversed(signs)]}).get_json()['signs']
    assert [s['name'] for s in signs] == ['Prof. B', 'Dr. Asha Kumar']
    signs = owner.post(f"{root}/{first['id']}/delete").get_json()['signs']
    assert [s['name'] for s in signs] == ['Prof. B']
    assert owner.post(root, data={'name': 'X', 'title': ''}).status_code == 400

    # Somebody else's event
    other = d['other']
    for path, body in ((root, given), (f"{root}/{signs[0]['id']}", {'name': 'Me'}), (f"{root}/{signs[0]['id']}/delete", {}), (f'{root}/order', {})):
        body = {k: v for k, v in body.items() if k != 'signature'}
        assert other.post(path, data=body).status_code in (403, 404), path
    assert [s['name'] for s in sigs.listing(d['db'], event_id)] == ['Prof. B']


def test_a_certificate_already_made_keeps_the_signature_it_had(site):  # noqa: F811
    d, event_id = site, site['event']()
    [one] = sigs.listing(d['db'], event_id)
    before = sigs.image_bytes([one])
    sigs.change(d['db'], event_id, one['id'], image=signature(ink=(150, 0, 0)))
    [now] = sigs.listing(d['db'], event_id)
    assert now['image_key'] != one['image_key'] and sigs.image_bytes([one]) == before


# ── Criterion 3: by hand ────────────────────────────────────────────────────

INK = """() => { const c = document.querySelector('.sp-view'), x = c.getContext('2d'), d = x.getImageData(0, 0, c.width, c.height).data;
    let n = 0; for (let i = 0; i < d.length; i += 4) if (d[i] + d[i + 1] + d[i + 2] < 330) n += 1; return n; }"""


def _draw(tab, *points):
    box = tab.locator('.sp-view').bounding_box()
    for n, (x, y) in enumerate(points):
        tab.mouse.move(box['x'] + box['width'] * x, box['y'] + box['height'] * y, steps=8)
        if not n:
            tab.mouse.down()
    tab.mouse.up()
    tab.mouse.move(1, 1)
    tab.wait_for_timeout(80)


def _field(tab):
    """What the form would send as the signature."""
    return base64.b64decode(tab.evaluate("""async () => { const file = document.querySelector('#sig-file').files[0];
        return (await SignaturePad.address(file)).split(',')[1]; }"""))


def test_on_the_events_page_a_photo_is_cleaned_and_a_signature_drawn_and_changed(site):  # noqa: F811
    d, event_id, errors = site, site['event'](), []
    p, browser = chromium()
    try:
        with live_server(d['app']) as server:
            context = browser.new_context(viewport={'width': 1280, 'height': 860}, service_workers='block')
            _routes(context, server.url)
            tab = context.new_page()
            tab.set_default_timeout(8000)
            tab.on('pageerror', lambda e: errors.append(str(e)))
            tab.on('console', lambda m: 'Content Security Policy' in m.text and errors.append(m.text))
            _login_in_browser(tab, server.url, d['people']['owner'], 'ClubSPOC')
            tab.goto(f'{server.url}/certificates/events/{event_id}')

            # A photo: its paper is gone at once, and it could be added as it is
            tab.set_input_files('#sig-file', {'name': 'IMG_7.jpg', 'mimeType': 'image/jpeg', 'buffer': photo()})
            tab.wait_for_selector('.ci-sign__look')
            assert tab.locator('.sp').count() == 0
            assert _picture(_field(tab)).getpixel((0, 0))[3] == 0

            # Or opened: part of it rubbed out, brought back, undone
            tab.get_by_role('button', name='Rub out or change').click()
            tab.wait_for_selector('.sp[data-state="photo"]')
            tab.wait_for_timeout(200)
            whole = tab.evaluate(INK)
            assert whole > 1000
            tab.click('[data-tool="erase"]')
            _draw(tab, (0.15, 0.25), (0.45, 0.5), (0.15, 0.7))
            less = tab.evaluate(INK)
            assert less < whole * 0.95
            tab.click('[data-tool="back"]')
            _draw(tab, (0.15, 0.25), (0.45, 0.5), (0.15, 0.7))
            assert tab.evaluate(INK) > less
            tab.get_by_role('button', name='Undo').click()
            tab.get_by_role('button', name='Undo').click()
            tab.wait_for_timeout(80)
            assert tab.evaluate(INK) == pytest.approx(whole, rel=0.02)
            tab.click('[data-act="signature-done"]')
            tab.wait_for_selector('.ci-sign__look')
            tab.fill('#sig-name', 'Prof. Photo')
            tab.fill('#sig-title', 'Dean')
            tab.locator('[data-add-signer]').get_by_role('button', name='Add', exact=True).click()
            tab.wait_for_load_state('networkidle')
            assert [s['name'] for s in sigs.listing(d['db'], event_id)] == ['Dr. A. Kumar', 'Prof. Photo']
            kept = _picture(next(iter(sigs.image_bytes(sigs.listing(d['db'], event_id)[1:]).values())))
            assert kept.getpixel((0, 0))[3] == 0 and kept.width <= 600 and kept.height <= 200

            # What isn't a picture is said under the field
            tab.set_input_files('#sig-file', {'name': 'notes.png', 'mimeType': 'image/png', 'buffer': b'no picture'})
            tab.wait_for_selector('.ci-sign__under .ci-wrong')
            assert 'could not be opened as a picture' in tab.locator('.ci-sign__under').inner_text()

            # A photo too large for the form, with "Add" pressed before its paper is gone: it waits, and is added
            tab.fill('#sig-name', 'Prof. Quick')
            tab.fill('#sig-title', 'Head')
            large = photo() + bytes(1_500_000)
            tab.set_input_files('#sig-file', {'name': 'IMG_8.jpg', 'mimeType': 'image/jpeg', 'buffer': large})
            with tab.expect_navigation():
                tab.locator('[data-add-signer]').get_by_role('button', name='Add', exact=True).click()
            assert [s['name'] for s in sigs.listing(d['db'], event_id)][2:] == ['Prof. Quick']

            # Drawn by hand in place of the first person's; leaving asks once more
            tab.locator('[data-change-signer]').first.click()
            tab.get_by_role('button', name='Draw it here').last.click()
            tab.wait_for_selector('.sp[data-state="draw"]')
            assert tab.locator('[data-act="signature-done"]').is_disabled()
            _draw(tab, (0.2, 0.6), (0.4, 0.3), (0.5, 0.7), (0.8, 0.4))
            tab.keyboard.press('Escape')
            assert tab.locator('.sp').count() == 1 and 'once more' in tab.locator('.sp-note').inner_text()
            tab.click('[data-act="signature-done"]')
            tab.wait_for_selector('.sp', state='detached')
            old = sigs.listing(d['db'], event_id)[0]['image_key']
            with tab.expect_navigation():
                tab.locator('.sp-small').get_by_role('button', name='Save').click()
            assert sigs.listing(d['db'], event_id)[0]['image_key'] != old
        assert errors == []
    finally:
        browser.close()
        p.stop()


def test_without_a_mouse_a_signature_is_drawn_with_the_arrow_keys(site):  # noqa: F811
    with Editor(site) as e:
        e.open('uploads')
        e.tab.get_by_role('button', name='Draw a signature').click()
        e.tab.wait_for_selector('.sp[data-state="start"], .sp[data-state="draw"]')
        e.tab.wait_for_selector('.sp[data-state="draw"]')
        e.tab.locator('.sp-view').focus()
        for key in (' ', *['Shift+ArrowRight'] * 5, *['Shift+ArrowUp'] * 2, ' '):
            e.tab.keyboard.press(key)
        e.tab.click('[data-act="signature-done"]')
        e.until("CertStudio.state.doc.items.some(i => String(i.src).startsWith('asset:'))")
        assert not e.errors


@pytest.mark.parametrize('phone', [False, True])
def test_a_stroke_is_never_cut_off_inside_the_window(site, phone):  # noqa: F811
    """A signature may go far above and below its line: the sheet is as large as the window."""
    dark = """(y => { const c = document.querySelector('.sp-view'), d = c.getContext('2d').getImageData(0, Math.round(c.height * y) - 6, c.width, 12).data;
        let n = 0; for (let i = 0; i < d.length; i += 4) if (d[i] + d[i + 1] + d[i + 2] < 600) n += 1; return n; })"""
    with Editor(site, phone) as e:
        e.js("CertStudio.state.change('White', () => { CertStudio.state.doc.bg = '#ffffff'; })")
        e.open('uploads')
        e.tab.get_by_role('button', name='Draw a signature').click()
        e.tab.wait_for_selector('.sp[data-state="draw"]')
        # On a white certificate "White" would be the same button twice
        assert e.tab.locator('.sp [data-page]').all_inner_texts() == ['Certificate', 'Dark']
        assert e.tab.locator('.sp [data-page][aria-pressed="true"]').count() == 1
        _draw(e.tab, (0.1, 0.05), (0.4, 0.95), (0.7, 0.05), (0.9, 0.95))
        for y in (0.08, 0.5, 0.92):
            assert e.js(f'{dark}({y})') > 10, y
        e.tab.click('[data-act="signature-done"]')
        e.until("CertStudio.state.doc.items.some(i => String(i.src).startsWith('asset:'))")
        assert not e.errors


@pytest.mark.parametrize('phone', [False, True])
def test_who_signs_is_changed_inside_the_editor(site, phone):  # noqa: F811
    with Editor(site, phone) as e:
        tab = e.tab
        event_id = e.js('CertStudio.data.event.id')
        e.js("CertStudio.state.pick([CertStudio.state.doc.items.find(i => i.t === 'signs').id])")
        tab.locator('[data-toolbar]').get_by_role('button', name='Who signs').click()
        tab.get_by_role('button', name='Add who signs').click()
        tab.wait_for_selector('.sp-small')
        assert tab.locator('.sp-small').count() == 1
        tab.locator('.sp-small input').nth(0).fill('Prof. Ravi')
        tab.locator('.sp-small input').nth(1).fill('Dean')
        tab.locator('.sp-small').get_by_role('button', name='Save').click()
        assert 'Add the signature' in tab.locator('.sp-small [role="alert"]').inner_text()
        tab.locator('.sp-small').get_by_role('button', name='Draw it here').click()
        tab.wait_for_selector('.sp[data-state="draw"]')
        _draw(tab, (0.2, 0.6), (0.4, 0.3), (0.5, 0.7), (0.8, 0.4))
        tab.click('[data-act="signature-done"]')
        tab.locator('.sp-small').get_by_role('button', name='Save').click()
        e.until('CertStudio.data.signs.length === 2')
        assert [s['name'] for s in sigs.listing(e.d['db'], event_id)] == ['Dr. A. Kumar', 'Prof. Ravi']
        e.until("document.querySelector('[data-paper]').textContent.replace(/\\s/g, '').includes('Prof.Ravi')")
        tab.get_by_role('button', name='Put Prof. Ravi before').click()
        e.until("CertStudio.data.signs[0].name === 'Prof. Ravi'")
        tab.get_by_role('button', name='Remove Prof. Ravi').click()
        tab.locator('.cs-dialog').get_by_role('button', name='Remove').click()
        e.until('CertStudio.data.signs.length === 1')
        assert not e.errors


# ── Criterion 4: what can't be seen is told ─────────────────────────────────

def _design(**more):
    doc = document.clean({'items': [
        {'t': 'text', 'text': '{{name}} {{event}} {{number}}', 'x': 100, 'y': 200, 'w': 640, 'h': 60, 'size': 30},
        {'t': 'signs', 'x': 60, 'y': 440, 'w': 500, 'h': 110}, {'t': 'qr', 'x': 700, 'y': 450, 'w': 90, 'h': 90},
        *more.pop('items', [])], **more})
    return doc


def _signer(colour):
    image = Image.new('RGBA', (600, 200), (0, 0, 0, 0))
    ImageDraw.Draw(image).line([(20, 160), (200, 30), (330, 170), (580, 60)], fill=colour, width=12)
    out = io.BytesIO()
    image.save(out, 'PNG')
    return out.getvalue()


def test_the_check_names_a_signature_or_logo_nobody_can_see():
    def told(doc, ink, **more):
        people = [{'name': 'Kiran', 'title': 'Principal', 'image': _signer(ink), 'ar': 3.0}]
        return [p['text'] for p in checks.problems(doc, people=people, **more) if 'can hardly be seen' in p['text']]
    cream = _design(bg='#fbf4e4')
    assert told(cream, (255, 255, 255, 255)) == ['The signature of Kiran can hardly be seen on this page. Change it to a signature in dark ink.']
    assert told(cream, (20, 40, 120, 255)) == []

    # The university's logo for dark pages on a white one, and the other way round
    def logo(src, bg):
        return _design(bg=bg, items=[{'t': 'image', 'src': src, 'x': 300, 'y': 40, 'w': 240, 'h': 70, 'nm': 'Logo'}])
    assert any(t.startswith('“Logo” can hardly') for t in told(logo('logo-light', '#ffffff'), (20, 40, 120, 255)))
    assert not any('Logo' in t for t in told(logo('logo', '#ffffff'), (20, 40, 120, 255)))
    assert any('Logo' in t for t in told(logo('logo', '#0b1f5c'), (20, 40, 120, 255)))
    assert not any('Logo' in t for t in told(logo('logo-light', '#0b1f5c'), (20, 40, 120, 255)))
    own = _design(bg='#fbf4e4', items=[{'t': 'image', 'src': 'asset:' + 'a' * 32, 'x': 300, 'y': 40, 'w': 240, 'h': 80, 'ar': 3, 'nm': 'Club'}])
    src = own['items'][-1]['src'][6:]
    assert any('“Club”' in t for t in told(own, (20, 40, 120, 255), pictures={src: _signer((255, 255, 255, 255))}))
    assert not any('“Club”' in t for t in told(own, (20, 40, 120, 255), pictures={src: _signer((160, 30, 40, 255))}))
