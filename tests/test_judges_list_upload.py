"""
tests/test_judges_list_upload.py — UPG-636: judges uploaded as a list get onto
the event's staff, as "Add judge" does it, and the page names who was left out.
"""
import io

from tests.test_integration_flow import _login, _unique
from tests.test_student_staff import campus  # noqa: F401  (campus is a fixture)


def _upload(c, text):
    resp = c['owner'].post(f"/spoc/upload_judges_csv/{c['mine']}", content_type='multipart/form-data',
                           data={'judges_csv': (io.BytesIO(text), 'judges.csv')})
    assert resp.status_code == 302
    with c['owner'].session_transaction() as s:
        return ' | '.join(m for _, m in s.pop('_flashes', []))


def _judges(c):
    staff = c['db'].collection('events').document(c['mine']).get().to_dict().get('staff') or []
    return sorted(s['email'] for s in staff if s['role'] == 'Judge')


def test_a_list_puts_judges_on_the_event_once_and_names_who_was_left_out(campus):  # noqa: F811
    c = campus
    new, judge, spoc = f"{_unique('new')}@test.edu", c['person']('Judge'), c['person']('ClubSPOC')
    # As Excel saves it: a mark before the first heading, an empty line at the end
    text = ('\ufeffname,email,expertise\n'
            f"Nila New,{new},Robotics\nJay Judge,{judge.upper()},\nAsha Student,{c['student']},\n"
            f"No Email,,\n,{_unique('x')}@test.edu,\nBad Address,not-an-email,\nSam Spoc,{spoc},\n,,\n").encode()
    said = _upload(c, text)
    assert _judges(c) == sorted([new, judge, spoc])
    assert "3 judges from the list on this event's staff (1 new, 2 with an account already)" in said
    assert 'Asha Student' in said and "registered as 'Student'" in said
    assert 'Line 5 (No Email): the email is missing' in said and 'Line 6' in said and 'the name is missing' in said
    assert "not-an-email isn't an email address" in said and 'Line 9' not in said
    again = _upload(c, text)
    assert _judges(c) == sorted([new, judge, spoc]) and '3 were on it before' in again


def test_both_open_the_event_in_their_judge_panel(campus):  # noqa: F811
    c = campus
    new, judge = f"{_unique('new')}@test.edu", c['person']('Judge')
    _upload(c, f'Name,Email\nNila New,{new}\nJay Judge,{judge}\n'.encode())
    title = c['db'].collection('events').document(c['mine']).get().to_dict()['title']
    account = c['db'].collection('users').document(new)
    assert account.get().to_dict()['role'] == 'Judge'
    from tests.test_integration_flow import PASSWORD
    from werkzeug.security import generate_password_hash
    account.update({'password': generate_password_hash(PASSWORD), 'verified': True, 'email_verified': True})   # they followed their link
    for email in (new, judge):
        client = _login(c['app'], email, 'Judge')
        assert title in client.get('/judge/dashboard').get_data(as_text=True)
        assert client.get(f"/judge/event/{c['mine']}").status_code == 200


def test_a_list_with_nobody_in_it_says_so(campus):  # noqa: F811
    assert "0 judges from the list" in _upload(campus, b'name,email\n')
