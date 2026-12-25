"""
tests/test_certificate_elements.py — UPG-818: the panel Elements of the
certificate editor, by kinds, with one's own logos, stickers, signatures and
pictures among them, and the ready sets (logos for clubs, stickers with words,
stamps), in headless Chromium against the real portal.
"""
import base64
import io
import json

import pytest
from PIL import Image, ImageChops

from certstudio import document
from services_pdf_read import open_pdf
from services_pdf_read import picture as page_of
from tests.test_certificate_issuing import site  # noqa: F401  (a fixture)
from tests.test_certificate_studio_editor import Design, photo
from tests.test_certificate_studio_layers import Editor

KINDS = ['Yours', 'Logos', 'Stickers', 'Seals and badges', 'Banners', 'Flowers and leaves', 'Corners', 'Borders', 'Dividers', 'Lines',
         'Shapes', 'Icons', 'Event pictures', 'Patterns', 'Fine line work']
PANEL = '#cs-panel-elements '
IDS = "Array.from(document.querySelectorAll('.cs-elements [data-element]'), el => el.dataset.element)"
PRINT = """CertStudio.postFile(CertStudio.data.urls.proof, {doc: CertStudio.state.doc, name: 'x'}).then(r => r.arrayBuffer())
    .then(b => { let t = ''; new Uint8Array(b).forEach(n => { t += String.fromCharCode(n); }); return btoa(t); })"""


def _png(colour, size=(300, 200), name='mine.png'):
    out = io.BytesIO()
    Image.new('RGBA', size, colour).save(out, 'PNG')
    return {'name': name, 'mimeType': 'image/png', 'buffer': out.getvalue()}


def _search(e, words):
    e.tab.fill(PANEL + '[data-key="element-search"]', words)
    return e.js(IDS)


def _open(e, kind):
    e.tab.click(PANEL + f'[data-shelf="{kind}"]')


def _back(e):
    e.tab.click(PANEL + '[data-act="element-back"]')


# ── Criterion 1: the kinds, and one search over everything ──────────────────

def test_a_kind_opens_from_its_tile_and_leads_back(site):  # noqa: F811
    with Editor(site) as e:
        e.open('elements')
        assert e.js("Array.from(document.querySelectorAll('[data-shelf]'), el => el.dataset.shelf)") == KINDS
        for kind in KINDS:
            _open(e, kind)
            assert e.tab.locator('.cs-shelf-title').inner_text() == kind
            assert e.js(IDS) or kind == 'Yours', kind
            assert e.js('document.activeElement.dataset.act') == 'element-back'               # the keyboard goes along
            _back(e)
            assert e.js('document.activeElement.dataset.shelf') == kind
        # Its parts have a button each, which stays pressed
        _open(e, 'Icons')
        whole = e.js(IDS)
        e.tab.locator(PANEL + '.cs-chip-btn', has_text='Sport').click()
        some = e.js(IDS)
        assert 5 < len(some) < len(whole) and 'art:icon-cricket' in some
        assert e.tab.locator(PANEL + '.cs-chip-btn[aria-pressed="true"]').inner_text() == 'Sport'
        _back(e)
        # What was used comes first the next time
        _open(e, 'Banners')
        e.tab.click(PANEL + '[data-element="art:banner-round"]')
        e.until("CertStudio.state.doc.items.some(i => i.art === 'banner-round')")
        _back(e)
        assert e.js(IDS)[0] == 'art:banner-round'
        assert e.errors == []


def test_the_search_finds_the_library_and_ones_own_together(site):  # noqa: F811
    with Editor(site) as e:
        e.open('elements')
        _open(e, 'Logos')
        with e.tab.expect_file_chooser() as window:
            e.tab.click(PANEL + '[data-act="element-add"]')
        window.value.set_files(_png((20, 90, 200, 255), name='chess club star.png'))
        e.until("CertStudio.state.doc.items.some(i => String(i.src).startsWith('asset:'))")
        e.until("document.querySelector('.cs-elements [data-element^=\"own:\"]')")
        own = next(i for i in e.js(IDS) if i.startswith('own:'))
        assert e.js(f"CertStudio.pictures.now().find(a => 'own:' + a.id === '{own}').use") == 'logo'
        # Among the logos the ones of this kind come first, then all others
        found = _search(e, 'star')
        heads = e.tab.locator('.cs-elements .cs-gallery__title').all_inner_texts()
        assert heads == ['In Logos', 'Elsewhere'] and found[0] == own
        assert {'art:sticker-star', 'shape:star5', 'art:seal-star'} <= set(found) and len(found) == len(set(found))
        _search(e, '')
        _back(e)
        found = _search(e, 'chess')
        assert {own, 'art:icon-chess', 'set:club-Chess Club'} <= set(found)
        # One's own goes on the page from here as well
        before = e.js('CertStudio.state.doc.items.length')
        e.tab.click(PANEL + f'[data-element="{own}"]')
        assert e.js('CertStudio.state.doc.items.length') == before + 1
        assert _search(e, 'zzzz') == [] and 'Nothing has that name' in e.tab.locator('.cs-elements').inner_text()
        # A kind opened by its tile isn't searched any more
        _search(e, '')
        _open(e, 'Yours')
        assert own in e.js(IDS)
        assert e.errors == []


def test_things_that_fit_the_event_come_first(site):  # noqa: F811
    named = dict(site, event=lambda **more: site['event'](title='Inter College Cricket Cup', **more))
    with Editor(named) as e:
        e.open('elements')
        assert 'For this event' in e.tab.locator('.cs-elements .cs-gallery__title').all_inner_texts()
        shown = e.js(IDS)
        assert shown and len(shown) <= 4 and any('cricket' in i.lower() for i in shown)
        assert e.errors == []


# ── Criterion 2: the folders ────────────────────────────────────────────────

def test_an_upload_stays_in_its_folder_and_only_its_owner_moves_it(site):  # noqa: F811
    me, other = site['owner'], site['other']

    def up(use, colour):
        body = {'file': (io.BytesIO(_png(colour)['buffer']), 'x.png'), **({'use': use} if use else {})}
        answer = me.post('/certificates/studio/assets', data=body, content_type='multipart/form-data')
        assert answer.status_code == 200, answer.get_data(as_text=True)[:300]
        return answer.get_json()['asset']
    uses = ('logo', 'sticker', 'signature', 'picture', '')
    kept = [up(use, (n * 40, 90, 120, 255)) for n, use in enumerate(uses)]
    assert [a['use'] for a in kept] == ['logo', 'sticker', 'signature', 'picture', 'picture']
    [logo, *_rest] = kept
    moved = me.post(logo['url'], json={'use': 'sticker', 'name': 'Rotary badge'})
    assert moved.status_code == 200
    now = {a['id']: a for a in me.get('/certificates/studio/assets').get_json()['assets']}
    assert (now[logo['id']]['use'], now[logo['id']]['name'], now[logo['id']]['mine']) == ('sticker', 'Rotary badge', True)
    for body in ({'use': 'music'}, {'name': '  '}):
        assert me.post(logo['url'], json=body).status_code == 400
    assert other.post(logo['url'], json={'use': 'logo', 'name': 'Mine now'}).status_code == 404
    assert me.get('/certificates/studio/assets').get_json()['assets'] == list(now.values())


def test_a_picture_is_moved_and_renamed_from_its_menu(site):  # noqa: F811
    with Editor(site) as e:
        Design(e).add_picture()
        name = e.js('CertStudio.pictures.nameOf(CertStudio.pictures.now()[0])')
        panel = e.tab.locator('#cs-panel-uploads')
        chips = panel.locator('.cs-chips')
        assert chips.locator('button').all_inner_texts() == ['All 1', 'Logos', 'Stickers', 'Signatures', 'Pictures 1']

        def menu(row):
            panel.get_by_role('button', name='More for').click()
            e.tab.locator('.cs-menu button', has_text=row).click()
        menu('Move to a folder')
        e.tab.locator('.cs-menu button', has_text='Stickers').click()
        e.until("CertStudio.pictures.now()[0].use === 'sticker'")
        assert chips.locator('button').all_inner_texts() == ['All 1', 'Logos', 'Stickers 1', 'Signatures', 'Pictures']
        chips.locator('button', has_text='Logos').click()
        assert panel.locator('.cs-photo').count() == 0 and 'No logos yet' in panel.inner_text()
        # What is added in an open folder goes into it
        with e.tab.expect_file_chooser() as window:
            panel.get_by_role('button', name='Add a logo').click()
        window.value.set_files(_png((9, 120, 60, 255), name='green.png'))
        e.until('CertStudio.pictures.now().length === 2')
        assert e.js('CertStudio.pictures.now()[0].use') == 'logo' and panel.locator('.cs-photo').count() == 1
        menu('Rename')
        e.tab.locator('.cs-dialog input').fill('Eco club leaf')
        e.tab.keyboard.press('Enter')
        e.until("CertStudio.pictures.now()[0].name === 'Eco club leaf'")
        # Elements shows both where they belong, and leads to the folder
        e.open('elements')
        _open(e, 'Stickers')
        assert e.js(IDS)[0].startswith('own:')
        assert e.tab.locator(PANEL + '[data-element^="own:"]').get_attribute('title') == name
        e.tab.click(PANEL + '[data-sort="sticker"]')
        assert panel.is_visible() and chips.locator('[aria-pressed="true"]').inner_text() == 'Stickers 1'
        assert e.errors == []


# ── Criterion 3: on a phone ─────────────────────────────────────────────────

def test_on_a_phone_every_tile_can_be_reached_and_pressed(site):  # noqa: F811
    with Editor(site, phone=True) as e:
        e.open('elements')
        reach = """el => { el.scrollIntoView({block: 'center'}); const b = el.getBoundingClientRect();
            const hit = document.elementFromPoint(b.left + b.width / 2, b.top + b.height / 2);
            return [b.width >= 44 && b.height >= 44 && b.left >= 0 && b.right <= innerWidth && el.contains(hit)]; }"""
        for kind in KINDS:
            assert e.tab.locator(PANEL + f'[data-shelf="{kind}"]').evaluate(reach) == [True], kind
            e.tab.locator(PANEL + f'[data-shelf="{kind}"]').tap()
            assert e.tab.locator('.cs-shelf-title').inner_text() == kind
            wrong = e.js(f"Array.from(document.querySelectorAll('.cs-elements [data-element]')).filter(el => !({reach})(el)[0]).map(el => el.dataset.element)")
            assert wrong == [], kind
            e.tab.locator(PANEL + '[data-act="element-back"]').tap()
        e.tab.locator(PANEL + '[data-shelf="Stickers"]').tap()
        e.tab.locator(PANEL + '[data-element="art:sticker-rocket"]').tap()
        e.until("CertStudio.state.doc.items.some(i => i.art === 'sticker-rocket')")
        assert e.tab.evaluate('document.documentElement.scrollWidth <= innerWidth')
        assert e.errors == []


def test_tiles_stay_while_ones_own_pictures_arrive(site):  # noqa: F811
    """A finger may be on a tile at that moment: it isn't made again when it would look the same."""
    with Editor(site, phone=True) as e:
        held = []
        e.tab.route('**/certificates/studio/assets', lambda route: held.append(route))
        e.open('elements')
        tiles = "Array.from(document.querySelectorAll('.cs-elements [data-shelf], .cs-elements [data-element]'))"
        assert e.js(f'{tiles}.map(el => {{ el.mine = 1; return el; }}).length') > len(KINDS) and not e.js('CertStudio.pictures.known()')
        e.tab.wait_for_timeout(300)                                             # the asking is on its way
        assert len(held) == 1
        held[0].fulfill(json={'ok': True, 'assets': [{'id': 'a1', 'name': 'Leaf', 'use': 'logo', 'mine': True, 'w': 60, 'h': 40, 'url': '/static/logo.png'}]})
        e.until('CertStudio.pictures.known()')
        assert e.js(f'{tiles}.every(el => el.mine === 1)')
        # Where the new ones do show, they come
        e.tab.locator(PANEL + '[data-shelf="Logos"]').tap()
        assert e.js(IDS)[0] == 'own:a1'
        e.js("CertStudio.emit('pictures')")
        assert e.js(IDS)[0] == 'own:a1' and e.errors == []


# ── The ready sets ──────────────────────────────────────────────────────────

SETS = "['club', 'sticker', 'stamp'].flatMap(CertStudio.sets.of)"
MADE = f"""async () => {{ const out = []; for (const one of {SETS}) {{ await CertStudio.sets.ready(one); out.push([one.id, one.items()]); }} return out; }}"""


def test_every_ready_set_is_one_group_whose_words_fit(site):  # noqa: F811
    with Editor(site) as e:
        made = e.tab.evaluate(MADE)
        assert len(made) >= 50 and len({key for key, _items in made}) == len(made)
        theme = e.js('CertStudio.state.doc.theme')
        for key, items in made:
            assert len({i['g'] for i in items}) == 1 and any(i['t'] == 'text' for i in items), key
            kept = document.clean({'theme': theme, 'items': items})
            assert len(kept['items']) == len(items), key
        # No word had to be made smaller to go into its place, but for stickers, whose words fill theirs
        small = e.tab.evaluate(f"""async () => {{ const out = []; for (const one of {SETS}) {{ await CertStudio.sets.ready(one);
            one.items().filter(i => i.t === 'text' && (i.curve || one.kind !== 'sticker')).forEach(i => {{
              const b = CertStudio.page.engine.text(i, {{}}, CertStudio.state.doc.theme); if (b.scale < 0.999) out.push([one.id, i.text, b.scale]); }}); }} return out; }}""")
        assert small == []
        assert e.errors == []


def test_a_clubs_name_is_written_over_and_stays_on_its_ring(site):  # noqa: F811
    with Editor(site) as e:
        e.open('elements')
        _open(e, 'Logos')
        e.tab.click(PANEL + '[data-element="set:club-Robotics Club"]')
        e.until("CertStudio.state.doc.items.some(i => i.text === 'Robotics Club')")
        ring = """words => { const S = CertStudio, one = S.state.doc.items.find(i => i.g && i.curve > 0), next = Object.assign({}, one, words ? S.size.text(one, {text: words}) : {});
            const hub = S.page.engine.text(next, {}, S.state.doc.theme).hub; return [next.x + next.w / 2, next.y + hub.y, hub.r, next.curve, next.size]; }"""
        was = e.tab.evaluate(ring, None)
        for words in ('AI', 'Robotics and Automation', 'The Robotics, Automation and Drones Society of Students'):
            now = e.tab.evaluate(ring, words)
            assert now[:3] == pytest.approx(was[:3], abs=0.6), words
            assert 0 < now[3] <= 62.1 and now[4] <= was[4] + 0.01
        # By hand, too: the words are changed on the page and one step takes them back
        ident = e.js("CertStudio.state.doc.items.find(i => i.g && i.curve > 0).id")
        e.js(f"CertStudio.text.open('{ident}')")
        e.tab.wait_for_selector('[data-editing]')
        e.tab.keyboard.press('ControlOrMeta+a')
        e.tab.keyboard.type('Drone Pilots')
        e.tab.keyboard.press('Escape')
        e.until("CertStudio.state.doc.items.some(i => i.text === 'Drone Pilots')")
        assert e.tab.evaluate(ring, None)[:3] == pytest.approx(was[:3], abs=0.6)
        assert e.errors == []


def test_sets_and_stickers_print_as_they_look(site):  # noqa: F811
    with Editor(site) as e:
        shown = e.tab.evaluate(f"""async () => {{ const S = CertStudio, all = {SETS}, pick = ['set:club-Robotics Club', 'set:club-Dance Club', 'set:club-Music Club',
              'set:club-Cyber Club', 'set:club-Quiz Club', 'set:sticker-Winner!', 'set:sticker-ಅಭಿನಂದನೆಗಳು', 'set:sticker-Best team', 'set:stamp-Verified'];
            const items = []; let n = 0;
            for (const id of pick) {{ const one = all.find(o => o.id === id); await S.sets.ready(one); const made = one.items(), b = S.geo.union(made);
              made.forEach(i => items.push(Object.assign(i, {{x: i.x - b.x + 30 + (n % 5) * 162, y: i.y - b.y + 30 + Math.floor(n / 5) * 180}}))); n++; }}
            S.state.change('x', d => Object.assign({{}}, d, {{items, bg: '#ffffff'}}));
            const svg = S.pictureOf(S.state.doc); svg.id = 'whole'; svg.style.cssText = 'position:fixed;left:0;top:0;width:842px;height:595px;z-index:99999;background:#fff';
            document.body.append(svg); return items.length; }}""")
        assert shown > 30
        e.tab.wait_for_timeout(500)
        seen = Image.open(io.BytesIO(e.tab.locator('#whole').screenshot())).convert('RGB')
        with open_pdf(base64.b64decode(e.js(PRINT))) as pdf:
            printed = page_of(pdf[0], 2).convert('RGB').resize(seen.size)
        blurred = [one.resize((421, 298)).convert('L') for one in (seen, printed)]
        off = ImageChops.difference(*blurred).point(lambda v: 255 if v > 70 else 0)
        assert sum(off.histogram()[128:]) < 0.004 * 421 * 298


def test_stickers_and_medals_keep_their_own_colours(site):  # noqa: F811
    with Editor(site) as e:
        slots = e.js("Object.fromEntries(Object.keys(CertStudio.library.art).map(id => [id, CertStudio.make.slots(id)]))")
        assert all(set(c) == {None} for key, c in slots.items() if key.startswith('sticker-'))
        assert set(slots['medal-silver']) == {None} and slots['seal-star'][0] == '@1' and slots['icon-code'][:2] == ['@1', '@2']
        assert photo()['mimeType'] == 'image/png' and json.dumps(slots)
        assert e.errors == []
