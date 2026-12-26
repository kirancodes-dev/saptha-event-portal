"""
tests/test_certificate_grid.py — UPG-816: the grid over the page of the
certificate editor, in headless Chromium against the real portal: its button
and key on a computer and a phone, the choice that stays, items that stop at
its lines, and a print without it.
"""
import base64

import pytest

from services_pdf_read import open_pdf, picture
from tests.test_certificate_issuing import site  # noqa: F401  (a fixture)
from tests.test_certificate_studio_editor import DOC, Design
from tests.test_certificate_studio_layers import Editor

MM = 72 / 25.4
SHOWN = "document.querySelectorAll('[data-over] .cs-m-grid, [data-over] .cs-m-dots, [data-over] .cs-m-band').length > 0"
PRINT = """CertStudio.postFile(CertStudio.data.urls.proof, {doc: CertStudio.state.doc, name: 'x'}).then(r => r.arrayBuffer())
    .then(b => { let t = ''; new Uint8Array(b).forEach(n => { t += String.fromCharCode(n); }); return btoa(t); })"""


def _again(e):
    """The page is opened once more, as on the next visit."""
    e.until('!CertStudio.save.dirty()')
    e.tab.reload()
    e.tab.wait_for_selector('.cs.is-ready')
    e.until('CertStudio.state.doc.items.length > 5')


def _lines(e, axis):
    return e.js(f'CertStudio.grid.lines(CertStudio.doc.size(CertStudio.state.doc)).{axis}s')


def _off(value, lines):
    return min(abs(value - one) for one in lines)


def test_the_button_and_the_key_show_and_hide_the_grid_on_a_computer(site):  # noqa: F811
    with Editor(site) as e:
        button = e.tab.locator('.cs-foot [data-act="grid"]')
        assert not e.js(SHOWN) and button.get_attribute('aria-pressed') == 'false'
        button.click()
        e.until(SHOWN)
        assert button.get_attribute('aria-pressed') == 'true'
        # Its middle lines lie on the middle of the page, so both sides are the same
        width, height = e.js('CertStudio.doc.size(CertStudio.state.doc)')
        xs, ys = _lines(e, 'x'), _lines(e, 'y')
        assert _off(width / 2, xs) < 0.01 and _off(height / 2, ys) < 0.01
        assert abs(xs[1] - xs[0] - 10 * MM) < 0.01
        # The size and the kind, in the small window beside the button
        e.tab.click('[data-act="grid-menu"]')
        window = e.tab.locator('.cs-pop--grid')
        window.get_by_role('button', name='20', exact=True).click()
        assert abs(_lines(e, 'x')[1] - _lines(e, 'x')[0] - 20 * MM) < 0.01
        window.get_by_role('button', name='Dots').click()
        e.until("document.querySelector('[data-over] .cs-m-dots')")
        window.get_by_role('button', name='Columns', exact=True).click()
        e.until("document.querySelectorAll('[data-over] .cs-m-band').length === 10")          # six columns, four rows
        # The window grew with it: still whole on the screen, and each setting is named once
        box = window.bounding_box()
        assert box['y'] >= 0 and box['y'] + box['height'] <= e.js('innerHeight')
        assert box['y'] + box['height'] <= e.tab.locator('[data-act="grid-menu"]').bounding_box()['y']
        words = window.inner_text()
        assert [words.count(each) for each in ('Space between', 'From the edge')] == [1, 1]
        window.get_by_role('button', name='Columns: smaller').click()
        e.until("document.querySelectorAll('[data-over] .cs-m-band').length === 9")
        e.tab.keyboard.press('Escape')
        # The choice stays for the next visit
        _again(e)
        e.until("document.querySelectorAll('[data-over] .cs-m-band').length === 9")
        e.tab.keyboard.press('g')
        e.until(f'!({SHOWN})')
        _again(e)
        assert not e.js(SHOWN) and button.get_attribute('aria-pressed') == 'false'
        assert e.errors == []


def test_the_grid_is_switched_in_the_menu_of_a_phone(site):  # noqa: F811
    with Editor(site, phone=True) as e:
        e.tab.locator('[data-act="top-menu"]').tap()
        e.tab.get_by_role('menuitemcheckbox', name='Grid').tap()
        e.until(SHOWN)
        e.tab.locator('[data-act="top-menu"]').tap()
        e.tab.get_by_role('menuitem', name='Size of the grid').tap()
        window = e.tab.locator('.cs-pop--grid')
        window.get_by_role('button', name='20', exact=True).tap()
        box = window.bounding_box()
        assert box['x'] >= 0 and box['x'] + box['width'] <= 390
        window.get_by_role('button', name='Close').tap()
        _again(e)
        e.until(SHOWN)
        assert abs(_lines(e, 'x')[1] - _lines(e, 'x')[0] - 20 * MM) < 0.01
        assert e.errors == []


@pytest.mark.parametrize('kind', ['squares', 'columns'])
def test_moved_and_resized_items_stop_at_the_grid(site, kind):  # noqa: F811
    with Editor(site) as e:
        made = Design(e)
        box = e.js("""(() => { CertStudio.state.change('Only one box', d => Object.assign({}, d, {items: []}));
            return CertStudio.insert([Object.assign(CertStudio.make.shape('rect'), {x: 101, y: 103, w: 131, h: 77})])[0].id; })()""")
        e.js(f"CertStudio.state.change('Its place', d => CertStudio.doc.edit(d, ['{box}'], () => ({{x: 101, y: 103, w: 131, h: 77}})))")
        item = lambda: made.item(box)                                                          # noqa: E731
        e.js(f"CertStudio.set('grid', Object.assign(CertStudio.grid.now(), {{on: true, kind: '{kind}', size: 20}}))")
        e.tab.wait_for_timeout(300)                              # the page has its size beside the open panel
        zoom, xs, ys = e.js('CertStudio.page.zoom'), _lines(e, 'x'), _lines(e, 'y')

        def go(place, lines):
            """How far to pull so that `place` comes to 3 pixels beside a line further on."""
            return (next(one for one in lines if one > place + 40) - place) * zoom + 3

        made.pull(made.at(box), (go(item()['x'], xs), go(item()['y'], ys)))
        assert _off(item()['x'], xs) < 0.02 and _off(item()['y'], ys) < 0.02
        right, foot = item()['x'] + item()['w'], item()['y'] + item()['h']
        made.pull(made.grip('se'), (go(right, xs), go(foot, ys)))
        moved = item()
        assert _off(moved['x'] + moved['w'], xs) < 0.02 and _off(moved['y'] + moved['h'], ys) < 0.02
        made.pull(made.grip('e'), (go(moved['x'] + moved['w'], xs), 0))
        assert _off(item()['x'] + item()['w'], xs) < 0.02
        # Not when lining up is off, not with Alt, and not when the grid is hidden
        for off, keys in (("CertStudio.set('snap', false)", {}), ("CertStudio.set('snap', true)", {'Alt': True}),
                          ("CertStudio.act.grid()", {})):
            e.js(off)
            made.pull(made.at(box), (go(item()['x'], xs), 0), **keys)
            assert _off(item()['x'], xs) > 1, off
        assert e.errors == []


def test_the_print_has_no_grid(site):  # noqa: F811
    with Editor(site) as e:
        design, plain = e.js(DOC), e.js(PRINT)
        e.tab.keyboard.press('g')
        e.until(SHOWN)
        with_grid = e.js(PRINT)
        assert e.js(DOC) == design
    pictures = []
    for text in (plain, with_grid):
        with open_pdf(base64.b64decode(text)) as pdf:
            pictures.append(picture(pdf[0], 1.0).convert('RGB').tobytes())
    assert pictures[0] == pictures[1]
