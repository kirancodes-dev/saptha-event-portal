"""
tests/test_certificate_studio_editor.py — UPG-801: a design made in the editor,
in headless Chromium against the real portal under its real script policy. A
template is changed by mouse, by keyboard alone and by finger on a 375 px
screen, saved and opened again as it was left; unsaved work survives closing
the page; two people never overwrite each other unseen. Nothing leaves this
computer (tests/test_phone_journey.py).
"""
import io
import json

import pytest
from PIL import Image

from tests.headless import chromium  # noqa: F401  (skips without a browser)
from tests.test_certificate_issuing import site  # noqa: F401  (a fixture)
from tests.test_certificate_studio_layers import Editor
from tests.test_integration_flow import _unique, _user
from tests.test_phone_journey import _login_in_browser, _routes

DOC = 'JSON.stringify(CertStudio.state.doc)'
SAVED = "CertStudio.save.state === 'saved' && !CertStudio.save.dirty()"
SPOT = """([x, y]) => { const s = document.querySelector('[data-stage]').getBoundingClientRect(),
    [a, b] = CertStudio.page.toStage(x, y); return [s.left + a, s.top + b]; }"""
GRIP = """key => { const s = document.querySelector('[data-stage]').getBoundingClientRect(),
    g = CertStudio.marks.handles().find(one => one.key === key); return g && [s.left + g.x, s.top + g.y]; }"""
POLICY = """() => { window.refused = [];
    document.addEventListener('securitypolicyviolation', e => window.refused.push(`${e.violatedDirective} ${e.blockedURI}`)); }"""


def photo(size=(480, 320), colour=(200, 60, 40)):
    out = io.BytesIO()
    Image.new('RGB', size, colour).save(out, 'PNG')
    return {'name': 'team photo.png', 'mimeType': 'image/png', 'buffer': out.getvalue()}


class Design:
    """What a person does on the page of an open editor."""

    def __init__(self, editor):
        self.e, self.tab = editor, editor.tab
        self.tab.evaluate(POLICY)

    def item(self, item_id):
        return self.tab.evaluate('id => CertStudio.doc.item(CertStudio.state.doc, id)', item_id)

    def doc(self):
        return json.loads(self.e.js(DOC))

    def chosen(self):
        return self.e.js('CertStudio.state.chosen')

    def at(self, item_id, part=0.5):
        """Where an item is on the screen: its middle, or another part of its width."""
        i = self.item(item_id)
        return self.tab.evaluate(SPOT, [i['x'] + i['w'] * part, i['y'] + i['h'] / 2])

    def grip(self, key):
        spot = self.tab.evaluate(GRIP, key)
        assert spot, f'no handle {key}'
        return spot

    def pull(self, start, by, **keys):
        """A drag with the mouse, with keys such as shift held."""
        mouse, x, y = self.tab.mouse, *start
        mouse.move(x, y)
        mouse.down()
        for key in keys:
            self.tab.keyboard.down(key)
        mouse.move(x + by[0] / 2, y + by[1] / 2, steps=3)
        mouse.move(x + by[0], y + by[1], steps=3)
        mouse.up()
        for key in keys:
            self.tab.keyboard.up(key)

    def steps(self):
        return self.e.js('CertStudio.state.steps().length')

    def add_picture(self, press='click'):
        """Through the button and the window of the computer, as a person would."""
        before = {i['id'] for i in self.doc()['items']}
        self.e.open('uploads')
        with self.tab.expect_file_chooser() as window:
            getattr(self.tab.locator('#cs-panel-uploads [data-act="upload"]'), press)()
        window.value.set_files(photo())
        self.e.until("CertStudio.state.doc.items.some(i => String(i.src).startsWith('asset:'))")
        [new] = [i['id'] for i in self.doc()['items'] if i['id'] not in before]
        return new

    def saved_and_opened_again(self):
        """Waits for the save that comes by itself, and loads the page once more."""
        self.e.until(SAVED, 15)
        left = self.doc()
        assert 'design=' in self.tab.url, self.tab.url
        self.tab.reload()
        self.tab.wait_for_selector('.cs.is-ready')
        assert self.doc() == left
        return left

    def fine(self):
        """No script errors, and nothing the page's policy had to stop."""
        assert not self.e.errors and self.e.js('window.refused || []') == []


# ── Criterion 1 ─────────────────────────────────────────────────────────────

def test_a_template_is_changed_with_the_mouse_and_opens_as_it_was_left(site):  # noqa: F811
    with Editor(site) as e:
        d = Design(e)
        first = d.doc()

        # The words, right on the page
        e.tab.mouse.dblclick(*d.at('given-to', 0.15))
        e.tab.wait_for_selector('[data-editing]')
        e.tab.keyboard.press('ControlOrMeta+a')
        e.tab.keyboard.type('Proudly given to')
        e.tab.keyboard.press('Escape')
        assert d.item('given-to')['text'] == 'Proudly given to'

        # A colour of its own for one text, then other colours for the whole design
        e.tab.mouse.click(*d.at('event', 0.1))
        assert d.chosen() == ['event']
        e.tab.locator('[data-toolbar] [data-key="bar-Colour"]').click()
        e.tab.locator('.cs-hex').fill('#b3232c')
        e.tab.keyboard.press('Enter')
        assert d.item('event')['fill'] == '#b3232c'
        e.tab.keyboard.press('Escape')
        e.open('brand')
        e.tab.locator('[data-palette="Harbour"]').click()
        assert d.doc()['theme']['c'][0] == '#14506b' and d.item('event')['fill'] == '#b3232c'

        # A picture: added, moved, made smaller by a corner with its proportions, turned in steps
        photo_id = d.add_picture()
        was = d.item(photo_id)
        assert d.chosen() == [photo_id]
        e.tab.get_by_role('button', name='Guides').click()                         # no helping lines: as far as the hand goes
        d.pull(d.at(photo_id), (60, 45))
        moved = d.item(photo_id)
        zoom = e.js('CertStudio.page.zoom')
        assert moved['x'] - was['x'] == pytest.approx(60 / zoom, abs=1.5)
        assert moved['y'] - was['y'] == pytest.approx(45 / zoom, abs=1.5)
        d.pull(d.grip('se'), (-70, -40))
        small = d.item(photo_id)
        assert small['w'] < moved['w'] - 20 and small['w'] / small['h'] == pytest.approx(moved['w'] / moved['h'], rel=0.01)
        assert (small['x'], small['y']) == (moved['x'], moved['y'])                # the other corner stays
        d.pull(d.grip('turn'), (70, 20), Shift=1)
        assert d.item(photo_id)['r'] and d.item(photo_id)['r'] % 15 == 0

        # Two things become a group and go together
        e.tab.keyboard.down('Shift')
        e.tab.mouse.click(*d.at('given-to', 0.1))
        e.tab.keyboard.up('Shift')
        assert set(d.chosen()) == {photo_id, 'given-to'}
        e.tab.locator('[data-toolbar] [data-act="group"]').click()
        assert d.item(photo_id)['g'] == d.item('given-to')['g']
        before = d.item(photo_id), d.item('given-to')
        d.pull(d.at('given-to', 0.1), (30, 24))
        after = d.item(photo_id), d.item('given-to')
        gone = [[b[k] - a[k] for k in 'xy'] for a, b in zip(before, after)]
        assert gone[0] == pytest.approx(gone[1], abs=0.15)                         # places are kept to a tenth
        assert gone[0][0] > 10 and gone[0][1] > 10

        # Back to the very beginning and forward again
        done = d.doc()
        undo, redo = (e.tab.locator(f'.cs-top [data-act="{name}"]') for name in ('undo', 'redo'))
        for button, end in ((undo, first), (redo, done)):
            for _ in range(40):
                if button.is_disabled():
                    break
                button.click()
            assert d.doc() == end

        left = d.saved_and_opened_again()
        assert next(i for i in left['items'] if i['id'] == photo_id)['src'].startswith('asset:')
        d.fine()


# ── Criterion 2 ─────────────────────────────────────────────────────────────

def test_everything_works_by_keyboard_alone(site):  # noqa: F811
    with Editor(site) as e:
        d, press, write = Design(e), e.tab.keyboard.press, e.tab.keyboard.type

        def walk_to(name):                                   # Tab goes from one item to the next
            e.tab.locator('[data-stage]').focus()
            for _ in range(30):
                if d.chosen() == [name]:
                    break
                press('Tab')
            assert d.chosen() == [name]
        walk_to('given-to')

        was = d.item('given-to')
        press('ArrowDown')
        press('Shift+ArrowRight')
        now = d.item('given-to')
        assert (round(now['x'] - was['x'], 1), round(now['y'] - was['y'], 1)) == (10, 1)

        press('Enter')
        press('ControlOrMeta+a')
        write('Given with pride to')
        press('Escape')
        assert d.item('given-to')['text'] == 'Given with pride to' and d.chosen() == ['given-to']
        press('ControlOrMeta+b')
        assert d.item('given-to').get('b')

        press('ControlOrMeta+d')
        [copy] = d.chosen()
        assert copy != 'given-to' and d.item(copy)['text'] == 'Given with pride to'
        press('[')
        assert d.doc()['items'][0]['id'] == copy
        press('Delete')
        assert d.item(copy) is None
        press('ControlOrMeta+z')
        assert d.doc()['items'][0]['id'] == copy
        press('ControlOrMeta+Shift+z')
        assert d.item(copy) is None

        # Its place, size and turn in numbers, reached without a mouse
        walk_to('given-to')
        e.tab.locator('[data-toolbar] [data-key="bar-Position"]').focus()
        press('Enter')
        for name, number, key, wanted in (('Width', '100', 'w', 100 * 72 / 25.4), ('Turn', '30', 'r', 30)):
            field = e.tab.get_by_label(name, exact=False).locator('visible=true').first
            field.focus()
            press('ControlOrMeta+a')
            write(number)
            press('Enter')
            assert d.item('given-to')[key] == pytest.approx(wanted, abs=0.6)
        press('Escape')

        e.tab.locator('[data-stage]').focus()
        press('ControlOrMeta+a')
        press('ControlOrMeta+g')
        assert len({i.get('g') for i in d.doc()['items']}) == 1
        press('ControlOrMeta+s')
        e.until(SAVED)
        assert e.tab.locator('[data-saved-at]').inner_text().startswith('Saved at')
        press('?')
        assert e.tab.locator('dialog[open] [data-help]').is_visible()
        press('Escape')
        d.saved_and_opened_again()
        d.fine()


class Finger:
    """Touches as a phone sends them: a tap, a drag, two taps, two fingers."""

    def __init__(self, editor):
        self.e, self.tab = editor, editor.tab

    def send(self, kind, *points):
        self.e.keys.send('Input.dispatchTouchEvent', {'type': kind, 'touchPoints': [
            {'x': x, 'y': y, 'id': n} for n, (x, y) in enumerate(points)]})

    def tap(self, spot):
        self.send('touchStart', spot)
        self.send('touchEnd')
        self.tab.wait_for_timeout(60)

    def drag(self, start, by):
        self.many([start], [by])

    def many(self, starts, ways):
        self.send('touchStart', starts[0])
        if len(starts) > 1:
            self.send('touchStart', *starts)
        for part in range(1, 9):
            self.send('touchMove', *[(x + dx * part / 8, y + dy * part / 8) for (x, y), (dx, dy) in zip(starts, ways)])
            self.tab.wait_for_timeout(20)
        self.send('touchEnd')
        self.tab.wait_for_timeout(60)


SMALL = """() => { const bad = [];
    document.querySelectorAll('.cs button, .cs a[href], .cs select').forEach(el => {
      const r = el.getBoundingClientRect(), s = getComputedStyle(el);
      if (!r.width || s.visibility === 'hidden' || r.right <= 0 || r.left >= innerWidth || r.bottom <= 0 || r.top >= innerHeight) return;
      if (r.width < 39.5 || r.height < 39.5) bad.push(`${el.getAttribute('aria-label') || el.textContent.trim()} ${Math.round(r.width)}x${Math.round(r.height)}`); });
    return bad; }"""
WIDE = '[document.documentElement.scrollWidth, document.body.scrollWidth, document.querySelector(".cs").scrollWidth]'


def test_everything_works_by_finger_on_a_small_phone(site):  # noqa: F811
    with Editor(site, phone=True) as e:
        e.tab.set_viewport_size({'width': 375, 'height': 720})
        e.tab.wait_for_timeout(200)
        d, finger = Design(e), Finger(e)
        whole = [d.tab.evaluate(SPOT, spot) for spot in ([0, 0], [842, 595])]
        assert whole[0][0] >= 0 and whole[1][0] <= 375              # the whole certificate is seen at once

        def tidy():
            assert max(e.js(WIDE)) <= 375, 'the page goes sideways'
            assert e.tab.evaluate(SMALL) == []
        tidy()

        finger.tap(d.at('given-to', 0.15))
        assert d.chosen() == ['given-to']
        tidy()
        was = d.item('given-to')
        by, zoom = (100, 118), e.js('CertStudio.page.zoom')          # to an empty part of the page
        finger.drag(d.at('given-to', 0.15), by)
        now = d.item('given-to')
        assert [now[k] - was[k] for k in 'xy'] == pytest.approx([n / zoom for n in by], abs=20)     # guides may pull a little

        spot = d.at('given-to', 0.15)
        finger.tap(spot)
        finger.tap(spot)
        e.tab.wait_for_selector('[data-editing]')
        e.tab.keyboard.press('ControlOrMeta+a')
        e.tab.keyboard.type('Well done')
        e.tab.wait_for_timeout(100)
        e.js('CertStudio.text.close()')
        assert d.item('given-to')['text'] == 'Well done'

        photo_id = d.add_picture('tap')
        if e.js("!document.querySelector('[data-panel]').hidden"):
            e.js('CertStudio.panel.close()')
        assert d.chosen() == [photo_id]
        was = d.item(photo_id)
        finger.drag(d.grip('se'), (-35, -24))
        now = d.item(photo_id)
        assert now['w'] < was['w'] - 20 and now['w'] / now['h'] == pytest.approx(was['w'] / was['h'], rel=0.01)
        finger.drag(d.grip('turn'), (45, 30))
        assert d.item(photo_id)['r']

        # Two fingers come closer to the page; the design stays as it is
        zoom, same = e.js('CertStudio.page.zoom'), d.doc()
        x, y = d.at(photo_id)
        finger.many([(x - 30, y), (x + 30, y)], [(-50, 0), (50, 0)])
        assert e.js('CertStudio.page.zoom') > zoom * 1.5 and d.doc() == same
        e.js('CertStudio.page.fit()')

        # Every tab of the panel fits as well
        for name in ('templates', 'elements', 'text', 'details', 'brand', 'uploads', 'background', 'layers', 'versions'):
            e.tab.locator(f'[data-tab="{name}"]').tap()
            e.tab.wait_for_selector(f'#cs-panel-{name}')
            e.tab.wait_for_timeout(80)
            assert max(e.js(WIDE)) <= 375, name
        e.js('CertStudio.panel.close()')
        e.tab.locator('.cs-top [data-act="undo"]').tap()
        e.tab.locator('.cs-top [data-act="redo"]').tap()
        d.saved_and_opened_again()
        d.fine()


# ── Criterion 3 ─────────────────────────────────────────────────────────────

def test_unsaved_work_survives_closing_the_page(site):  # noqa: F811
    with Editor(site) as e:
        d = Design(e)
        address, context = e.tab.url, e.tab.context
        context.route('**/certificates/studio/designs**', lambda route: route.abort())       # the connection is gone
        e.tab.mouse.dblclick(*d.at('given-to', 0.15))
        e.tab.keyboard.press('ControlOrMeta+a')
        e.tab.keyboard.type('Not saved yet')
        e.tab.keyboard.press('Escape')
        left = d.doc()
        e.until("document.querySelector('[data-saved-at]').textContent.startsWith('Not saved.')", 8)
        e.tab.close()

        context.unroute('**/certificates/studio/designs**')
        for answer, words in (('restore-yes', 'Not saved yet'), ('restore-no', 'This certificate is awarded to')):
            e.tab = d.tab = context.new_page()
            e.tab.set_default_timeout(8000)
            e.tab.goto(address)
            e.tab.wait_for_selector('.cs.is-ready')
            bar = e.tab.locator('[data-restore]')
            if answer == 'restore-no':
                assert not bar.is_visible()                                     # what was brought back is saved now
                assert d.item('given-to')['text'] == words
                break
            assert bar.is_visible() and 'were not saved. Bring them back?' in bar.inner_text()
            assert d.item('given-to')['text'] == 'This certificate is awarded to'
            bar.locator(f'[data-act="{answer}"]').click()
            assert d.doc() == left and not bar.is_visible()
            e.until(SAVED, 12)
            e.tab.reload()
            e.tab.wait_for_selector('.cs.is-ready')
            assert d.doc() == left
            e.tab.close()
        assert not e.errors


def test_two_people_on_one_design_are_asked_and_nothing_is_lost(site):  # noqa: F811
    boss = f"{_unique('boss')}@test.edu"
    _user(site['db'], boss, 'SuperAdmin', name='Admin Person')
    with Editor(site) as e:
        d = Design(e)

        def words(design, text):
            design.tab.mouse.dblclick(*design.at('given-to', 0.15))
            design.tab.wait_for_selector('[data-editing]')
            design.tab.keyboard.press('ControlOrMeta+a')
            design.tab.keyboard.type(text)
            design.tab.keyboard.press('Escape')
            assert design.item('given-to')['text'] == text

        words(d, 'From the organiser')
        e.until(SAVED, 12)
        address, base = e.tab.url, e.portal.url
        context = e.browser.new_context(service_workers='block', viewport={'width': 1360, 'height': 860})
        _routes(context, base)
        other = Editor(site)
        other.tab = context.new_page()
        other.tab.set_default_timeout(8000)
        _login_in_browser(other.tab, base, boss, 'SuperAdmin')

        def fresh():
            other.tab.goto(address)
            other.tab.wait_for_selector('.cs.is-ready')
            other.js("document.querySelectorAll('dialog[open]').forEach(d => d.close())")
            return Design(other)

        window = e.tab.locator('dialog[open]')
        stored = "fetch(`${CertStudio.data.urls.designs}/%s`).then(r => r.json()).then(a => a.doc.items.find(i => i.id === 'given-to').text)"
        design = e.js('CertStudio.save.id')

        # Theirs is taken: mine comes back with undo
        words(fresh(), 'From the admin')
        other.until(SAVED, 12)
        words(d, 'Mine again')
        window.wait_for(timeout=12000)
        assert 'Admin Person changed this design too' in window.inner_text()
        assert e.js(stored % design) == 'From the admin'                        # nothing was overwritten
        window.get_by_role('button', name='Use theirs').click()
        e.until("CertStudio.doc.item(CertStudio.state.doc, 'given-to').text === 'From the admin'")
        e.tab.locator('.cs-top [data-act="undo"]').click()
        assert d.item('given-to')['text'] == 'Mine again'
        e.until(SAVED, 12)
        assert e.js(stored % design) == 'Mine again'

        # Mine is kept beside theirs, as a design of its own
        words(fresh(), 'The admin once more')
        other.until(SAVED, 12)
        words(d, 'My own way')
        window.wait_for(timeout=12000)
        window.get_by_role('button', name='Keep mine as a copy').click()
        e.until(f"{SAVED} && CertStudio.save.id !== '{design}'")
        assert e.js(stored % design) == 'The admin once more'
        assert e.js(stored % e.js('CertStudio.save.id')) == 'My own way'
        assert e.js('CertStudio.save.name').endswith('(my copy)') and e.js('CertStudio.save.id') in e.tab.url
        assert not e.errors
        context.close()


# ── Every window ────────────────────────────────────────────────────────────

# One of every kind of item, and two together
KINDS = """() => { const C = CertStudio, m = C.make, art = kind => Object.keys(C.library.art).find(id => C.library.art[id].k === kind || !kind);
    const wide = Object.keys(C.library.art)[0], at = {x: 60, y: 60};
    const all = {text: m.text('Words'), detail: m.text('{{name}}'), shape: m.shape('rect'), line: m.line(), art: m.art(wide),
      frame: m.frame('single'), qr: m.qr(at), signs: m.signs(at)};
    Object.values(all).forEach(item => { try { C.insert([item], {stay: true, label: 'Added'}); } catch (error) { throw new Error(`${item.t}: ${error}`); } });
    return Object.fromEntries(Object.entries(all).map(([name, item]) => [name, item.id])); }"""
# What is wrong with an open window: raw code instead of words, buttons without a name, parts outside the screen
WRONG = """box => { const bad = [], r = box.getBoundingClientRect(), words = box.innerText;
    if (/\\[object|undefined|NaN|\\bnull\\b|\\{\\{/.test(words)) bad.push('raw code: ' + words.slice(0, 200));
    if (!words.trim() && !box.querySelector('button, input, img, svg')) bad.push('empty');
    if (r.left < -1 || r.top < -1 || r.right > innerWidth + 1 || r.bottom > innerHeight + 1) bad.push(`outside: ${[r.left, r.top, r.right, r.bottom].map(Math.round)}`);
    box.querySelectorAll('button, input, select').forEach(b => {
      if (!b.getClientRects().length) return;
      const name = b.getAttribute('aria-label') || b.textContent.trim() || b.title || (b.labels && b.labels.length && b.labels[0].textContent);
      if (!name) bad.push('no name: ' + b.outerHTML.slice(0, 120));
      if (b.scrollWidth > b.clientWidth + 1 && getComputedStyle(b).textOverflow !== 'ellipsis') bad.push(`squeezed: ${name} ${b.scrollWidth} in ${b.clientWidth}`); });
    const body = box.querySelector('.cs-pop__body') || box;
    if (body.scrollWidth > body.clientWidth + 1) bad.push(`goes sideways: ${body.scrollWidth} in ${body.clientWidth}`);
    return bad; }"""
# Of a large window also: it opens at its top, and its title and main buttons are on the screen, not behind something
# (in a list longer than the screen, the cross at the top)
LARGE = """box => { const bad = [], long = box.scrollHeight > box.clientHeight + 1;
    const main = [box.querySelector('h2'), ...box.querySelectorAll('.cs-x, [data-turn="close"]' + (long ? '' : ', .cs-btn--main'))];
    if (box.scrollTop) bad.push(`opens ${Math.round(box.scrollTop)} down`);
    main.filter(el => el && el.getClientRects().length).forEach(el => {
      const r = el.getBoundingClientRect(), hit = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2);
      if (!hit || !(el.contains(hit) || hit.contains(el))) bad.push('out of sight: ' + (el.textContent.trim() || el.getAttribute('aria-label'))); });
    return bad; }"""


@pytest.mark.parametrize('phone', [False, True], ids=['computer', 'phone'])
def test_every_window_opens_and_says_something_sensible(site, phone):  # noqa: F811
    with Editor(site, phone=phone) as e:
        if phone:
            e.tab.set_viewport_size({'width': 375, 'height': 720})
        d, wrong, seen = Design(e), {}, set()
        photo_id = d.add_picture('tap' if phone else 'click')
        items = dict(e.tab.evaluate(KINDS), photo=photo_id, logo='logo')
        e.js("CertStudio.panel.close()")

        def look(name, box):
            seen.add(name)
            box.evaluate('box => Promise.all(box.getAnimations().map(a => a.finished))')     # it slides in
            bad = box.evaluate(WRONG)
            if bad:
                wrong[name] = bad

        for kind, ids in [(k, [v]) for k, v in items.items()] + [('several', [items['text'], items['shape'], photo_id])]:
            e.tab.evaluate('ids => CertStudio.state.pick(ids)', ids)
            e.tab.wait_for_timeout(60)
            keys = e.js("""Array.from(document.querySelectorAll('[data-toolbar] [data-key]:not(:disabled)'))
                .filter(b => b.tagName === 'BUTTON' && !b.dataset.act && b.dataset.key !== 'bar-replace').map(b => b.dataset.key)""")
            look(f'{kind}: bar', e.tab.locator('[data-toolbar]')) if not phone else None
            for key in keys:
                e.tab.evaluate('key => document.querySelector(`[data-toolbar] [data-key="${key}"]`).click()', key)
                if e.js('CertStudio.pop.any()'):
                    look(f'{kind}: {key}', e.tab.locator('.cs-pop').last)
                    e.js('CertStudio.pop.closeAll()')
        for name in ('templates', 'elements', 'text', 'details', 'brand', 'uploads', 'background', 'layers', 'versions'):
            e.open(name)
            e.tab.wait_for_timeout(60)
            look(f'panel: {name}', e.tab.locator(f'#cs-panel-{name}'))
        for kind in ('Squares', 'Columns'):                      # the window of the grid (UPG-816)
            e.js("CertStudio.act['grid-menu'](document.querySelector('[data-act=\"top-menu\"]'))")
            e.tab.locator('.cs-pop--grid').get_by_role('button', name=kind, exact=True).click()
            look(f'grid: {kind}', e.tab.locator('.cs-pop--grid'))
            e.js('CertStudio.pop.closeAll()')
        e.js("CertStudio.set('grid', null)")
        e.js("CertStudio.panel.close()")

        def large(name, box, run):
            """A window over the whole editor: looked at, then closed with Escape."""
            run()
            e.tab.locator(box).last.wait_for()
            e.tab.wait_for_timeout(150)
            look(name, e.tab.locator(box).last)
            more = e.tab.locator(box).last.evaluate(LARGE)
            if more:
                wrong[name] = wrong.get(name, []) + more
            e.tab.keyboard.press('Escape')
            e.until(f"!document.querySelector('{box}')")

        def press(act):
            return lambda: e.tab.locator(f'[data-act="{act}"]:visible').first.evaluate('button => button.click()')
        e.tab.evaluate('ids => CertStudio.state.pick(ids)', [photo_id])
        large('crop', '.cs-bar--crop', press('crop'))
        e.tab.evaluate('ids => CertStudio.state.pick(ids)', [photo_id])
        large('remove the background', '.cs-clean', press('remove-bg'))
        large('preview', '.cs-show', press('preview'))
        edge = """() => [...document.querySelectorAll('.cs-show .cs-picture > svg')].map(p => getComputedStyle(p).overflowX)"""
        press('preview')()
        assert e.tab.evaluate(edge) == ['hidden'], 'the preview shows what is not printed'
        e.tab.keyboard.press('Escape')
        large('keys', '.cs-dialog', lambda: e.js('CertStudio.act.help()'))
        large('use', '.cs-dialog', lambda: (press('use')(), e.tab.locator('.cs-dialog .cs-btn--main').wait_for(),
                                            e.tab.locator('.cs-dialog .cs-btn--main').hover()))
        e.js('CertStudio.act.check()')
        e.until("document.querySelector('[data-side-list] .cs-problems, [data-side-list] .cs-none--good')")
        look('check', e.tab.locator('[data-side]'))
        assert not wrong, json.dumps(wrong, indent=1)
        assert len(seen) > 51, sorted(seen)
        d.fine()
