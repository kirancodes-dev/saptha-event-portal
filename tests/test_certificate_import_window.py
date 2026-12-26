"""
tests/test_certificate_import_window.py — UPG-815: the window "Open your own
design" in the certificate studio, in headless Chromium against the real portal.
A file is chosen or dropped, looked at, opened, changed, saved and printed, on a
computer and on a phone. Nothing leaves this computer (tests/test_phone_journey.py).
"""
import base64
import json

import pytest

from services_pdf_read import open_pdf
from tests import made_pptx as made
from tests.test_certificate_import import png
from tests.test_certificate_issuing import site  # noqa: F401  (a fixture)
from tests.test_certificate_studio_layers import Editor

TEXTS = "CertStudio.state.doc.items.filter(i => i.t === 'text').map(i => i.text)"


def club(*more):
    rows = (('Certificate of Honour', 80, 34), ('proudly presented to', 170, 16), ('YOUR NAME', 220, 40), ('for the drama evening', 300, 16)) + more
    slide = made.shape('rect', 0, 0, 842, 30, '7A1F2B') + made.picture('rId9', 60, 440, 120, 80) + ''.join(
        made.shape('rect', 120, y, 602, 44, '', text=made.words(text, size, al='ctr', font='Montserrat')) for text, y, size in rows)
    return made.deck(slide, made.shape('rect', 100, 100, 600, 60, '', text=made.words('The second page', 24)),
                     media={'a.png': png()}, links=[('rId9', 'image', '../media/a.png')])


def choose(e, data, name='Drama club.pptx'):
    e.tab.set_input_files('[data-bring-file]', {'name': name, 'mimeType': 'application/octet-stream', 'buffer': data})


def opened(e):
    e.tab.click('[data-act="bring-open"]')
    e.tab.wait_for_selector('[data-bring]', state='detached')


@pytest.mark.parametrize('phone', [False, True], ids=['computer', 'phone'])
def test_an_own_design_is_opened_changed_saved_and_printed(site, phone):  # noqa: F811
    with Editor(site, phone=phone) as e:
        e.open('templates')
        e.tab.click('.cs-own')
        e.tab.wait_for_selector('[data-bring]')
        assert e.js("document.activeElement.matches('[data-bring-file]')")          # the keyboard starts at the file, not at Close
        choose(e, club())
        e.tab.wait_for_selector('.cs-bring__look img')
        assert e.js("document.querySelector('[data-bring]').scrollWidth <= document.querySelector('[data-bring]').clientWidth + 1")
        # The name was found; the event's words are chosen by hand
        assert e.js("document.querySelector('[data-bring-name]').hidden")
        e.js("document.querySelectorAll('.cs-bring__more').forEach(d => { d.open = true })")
        e.tab.select_option('.cs-bring select[aria-label*="drama evening"]', value='event')
        if not phone:                                                                # another page and back
            e.tab.click('[aria-label="The next page"]')
            e.tab.wait_for_selector('.cs-bring__pages >> text=Page 2 of 2')
            e.tab.click('[aria-label="The page before"]')
            e.tab.wait_for_selector('.cs-bring__pages >> text=Page 1 of 2')
            e.js("document.querySelectorAll('.cs-bring__more').forEach(d => { d.open = true })")
            e.tab.select_option('.cs-bring select[aria-label*="drama evening"]', value='event')
        opened(e)
        texts = e.js(TEXTS)
        assert '{{name}}' in texts and '{{event}}' in texts and 'proudly presented to' in texts
        assert e.js("CertStudio.state.doc.items.filter(i => i.t === 'qr').length") == 1 and e.js('CertStudio.save.name') == 'Drama club'
        # A word is changed, the design saved, and printed as it is
        e.js("""(() => { const S = CertStudio.state, i = S.doc.items.find(i => i.text === 'proudly presented to');
            S.change('Words', () => { i.text = 'with great joy to'; }); })()""")
        assert e.js('CertStudio.save.now().then(() => Boolean(CertStudio.save.id))')
        design = e.js('CertStudio.save.id')
        kept = site['owner'].get(f'/certificates/studio/designs/{design}').get_json()
        assert 'with great joy to' in json.dumps(kept)
        printed = e.js("""CertStudio.postFile(CertStudio.data.urls.proof, {doc: CertStudio.state.doc, name: 'x'}).then(r => r.arrayBuffer())
            .then(b => { let s = ''; new Uint8Array(b).forEach(n => { s += String.fromCharCode(n); }); return btoa(s); })""")
        with open_pdf(base64.b64decode(printed)) as pages:
            said = pages[0].get_textpage().get_text_range()
        assert 'with great joy to' in said and 'YOUR NAME' not in said
        assert not e.errors


def test_a_dropped_design_can_be_added_to_the_page(site):  # noqa: F811
    with Editor(site) as e:
        before = e.js('CertStudio.state.doc.items.length')
        data = base64.b64encode(club()).decode()
        e.js(f"""(() => {{ const files = new DataTransfer(), raw = Uint8Array.from(atob('{data}'), c => c.charCodeAt(0));
            files.items.add(new File([raw], 'Club.pptx'));
            const at = document.querySelector('.cs-stage, [data-stage]');
            ['dragenter', 'dragover', 'drop'].forEach(n => at.dispatchEvent(new DragEvent(n, {{bubbles: true, cancelable: true, dataTransfer: files}}))); }})()""")
        e.tab.wait_for_selector('.cs-bring__look img')
        e.tab.click('[data-act="bring-add"]')
        e.tab.wait_for_selector('[data-bring]', state='detached')
        assert e.js('CertStudio.state.doc.items.length') > before + 4
        assert e.js("CertStudio.state.doc.items.filter(i => i.t === 'qr').length") == 1
        assert e.js("new Set(CertStudio.state.doc.items.slice(-5).map(i => i.g)).size") == 1       # it moves as one
        e.js('CertStudio.act.undo()')
        assert e.js('CertStudio.state.doc.items.length') == before and not e.errors


def test_other_files_are_answered_and_a_design_file_comes_back(site):  # noqa: F811
    with Editor(site) as e:
        e.js('CertStudio.act.bring()')
        e.tab.wait_for_selector('[data-bring]')
        choose(e, b'8BPS' + b'\0' * 50, 'design.psd')
        e.tab.wait_for_selector('.cs-bring__problem')
        assert 'Photoshop' in e.tab.inner_text('.cs-bring__problem') and 'PDF' in e.tab.inner_text('.cs-bring__problem')
        e.tab.keyboard.press('Escape')
        e.tab.wait_for_selector('[data-bring]', state='detached')
        was = e.js('JSON.stringify(CertStudio.state.doc.items.map(i => [i.t, i.x, i.y, i.text]))')
        with e.tab.expect_download() as got:
            e.js("CertStudio.act['export-design']()")
        assert got.value.suggested_filename.endswith('.design.json')
        data = open(got.value.path(), 'rb').read()
        e.js("CertStudio.state.change('Empty', () => { CertStudio.state.doc.items = []; })")
        e.js('CertStudio.act.bring()')
        choose(e, data, 'kept.json')
        e.tab.wait_for_selector('.cs-bring__look img')
        opened(e)
        assert e.js('JSON.stringify(CertStudio.state.doc.items.map(i => [i.t, i.x, i.y, i.text]))') == was and not e.errors


def test_the_main_button_can_be_read_in_both_looks(site):  # noqa: F811
    """Also with the mouse on it: in the dark look it once turned dark behind dark words."""
    with Editor(site) as e:
        for look in ('light', 'dark'):
            e.js(f"document.documentElement.setAttribute('data-theme', '{look}')")
            e.js('CertStudio.act.bring()')
            choose(e, club())
            e.tab.wait_for_selector('.cs-bring__look img')
            for over in (False, True):
                e.tab.hover('[data-act="bring-open"]') if over else e.tab.mouse.move(2, 2)
                e.tab.wait_for_timeout(350)
                rate = e.js("""(() => { const s = getComputedStyle(document.querySelector('[data-act="bring-open"]'));
                    const light = c => c.match(/[\\d.]+/g).slice(0, 3).map(v => v / 255).map(v => v <= 0.04045 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4)
                        .reduce((sum, v, i) => sum + v * [0.2126, 0.7152, 0.0722][i], 0);
                    const [a, b] = [light(s.color), light(s.backgroundColor)].sort((x, y) => y - x); return (a + 0.05) / (b + 0.05); })()""")
                assert rate >= 4.5, (look, over, rate)
            e.tab.keyboard.press('Escape')
            e.tab.wait_for_selector('[data-bring]', state='detached')
        assert not e.errors
