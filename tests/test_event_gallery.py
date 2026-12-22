"""
tests/test_event_gallery.py — UPG-170: event photo gallery.

1. An uploaded photo is re-encoded with GPS removed and served through a signed link.
2. Only the event's staff can upload or delete (others 403).
3. A photo selected as evidence appears in the NAAC report export.
4. A takedown request reaches the organiser and hides the photo once accepted.
"""
import io
import zipfile

from PIL import Image

import services_gallery as sg
from tests.test_naac import _geotagged_jpeg, world  # noqa: F401,F811  (the NAAC fixture)


def _upload(client, event_id, data, name='crowd.jpg'):
    return client.post(f'/event/{event_id}/gallery/upload', data={'photos': (io.BytesIO(data), name), 'caption': 'Crowd'},
                       content_type='multipart/form-data')


def test_a_photo_is_reencoded_without_gps_and_served_through_a_signed_link(world):  # noqa: F811
    d = world
    event_id = d['event']('Photo Day')
    assert _upload(d['owner'], event_id, _geotagged_jpeg()).status_code == 302
    (photo,) = sg.photos_for(d['db'], event_id)
    assert photo['geotag'] and photo['key'].startswith(f'gallery/{event_id}/')   # kept for staff, off the file
    page = d['student'].get(f'/event/{event_id}/gallery').get_data(as_text=True)
    import re
    src = re.search(r'src="(/gallery/photo/[^"]+)"', page).group(1)
    served = d['student'].get(src)
    assert served.status_code == 200 and served.mimetype == 'image/jpeg'
    image = Image.open(io.BytesIO(served.data))
    assert image.format == 'JPEG' and 0x8825 not in image.getexif()            # no GPS
    assert d['student'].get(f"/gallery/photo/{photo['id']}").status_code == 404   # the bare ID is no link
    with d['app'].app_context():
        assert sg.read_link(src.rsplit('/', 1)[1] + 'x') is None                 # a forged link is refused
    with d['app'].app_context():
        import itsdangerous
        old = itsdangerous.URLSafeTimedSerializer(d['app'].config['SECRET_KEY'], salt=sg._SALT)
        token = old.dumps(photo['id'])
    import time
    real = time.time
    try:
        time.time = lambda: real() + sg.LINK_SECONDS + 5
        with d['app'].app_context():
            assert sg.read_link(token) is None                                  # an expired link is refused
    finally:
        time.time = real


def test_only_the_events_staff_upload_or_delete(world):  # noqa: F811
    d = world
    event_id = d['event']('Staff Only')
    assert _upload(d['other'], event_id, _geotagged_jpeg()).status_code == 403
    assert _upload(d['student'], event_id, _geotagged_jpeg()).status_code == 403
    assert d['student'].get(f'/event/{event_id}/gallery/manage').status_code == 403
    _upload(d['owner'], event_id, _geotagged_jpeg())
    (photo,) = sg.photos_for(d['db'], event_id)
    assert d['other'].post(f"/gallery/{photo['id']}/delete").status_code == 403
    assert d['student'].post(f"/gallery/{photo['id']}/delete").status_code == 403
    assert sg.get(d['db'], photo['id'])
    assert d['owner'].post(f"/gallery/{photo['id']}/delete").status_code == 302
    assert not sg.get(d['db'], photo['id'])


def test_a_photo_used_as_evidence_is_in_the_naac_export(world):  # noqa: F811
    d = world
    event_id = d['event']('Evidence Day')
    d['db'].collection('events').document(event_id).update({'naac_category': 'Seminar / conference'})
    _upload(d['owner'], event_id, _geotagged_jpeg())
    (photo,) = sg.photos_for(d['db'], event_id)
    assert d['owner'].post(f"/gallery/{photo['id']}/evidence").status_code == 302
    d['owner'].post(f"/gallery/{photo['id']}/evidence")   # twice: still one file
    import services_naac
    files = services_naac.get_report(d['db'], event_id).get('files') or []
    assert len(files) == 1 and files[0]['kind'] == 'photo' and files[0]['geotag']
    archive = zipfile.ZipFile(io.BytesIO(d['admin'].get(f"/naac/report.zip?year={d['year']}").data))
    assert any(photo['id'] in n for n in archive.namelist()), archive.namelist()


def test_a_takedown_request_reaches_the_organiser_and_hides_the_photo_once_accepted(world):  # noqa: F811
    d = world
    event_id = d['event']('Takedown Day')
    _upload(d['owner'], event_id, _geotagged_jpeg())
    (photo,) = sg.photos_for(d['db'], event_id)
    d['student'].post(f"/gallery/{photo['id']}/takedown", data={'reason': 'I am in this photo, please remove it'})
    (req,) = sg.takedowns_for(d['db'], event_id)
    notes = [n.to_dict() for n in d['db'].collection('notifications_v2').stream()
             if (n.to_dict() or {}).get('user_email') == d['email']['owner']]
    assert any(n.get('type', n.get('notif_type')) == 'photo_takedown' or 'takedown' in str(n).lower() for n in notes)
    assert 'I am in this photo' in d['owner'].get(f'/event/{event_id}/gallery/manage').get_data(as_text=True)
    assert sg.photos_for(d['db'], event_id)                                     # still shown until decided
    assert d['other'].post(f"/gallery/takedown/{req['id']}/accept").status_code == 403
    d['owner'].post(f"/gallery/takedown/{req['id']}/accept")
    assert sg.photos_for(d['db'], event_id) == []
    assert photo['id'] not in d['student'].get(f'/event/{event_id}/gallery').get_data(as_text=True)


def test_the_event_page_and_the_organiser_page_link_the_gallery(world):  # noqa: F811
    d = world
    event_id = d['event']('Linked Day')
    d['db'].collection('events').document(event_id).update({'status': 'approved'})
    assert f'/event/{event_id}/gallery' in d['student'].get(f'/event/{event_id}').get_data(as_text=True)
    review = d['owner'].get(f'/spoc/event/{event_id}/review').get_data(as_text=True)
    assert f'/event/{event_id}/gallery/manage' in review and f'/spoc/event/{event_id}/volunteers' in review
    assert d['owner'].get(f'/spoc/event/{event_id}/volunteers').status_code == 200
