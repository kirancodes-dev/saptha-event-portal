"""
tests/test_certificate_more_fonts.py — UPG-817: the ready fonts of the
certificate editor. Each has its files, its licence and a group, prints an
Indian name, and looks the same on the screen and in print; the list shows them
all without loading one.
"""
import os
import re

import pytest

import certificate_fonts
import certificate_pdf
from certstudio import document, fonts, layout, pdf
from tests.studio_browser import Studio, difference, printed
from tests.test_certificate_issuing import site  # noqa: F401  (a fixture)
from tests.test_certificate_studio_layers import Editor

NAME = 'Śrīnivāsa Ānanya Krishṇamūrthy-Rao'
PLAIN = 'Ananya K. Krishnamurthy-Rao'
KANNADA, HINDI = 'ಶ್ರೀ ಕೃಷ್ಣಪ್ಪ ಪ್ರಮಾಣಪತ್ರ', 'श्री कृष्ण प्रमाण पत्र'
FILES = '/static/fonts/certificate/'


@pytest.fixture(scope='class')      # closed again before the editor's own browser opens: only one can be open at a time
def studio():
    with Studio() as s:
        yield s
        assert s.errors == []


def _text(key, words, **more):
    return document.clean({'bg': '#ffffff', 'items': [dict({'t': 'text', 'text': words, 'font': key, 'x': 40, 'y': 40, 'w': 760, 'h': 90,
                                                            'size': 34, 'one': 1, 'fill': '#000000'}, **more)]})


# ── Criterion 1: files, licence, group, an Indian name ──────────────────────

def test_there_are_a_hundred_more_each_with_a_group_and_words_to_find_it_by():
    assert len(certificate_fonts.MORE) >= 100
    listed = {f['key']: f for f in fonts.listing()['fonts']}
    assert set(listed) == set(certificate_pdf.FACES) >= set(certificate_fonts.MORE)
    names = [f['name'] for f in listed.values()]
    assert len(set(names)) == len(names), 'no two have one name'
    assert [f['row'] for f in listed.values()] == list(range(len(listed)))
    count = {}
    for key, font in listed.items():
        assert font['cat'] in certificate_fonts.GROUPS and font['k'].strip(), key
        count[font['cat']] = count.get(font['cat'], 0) + 1
    assert set(count) == set(certificate_fonts.GROUPS) and min(count.values()) >= 7, count


def test_every_font_file_has_its_licence_beside_it_and_none_is_left_over():
    folder = certificate_pdf.FONT_DIR
    used = {f for _label, *files in certificate_pdf.FACES.values() for f in files if f}
    used |= {f'{file}-{weight}.ttf' for file in certificate_pdf._FILES.values() for weight in ('Regular', 'Bold')}
    assert {f for f in os.listdir(folder) if f.endswith('.ttf')} == used
    licences = {f.rsplit('-', 1)[0]: f for f in os.listdir(os.path.join(folder, 'licenses'))}
    with open(os.path.join(folder, 'README.md'), encoding='utf-8') as f:
        readme = f.read()
    for key, (name, _group, file, _words) in certificate_fonts.MORE.items():
        with open(os.path.join(folder, 'licenses', licences[file]), encoding='utf-8') as f:
            text = f.read()
        assert ('SIL OPEN FONT LICENSE' in text.upper() if licences[file].endswith('-OFL.txt') else 'Apache License' in text), name
        assert f'| {name} |' in readme, f'{name} is in the README'


def test_every_font_prints_an_indian_name_that_can_be_searched():
    for key in certificate_pdf.FACES:
        made = pdf.render(_text(key, NAME), {})
        words = ' '.join(certificate_pdf.text_of(made).split())
        assert words == NAME, key
        # A plain name needs no other font
        assert {kind for kind, _run in layout.runs(PLAIN, fonts.font(key))} == {'f'}, key


def test_a_bold_file_has_every_letter_of_its_regular_one():
    from reportlab.pdfbase.ttfonts import TTFontFile

    def letters(file):
        return {code for code in TTFontFile(os.path.join(certificate_pdf.FONT_DIR, file)).charToGlyph if code > 32 and code not in (0xA0, 0xAD)}
    for name, regular, *bold in certificate_pdf.FACES.values():
        if bold and bold[0]:
            assert letters(regular) <= letters(bold[0]), name


@pytest.mark.parametrize('words, letter', [(KANNADA, 'ಕ'), (HINDI, 'क')])
def test_indian_letters_are_joined_also_beside_english_ones(words, letter):
    """A line of both scripts in one font: each is shaped by its own rules, so it is as wide as the two alone."""
    having = [key for key in certificate_pdf.FACES if fonts.font(key).has(letter)]
    assert len(having) >= 7
    for key in having:
        face = fonts.font(key)
        assert layout.runs(f'Rao {words} 2026', face) == [('f', 'Rao '), ('f', f'{words} 2026')], key
        together = _text(key, f'Rao {words}')['items'][0]
        block = layout.text(together, {}, {})
        joined = sum(fonts.shaped(part, face.regular, True)[1] for part in ('Rao ', words))
        assert block.lines[0]['w'] == pytest.approx(joined * block.size, abs=0.6), key
        loose = sum(fonts.shaped(ch, face.regular, True)[1] for ch in words)
        assert fonts.shaped(words, face.regular, True)[1] < loose * 0.98, f'{key}: the letters are joined'


# ── Criterion 2: the same on the screen and in print ────────────────────────

class TestScreenAndPrint:
    def test_every_line_is_as_wide_on_the_screen_as_in_print(self, studio):
        for key in certificate_pdf.FACES:
            for bold in (0, 1):
                doc = _text(key, f'{NAME} 2026', b=bold)
                item = doc['items'][0]
                there, here = studio.layout(doc, item, {}), layout.text(item, {}, doc['theme'])
                assert there['size'] == pytest.approx(here.size, abs=0.001), key
                assert there['lines'][0]['w'] == pytest.approx(here.lines[0]['w'], abs=0.25), key

    @pytest.mark.parametrize('group', certificate_fonts.GROUPS)
    def test_the_screen_shows_what_is_printed(self, studio, group):
        keys = [key for key in certificate_pdf.FACES if fonts.CATEGORIES[key] == group]
        also = {'Indian': 'ಕನ್ನಡ हिन्दी '}.get(group, '')
        for start in range(0, len(keys), 12):
            doc = document.clean({'bg': '#ffffff', 'items': [
                {'t': 'text', 'text': f'{also}Merit {PLAIN}', 'font': key, 'x': 30 + 400 * (n % 2), 'y': 20 + 92 * (n // 2), 'w': 380, 'h': 84,
                 'size': 26, 'one': 1, 'fill': '#000000'} for n, key in enumerate(keys[start:start + 12])]})
            _made, page = printed(doc)
            average, clearly = difference(studio.picture(doc), page)
            assert average < 1.5 and clearly < 0.004, (keys[start:start + 12], average, clearly)


# ── Criterion 3: the list in the editor ─────────────────────────────────────

ROWS = "Array.from(document.querySelectorAll('.cs-fonts [data-font]')).filter(b => b.offsetParent)"


def _opened(e):
    """A text is chosen and its font list is open; the font files asked for from here on."""
    e.js("""(() => { const id = CertStudio.insert([CertStudio.make.text('Winner')])[0].id;
        CertStudio.state.change('Its font', d => CertStudio.doc.edit(d, [id], () => ({font: 'noto'}))); })()""")
    asked = []
    e.tab.wait_for_timeout(500)
    e.tab.on('request', lambda r: asked.append(r.url.rsplit('/', 1)[1]) if FILES in r.url else None)
    e.tab.locator('[data-key="bar-font"]').first.click()
    e.until(f'{ROWS}.length > 100')
    return asked


def test_the_list_shows_every_font_and_loads_only_the_one_chosen(site):  # noqa: F811
    with Editor(site) as e:
        asked = _opened(e)
        box = e.tab.locator('.cs-fonts')
        assert e.js(f'{ROWS}.length') >= len(certificate_pdf.FACES)
        box.evaluate('el => el.scrollTo(0, el.scrollHeight)')
        e.tab.wait_for_timeout(400)
        assert asked == [], 'the names are one picture'
        # Its picture shows the letters of that row, in the colour of the words around it
        shown = e.js(f"(() => {{ const s = getComputedStyle({ROWS}.at(-1).querySelector('.cs-fonts__name')); "
                     "return [s.maskImage || s.webkitMaskImage, s.maskPosition || s.webkitMaskPosition]; })()")
        assert 'font-names.webp' in shown[0]
        row = next(f['row'] for f in fonts.listing()['fonts'] if f['key'] == e.js(f'{ROWS}.at(-1).dataset.font'))
        assert re.search(r'-(\d+)px', shown[1]).group(1) == str(row * 28)
        # A kind, then words: "diploma" finds the old letters
        e.tab.locator('.cs-pop [data-chip="Script"]').click()
        assert set(e.js(f'{ROWS}.map(b => CertStudio.fontOf(b.dataset.font).cat)')) == {'Script'}
        e.tab.locator('.cs-pop [data-chip=""]').click()
        e.tab.get_by_role('searchbox', name='Search fonts').fill('old english')
        e.until(f'{ROWS}.length > 0 && {ROWS}.length < 6')
        e.tab.get_by_role('option', name='UnifrakturMaguntia').click()
        e.until("CertStudio.state.doc.items.some(i => i.font === 'unifraktur')")
        e.tab.wait_for_timeout(400)
        assert set(asked) == {'UnifrakturMaguntia-Regular.ttf'}
        assert e.errors == []


def test_a_font_is_chosen_on_a_phone(site):  # noqa: F811
    with Editor(site, phone=True) as e:
        _opened(e)
        e.tab.locator('.cs-pop [data-chip="Indian"]').tap()
        row = e.tab.get_by_role('option', name='Tiro Kannada')
        row.scroll_into_view_if_needed()
        box = row.bounding_box()
        assert box['height'] >= 44 and box['x'] >= 0 and box['x'] + box['width'] <= 390
        row.tap()
        e.until("CertStudio.state.doc.items.some(i => i.font === 'tirokannada')")
        assert e.errors == []
