"""
tests/test_no_unused_settings.py — UPG-628: the SPOC's pages keep nothing that
nothing reads. "Participants submit" in the wizard changed nothing (what teams
send is chosen on the Submissions page), and certificate files sent from the
console were never printed (the certificate design page does that).
"""
import io
import os
import re

from tests.test_event_creation import _create, _event_id, _form, _get, spoc  # noqa: F401

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def test_the_wizard_no_longer_asks_what_nothing_reads(spoc):  # noqa: F811
    page = spoc['client'].get('/spoc/create_event').get_data(as_text=True)
    assert 'submission_type' not in page and 'Participants submit' not in page
    assert 'data-submissions-note' in page and 'Submissions page' in page
    event_id = _event_id(_create(spoc['client'], _form('hackathon', 'Build Night', submission_type='file')))
    assert 'submission_type' not in str(_get(spoc['db'], event_id))


def test_an_edit_keeps_what_the_event_holds_for_its_online_test(spoc):  # noqa: F811
    """The wizard wrote its unused setting over the place the quiz questions live in."""
    event_id = _event_id(_create(spoc['client'], _form('hackathon', 'Build Day')))
    ref, asked = spoc['db'].collection('events').document(event_id), [{'q': '2 + 2?', 'answer': '4'}]
    ref.update({'form_schema': {'quiz_questions': asked}})
    resp = spoc['client'].post(f'/spoc/edit_event/{event_id}', data=_form('hackathon', 'Build Day, renamed'))
    assert resp.status_code == 302
    after = _get(spoc['db'], event_id)
    assert after['title'] == 'Build Day, renamed' and after['form_schema']['quiz_questions'] == asked


def test_certificate_files_go_to_the_page_that_prints_them(spoc):  # noqa: F811
    event_id = _event_id(_create(spoc['client'], _form('workshop', 'Solder and Learn')))
    console = spoc['client'].get('/spoc/dashboard').get_data(as_text=True)
    assert '/spoc/upload_cert_templates/' not in console and f'/certificates/events/{event_id}#design' in console
    resp = spoc['client'].post(f'/spoc/upload_cert_templates/{event_id}', content_type='multipart/form-data',
                               data={'participation': (io.BytesIO(b'png'), 'c.png')})
    assert resp.status_code == 302 and resp.headers['Location'].endswith(f'/certificates/events/{event_id}#design')
    said = spoc['client'].get(f'/certificates/events/{event_id}').get_data(as_text=True)
    assert 'Nothing was saved' in said
    assert not spoc['db'].collection('cert_templates').document(f'{event_id}_participation').get().exists


def test_no_code_writes_either_setting():
    for name in sorted(os.listdir(ROOT)):
        if name.endswith('.py'):
            with open(os.path.join(ROOT, name), encoding='utf-8') as f:
                assert not re.search(r"submission_type|'cert_templates'|cert_name_pos", f.read()), name
