"""
tests/test_certificate_issue_browser.py — UPG-805: what the scripts of an
event's certificate page do, in headless Chromium against the real portal: a
list from Excel put right before it is saved, names put right in the check, the
picture of every certificate, and the bar while they are made. Nothing leaves
this computer (tests/test_phone_journey.py).
"""
import re
import time

import pytest

import services_certificate_people as people
import services_certificates as certs
from tests.headless import chromium, live_server
from tests.test_certificate_issue_centre import _use_design, _xlsx
from tests.test_certificate_issuing import site  # noqa: F401  (a fixture)
from tests.test_phone_journey import _login_in_browser, _routes

SIDEWAYS = 'document.documentElement.scrollWidth - innerWidth'


def _open(d, tab, base, event_id, errors):
    tab.on('pageerror', lambda e: errors.append(str(e)))
    tab.on('console', lambda m: 'Content Security Policy' in m.text and m.type == 'error' and errors.append(m.text))
    tab.on('dialog', lambda box: box.accept())
    _login_in_browser(tab, base, d['people']['owner'], 'ClubSPOC')
    tab.goto(f'{base}/certificates/events/{event_id}')


def _step(tab, key):
    link = tab.locator(f'[data-steps] a[href="#{key}"]')
    state = re.search(r'ci-step--(\w+)', link.get_attribute('class')).group(1)
    return state, link.locator('.ci-step__text').inner_text()


def test_from_an_excel_list_to_finished_certificates_in_the_browser(site, monkeypatch):  # noqa: F811
    d = site
    event_id = d['event']()
    _use_design(d, event_id)
    for name in ('Asha Rao', 'KIRAN B', 'Asha 🎓 Kumar'):
        d['reg'](event_id, name)
    book = _xlsx([['Name', 'Mail', 'Extra', 'Kind of certificate'], ['Ravi T', 'ravi@test.edu', 'Robots at work', 'Speaker'],
                  ['LATA K', 'lata@test', '', ''], ['', 'nobody@test.edu', '', ''], ['Sunil P', 'sunil@test.edu', '', 'Judgee']])
    real = certs.render
    monkeypatch.setattr(certs, 'render', lambda event, cert: time.sleep(0.5) or real(event, cert))
    monkeypatch.setenv('TASK_INLINE_TIMEOUT', '1')                            # the run goes on after its request
    p, browser = chromium()
    expect = pytest.importorskip('playwright.sync_api').expect     # the page's policy forbids evaluated text
    errors = []
    try:
        with live_server(d['app']) as server:
            context = browser.new_context(viewport={'width': 1280, 'height': 900})
            _routes(context, server.url)
            tab = context.new_page()
            _open(d, tab, server.url, event_id, errors)

            # A list: matched by hand, put right, and only then saved
            tab.set_input_files('#list-file', {'name': 'Guests.xlsx', 'buffer': book,
                                               'mimeType': 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'})
            tab.wait_for_selector('[data-row]')
            first = tab.locator('[data-row]').first
            assert 'ci-row--stop' in first.get_attribute('class')              # what is wrong stands first
            assert tab.locator('[data-save]').is_disabled() and '3 to put right' in tab.locator('[data-sum]').inner_text()
            tab.click('.ci-seen summary')
            tab.select_option('#column-2', 'topic')
            expect(tab.locator('[data-row="0"]')).to_contain_text('Robots at work')
            tab.fill('#row-1-email', 'lata@test.edu')
            tab.press('#row-1-email', 'Tab')
            tab.wait_for_selector('[data-row="1"].ci-row--look')
            tab.locator('[data-row="1"]').get_by_role('button', name='Write “Lata K”').click()
            tab.wait_for_selector('[data-row="1"].ci-row--ready')
            tab.locator('[data-row="2"]').get_by_role('button', name='Leave out').click()
            tab.wait_for_selector('[data-row="2"].ci-row--out')
            tab.select_option('#row-3-cert_type', 'judge')
            tab.wait_for_selector('[data-save]:not([disabled])')
            assert people.listed(event_id) == [] and tab.locator('[data-save]').inner_text() == 'Add 3 people'
            with tab.expect_navigation():
                tab.click('[data-save]')
            assert sorted((x['name'], x['cert_type'], x.get('topic') or '') for x in people.listed(event_id)) == [
                ('Lata K', 'participation', ''), ('Ravi T', 'speaker', 'Robots at work'), ('Sunil P', 'judge', '')]
            assert _step(tab, 'people') == ('done', '7 certificates for 7 people')

            # The check: every certificate is drawn, and names are put right without opening the page again
            tab.click('[data-steps] a[href="#check"]')
            expect(tab.locator('[data-steps] a[aria-current="step"]')).to_have_attribute('href', '#check')
            shown, code = (tab.locator(f'.ci-design__{x}').bounding_box() for x in ('look img', 'zoom'))
            assert code['y'] >= shown['y'] + shown['height']                  # nothing lies over the picture with its QR code
            expect(tab.locator('.ci-sheet .ci-face')).to_have_count(7)
            assert _step(tab, 'check') == ('you', '2 certificates to look at')
            row = tab.locator('#check-capitals [data-person]')
            assert row.locator('input[name=name]').input_value() == 'Kiran B'
            row.get_by_role('button', name='Write it so').click()
            tab.wait_for_selector('#check-capitals.is-done')
            assert _step(tab, 'check') == ('you', '1 certificate to look at')
            row = tab.locator('#check-letters [data-person]')
            row.locator('input[name=name]').fill('Asha Kumar')
            row.get_by_role('button', name='Save name').click()
            tab.wait_for_selector('[data-all-good]:not([hidden])')
            assert _step(tab, 'check') == ('done', 'Nothing wrong found')
            tab.fill('#sheet-q', 'kumar')
            expect(tab.locator('.ci-sheet .ci-face')).to_have_count(1)
            tab.locator('.ci-sheet button').first.click()
            assert tab.locator('[data-large-name]').inner_text() == 'Asha Kumar'
            expect(tab.locator('[data-large-page] svg')).to_contain_text(re.compile(r'Asha\s*Kumar'))
            tab.click('[data-large-close]')

            # Making them: the bar moves by itself, and the page says when it is done
            tab.select_option('#issue-which', 'all')
            assert tab.locator('[data-says]').inner_text() == 'Make and email 7 certificates'
            tab.goto(f'{server.url}/certificates/events/{event_id}?again=1#send')
            tab.wait_for_load_state('networkidle')
            expect(tab.locator('#step-send')).to_be_in_viewport()
            tab.select_option('#issue-which', 'all')
            tab.click('.ci-main__go')
            tab.wait_for_selector('.ci-run progress')
            expect(tab.locator('.ci-run', has_text=re.compile('[1-6] of 7 done')).first).to_be_visible(timeout=15000)
            tab.wait_for_selector('[data-steps] a[href="#send"].ci-step--done', timeout=20000)
            assert _step(tab, 'send') == ('done', '7 made') and tab.locator('.ci-main').count() == 0
            tab.wait_for_load_state('networkidle')
            expect(tab.locator('#step-send')).to_be_in_viewport()              # not pushed away by what loads above it
            assert {c['name'] for c in certs.for_event(event_id)} == {
                'Asha Rao', 'Kiran B', 'Asha Kumar', 'Ravi T', 'Lata K', 'Sunil P', 'Test User'}
            tab.set_viewport_size({'width': 375, 'height': 812})
            assert tab.evaluate(SIDEWAYS) <= 0
        assert errors == []
    finally:
        browser.close()
        p.stop()
