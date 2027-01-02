"""
tests/test_certificate_studio_layers.py — UPG-801: the editor's panels Layers
and Versions, in headless Chromium against the real portal. Layers: the list
from the front to the back, naming, locking, hiding, another order by mouse,
finger and keyboard, groups. Versions: an earlier save is looked at and brought
back, and that can be undone. Nothing leaves this computer
(tests/test_phone_journey.py).
"""
import time

from tests.headless import chromium, live_server
from tests.test_certificate_issuing import site  # noqa: F401  (a fixture)
from tests.test_phone_journey import _login_in_browser, _routes

NAMES = 'CertStudio.state.doc.items.slice().reverse().map(i => CertStudio.doc.nameOf(i))'
GROUPED = 'CertStudio.state.doc.items.filter(i => i.g).reverse().map(i => CertStudio.doc.nameOf(i))'
WITH = "CertStudio.state.doc.items.filter(i => i.{}).map(i => CertStudio.doc.nameOf(i))"
TEMPLATE = 'event-robot-design'


class Editor:
    """The editor on a new design from a template, as the event's organiser sees it."""

    def __init__(self, d, phone=False):
        self.d, self.phone, self.errors = d, phone, []

    def __enter__(self):
        event_id = self.d['event']()
        self.p, self.browser = chromium()
        self.portal = live_server(self.d['app'])
        base = self.portal.__enter__().url
        look = {'viewport': {'width': 390, 'height': 800}, 'has_touch': True, 'is_mobile': True} if self.phone else {
            'viewport': {'width': 1360, 'height': 860}}
        context = self.browser.new_context(service_workers='block', **look)
        _routes(context, base)
        self.tab = context.new_page()
        self.tab.set_default_timeout(8000)
        self.tab.on('pageerror', lambda e: self.errors.append(str(e)))
        _login_in_browser(self.tab, base, self.d['people']['owner'], 'ClubSPOC')
        self.tab.goto(f'{base}/certificates/events/{event_id}/designer?new=1&template={TEMPLATE}')
        self.tab.wait_for_selector('.cs.is-ready')
        self.until('CertStudio.state.doc.items.length > 5')
        # The first visit explains the editor in a window of its own
        self.js("document.querySelectorAll('dialog[open]').forEach(d => d.close())")
        self.keys = context.new_cdp_session(self.tab) if self.phone else None
        return self

    def __exit__(self, *_exc):
        self.browser.close()
        self.p.stop()
        self.portal.__exit__(None, None, None)

    def js(self, text):
        return self.tab.evaluate(text)

    def until(self, text, most=8):
        """The page's policy forbids Playwright's own wait_for_function."""
        end = time.time() + most
        while not self.js(text):
            assert time.time() < end, f'never true: {text}'
            time.sleep(0.05)

    def open(self, name):
        self.js(f"CertStudio.panel.open('{name}', true)")
        self.tab.wait_for_selector(f'#cs-panel-{name}')

    def row(self, name):
        return self.tab.locator('.cs-layers .cs-layer', has=self.tab.locator(f'.cs-layer__main[title="{name}"]'))

    def click(self, name, **how):
        self.row(name).locator('.cs-layer__main').click(**how)

    def drag(self, name, onto, part=0.2):
        """Lets a row go above another one (part under a half), or below it."""
        a, b = (self.row(n).bounding_box() for n in (name, onto))
        mouse = self.tab.mouse
        mouse.move(a['x'] + 90, a['y'] + a['height'] / 2)
        mouse.down()
        mouse.move(a['x'] + 90, a['y'] + a['height'] / 2 + 9)
        mouse.move(b['x'] + 90, b['y'] + b['height'] * part, steps=5)
        mouse.up()


def test_the_list_shows_what_is_in_front_first_and_names_locks_and_hides(site):  # noqa: F811
    with Editor(site) as e:
        e.open('layers')
        names = e.js(NAMES)
        assert e.tab.locator('.cs-layers .cs-layer__name').all_inner_texts() == names
        first, second = names[:2]

        # Choosing on the list is choosing on the page
        e.click(second)
        assert e.js('CertStudio.state.picked().map(i => CertStudio.doc.nameOf(i))') == [second]
        assert e.row(second).locator('.cs-layer__main').get_attribute('aria-pressed') == 'true'

        # A name of its own; Escape leaves it as it was; without a name it is called after its words
        e.row(second).locator('.cs-layer__main').dblclick()
        e.tab.keyboard.press('ControlOrMeta+a')
        e.tab.keyboard.type('Number at the foot')
        e.tab.keyboard.press('Enter')
        assert e.js(NAMES)[1] == 'Number at the foot'
        e.tab.keyboard.press('F2')
        e.tab.keyboard.type('Never mind')
        e.tab.keyboard.press('Escape')
        assert e.js(NAMES)[1] == 'Number at the foot'
        e.tab.keyboard.press('F2')
        e.tab.keyboard.press('ControlOrMeta+a')
        e.tab.keyboard.press('Delete')
        e.tab.keyboard.press('Enter')
        assert e.js(NAMES)[1].startswith('Scan to verify') and not e.js('CertStudio.state.one().nm')

        for key, on, off in (('hide', 'Hide', 'Show'), ('lock', 'Lock', 'Unlock')):
            e.row(first).hover()
            e.row(first).get_by_role('button', name=f'{on} {first}', exact=True).click()
            assert e.js(WITH.format(key)) == [first]
            e.row(first).get_by_role('button', name=f'{off} {first}', exact=True).click()
            assert e.js(WITH.format(key)) == []
        assert not e.errors


def test_another_order_and_groups_with_the_mouse_and_the_keyboard(site):  # noqa: F811
    with Editor(site) as e:
        e.open('layers')
        a, b, c, d, f = was = e.js(NAMES)[:5]
        e.drag(a, d)
        assert e.js(NAMES)[:5] == [b, c, a, d, f]
        e.js('CertStudio.act.undo()')
        assert e.js(NAMES)[:5] == was                       # one step takes the whole move back

        # A range becomes a group: dropped between two of it a layer joins, dragged out it leaves
        e.click(b)
        e.click(d, modifiers=['Shift'])
        e.tab.locator('#cs-panel-layers [data-act="group"]').click()
        assert e.js(GROUPED) == [b, c, d]
        e.drag(a, c)
        assert e.js(NAMES)[:5] == [b, a, c, d, f] and e.js(GROUPED) == [b, a, c, d]
        e.drag(a, f, 0.9)
        assert e.js(NAMES)[:5] == [b, c, d, f, a] and e.js(GROUPED) == [b, c, d]

        # Dragged by its heading a group moves as one, and one thing alone is no group
        e.drag('Group of 3', a, 0.9)
        assert e.js(NAMES)[:5] == [f, a, b, c, d] and e.js(GROUPED) == [b, c, d]
        e.drag(b, f)
        e.drag(c, f)
        assert e.js(GROUPED) == []

        order = e.js(NAMES)
        e.click(order[0])
        e.tab.keyboard.press('Alt+ArrowDown')
        assert e.js(NAMES)[:3] == [order[1], order[0], order[2]]
        e.tab.keyboard.press('Alt+ArrowUp')
        assert e.js(NAMES) == order
        assert e.js('document.activeElement.title') == order[0]          # still there to press again
        assert not e.errors


def test_a_finger_drags_a_layer_by_its_grip_and_chooses_several(site):  # noqa: F811
    with Editor(site, phone=True) as e:
        e.open('layers')
        a, b, c, d = e.js(NAMES)[:4]
        grip, goal = (e.row(n).locator('.cs-layer__grip').bounding_box() for n in (a, d))
        x, y = grip['x'] + grip['width'] / 2, grip['y'] + grip['height'] / 2
        touch = lambda kind, *points: e.keys.send('Input.dispatchTouchEvent', {  # noqa: E731
            'type': kind, 'touchPoints': [{'x': x, 'y': at} for at in points]})
        touch('touchStart', y)
        for part in range(1, 9):
            touch('touchMove', y + (goal['y'] + 6 - y) * part / 8)
            e.tab.wait_for_timeout(20)
        touch('touchEnd')
        e.until(f'{NAMES}[0] !== {a!r}')
        assert e.js(NAMES)[:4] == [b, c, a, d]

        # Chromium makes no click of a tap within an instant of a drag; no hand is that quick (UPG-839)
        e.tab.wait_for_timeout(500)
        e.tab.get_by_role('button', name='Choose several').tap()
        e.js('CertStudio.state.pick([])')
        for name in (b, d):
            e.row(name).locator('.cs-layer__main').tap()
        assert e.js('CertStudio.state.chosen.length') == 2
        assert not e.errors


def test_an_earlier_version_is_looked_at_and_brought_back(site):  # noqa: F811
    with Editor(site) as e:
        e.open('versions')
        whole = e.js('CertStudio.state.doc.items.length')
        keep = e.tab.get_by_role('button', name='Keep this version')
        keep.click()                                        # the first save of a design is a version too
        e.tab.wait_for_selector('.cs-version')
        assert e.tab.locator('.cs-version').count() == 1

        e.js('CertStudio.act.all()')
        e.js('CertStudio.act.delete()')
        assert e.js('CertStudio.state.doc.items.length') == 0
        e.tab.locator('.cs-version').first.click()
        assert e.tab.locator('dialog[open] .cs-look > svg').count() == 1
        assert e.js('CertStudio.state.doc.items.length') == 0             # looking changes nothing
        e.tab.get_by_role('button', name='Bring it back').click()
        e.until(f'CertStudio.state.doc.items.length === {whole}')
        e.until("document.querySelectorAll('.cs-version').length === 2")   # the empty page is a version now
        assert not e.js('CertStudio.save.dirty()')

        # Undo, and there and back again leaves nothing to save
        e.js('CertStudio.act.undo()')
        assert e.js('CertStudio.state.doc.items.length') == 0
        e.js('CertStudio.act.redo()')
        assert e.js('CertStudio.state.doc.items.length') == whole
        assert e.js("document.querySelector('[data-saved-at]').textContent").startswith('Saved')
        assert not e.errors
