"""
tests/test_event_picture.py — UPG-867: an organiser chooses the event's picture on
their phone or computer. It is made smaller, loses the place it was taken, and shows
on the event's page; it can be taken off again, and an address that isn't a
picture's is refused with the form kept as typed.
"""
import datetime
import io

import pytest
from PIL import Image

import services_event_picture as pictures
import services_registration_state as rs
from tests.headless import chromium, live_server
from tests.test_integration_flow import _create_event, _login, _unique, _user


def _photo(size=(3000, 1500), kind='JPEG', mode='RGB', colour=(180, 30, 40), **extra):
    out = io.BytesIO()
    Image.new(mode, size, colour).save(out, kind, **extra)
    return out.getvalue()


@pytest.fixture
def kept(monkeypatch):
    """What is stored, by its path; the address is one the page may show."""
    import utils_storage
    files = {}

    def keep(data, path, content_type):
        files[path] = (data, content_type)
        return f'http://127.0.0.1:5000/static/uploads/{path.replace("/", "_")}'
    monkeypatch.setattr(utils_storage, 'upload_file', keep)
    return files


@pytest.fixture
def spoc(real_app):
    app, db = real_app
    email = f"{_unique('spoc')}@test.edu"
    _user(db, email, 'ClubSPOC', 'Asha Rao')
    client = _login(app, email, 'ClubSPOC')
    day = (rs.today() + datetime.timedelta(days=20)).isoformat()
    return {'app': app, 'db': db, 'email': email, 'client': client, 'day': day,
            'event': _create_event(client, db, _unique('Picture Event'), day, team=False)}


def _send(client, data, name='photo.jpg'):
    return client.post('/spoc/event-picture', data={'picture': (io.BytesIO(data), name)}, content_type='multipart/form-data')


def test_a_phones_photo_is_made_smaller_and_forgets_where_it_was_taken():
    exif = Image.Exif()
    exif[274] = 6                                     # held upright
    exif.get_ifd(0x8825)[1] = 'N'                     # a position
    exif[271] = 'PhoneMaker'
    clean = pictures.jpeg(_photo((3000, 1500), exif=exif.tobytes()))
    image = Image.open(io.BytesIO(clean))
    assert image.format == 'JPEG' and image.size == (800, 1600)      # turned the right way up, 1600 at most
    assert not dict(image.getexif()) and b'PhoneMaker' not in clean
    see_through = Image.open(io.BytesIO(pictures.jpeg(_photo((800, 400), 'PNG', 'RGBA', (0, 0, 0, 0)))))
    assert see_through.getpixel((5, 5)) == (255, 255, 255)


@pytest.mark.parametrize('data, says', [
    (b'', 'Choose a picture'), (b'<svg onload="alert(1)">', "isn't a picture"), (b'%PDF-1.4', "isn't a picture"),
    (_photo((200, 100)), 'blurred'), (_photo((500, 300), 'GIF', 'P', 0), "isn't a picture"),
    (b'\xff\xd8' + b'0' * (pictures.MAX_BYTES + 1), '12 MB')])
def test_what_cant_be_used_is_said_in_plain_words(data, says, spoc, kept):
    answer = _send(spoc['client'], data)
    assert answer.status_code == 400 and says in answer.json['error'] and not kept


def test_only_people_who_make_events_can_send_one(spoc, kept):
    app, db = spoc['app'], spoc['db']
    assert _send(app.test_client(), _photo()).status_code in (302, 401)
    for role in ('Student', 'Judge', 'Volunteer', 'EventCoordinator'):
        email = f"{_unique(role.lower())}@test.edu"
        _user(db, email, role, 'Somebody Else')
        assert _send(_login(app, email, role), _photo()).status_code in (302, 403), role
    assert not kept
    answer = _send(spoc['client'], _photo())
    assert answer.status_code == 200 and answer.json['url'].startswith('/static/uploads/event-pictures_')
    (path, (data, kind)), = kept.items()
    assert kind == 'image/jpeg' and len(data) < 200_000 and path.startswith('event-pictures/')


@pytest.mark.parametrize('address, fine', [
    ('https://example.test/a b.png', False), ('http://example.test/a.png', False), ('javascript:alert(1)', False),
    ("https://example.test/x');color:red", False), ('//example.test/a.png', False), ('/static/uploads/a.jpg', True),
    ('https://example.test/poster.jpg?size=2', True), ('https://example.test/Poster_(1).jpg', True)])
def test_an_address_is_a_web_pictures(address, fine, spoc):
    assert pictures.address_ok(address) is fine
    db, event = spoc['db'], spoc['event']
    db.collection('events').document(event).update({'banner_url': '/static/img/campus-800.webp'})
    answer = spoc['client'].post(f'/spoc/edit_event/{event}', data={
        'title': 'A New Title', 'banner_url': address, 'banner_sent': '1'})
    now = db.collection('events').document(event).get().to_dict()
    if fine:
        assert now['banner_url'] == address and now['title'] == 'A New Title'
    else:                                              # said, and what was typed is still there
        assert now['banner_url'] == '/static/img/campus-800.webp' and now['title'] != 'A New Title'
        assert answer.status_code == 200 and b'must start with https://' in answer.data and b'A New Title' in answer.data


def test_a_picture_is_taken_off_and_an_older_form_keeps_it(spoc):
    db, event = spoc['db'], spoc['event']
    look = lambda: db.collection('events').document(event).get().to_dict().get('banner_url') or ''
    db.collection('events').document(event).update({'banner_url': '/static/img/campus-800.webp'})
    spoc['client'].post(f'/spoc/edit_event/{event}', data={'title': 'Same Title', 'banner_url': ''})
    assert look() == '/static/img/campus-800.webp'      # a page opened before the update says nothing about it
    spoc['client'].post(f'/spoc/edit_event/{event}', data={'title': 'Same Title', 'banner_url': '', 'banner_sent': '1'})
    assert look() == ''


def test_an_organiser_chooses_a_picture_on_a_phone(spoc, tmp_path, monkeypatch):
    import utils_storage
    monkeypatch.setattr(utils_storage, 'upload_file', lambda data, path, kind: '/static/img/campus-800.webp')
    photo = tmp_path / 'IMG_2041.jpg'
    noise = Image.effect_noise((2400, 1800), 60).convert('RGB')      # as heavy as a real photo
    noise.save(photo, 'JPEG', quality=92)
    assert photo.stat().st_size > 1_000_000
    app, db, event = spoc['app'], spoc['db'], spoc['event']
    with live_server(app) as server:
        p, browser = chromium()
        try:
            context = browser.new_context(viewport={'width': 375, 'height': 812}, has_touch=True, service_workers='block')
            name = app.config.get('SESSION_COOKIE_NAME', 'session')
            context.add_cookies([{'name': name, 'value': spoc['client'].get_cookie(name).value, 'url': server.url}])
            page = context.new_page()
            page.set_default_timeout(15000)
            weights = []
            page.on('request', lambda r: weights.append(len(r.post_data_buffer or b'')) if r.url.endswith('/spoc/event-picture') else None)
            page.goto(f'{server.url}/spoc/edit_event/{event}', wait_until='load')
            page.set_input_files('[data-picture-file]', str(photo))
            page.wait_for_selector('[data-picture-shown]:not([hidden]) img')
            assert 'kept when you save' in page.inner_text('[data-picture-says]')
            assert weights and weights[0] < photo.stat().st_size      # made smaller on the phone already
            assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
            with page.expect_navigation():
                page.click('button[type=submit]:has-text("Save")')
            assert db.collection('events').document(event).get().to_dict()['banner_url'] == '/static/img/campus-800.webp'
            page.goto(f'{server.url}/event/{event}', wait_until='load')
            assert 'campus-800.webp' in page.inner_html('body')
            # a file that isn't a picture: said, and the one before stays
            page.goto(f'{server.url}/spoc/edit_event/{event}', wait_until='load')
            page.set_input_files('[data-picture-file]', {'name': 'notes.jpg', 'mimeType': 'image/jpeg', 'buffer': b'not a picture'})
            page.wait_for_selector('[data-picture-says].text-danger')
            assert "isn't a picture" in page.inner_text('[data-picture-says]')
            assert page.input_value('[name=banner_url]') == '/static/img/campus-800.webp'
            page.click('[data-picture-remove]')
            assert page.input_value('[name=banner_url]') == '' and page.is_hidden('[data-picture-shown]')
        finally:
            browser.close()
            p.stop()
