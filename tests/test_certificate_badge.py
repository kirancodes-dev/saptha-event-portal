"""
tests/test_certificate_badge.py — UPG-823 on the real database layer: the
digital badge of a certificate. It fits the published Open Badges 3.0 schema,
its signature is checked with the key at the address it names, a certificate
that was taken back or replaced shows as such, nothing private is in it, its
owner and anybody with the link find it, and without a key all is as before.

tests/data/ob_v3p0_achievementcredential.rules.json: the rules of
https://purl.imsglobal.org/spec/ob/v3p0/schema/json/ob_v3p0_achievementcredential_schema.json
(1EdTech), without its explanations.
"""
import base64
import datetime
import gzip
import hashlib
import io
import json
import os
import re
import struct
import threading
import zlib
from urllib.parse import urlsplit

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import ec, rsa
from cryptography.hazmat.primitives.serialization import Encoding, NoEncryption, PrivateFormat
from PIL import Image

import atomic_docs
import services_certificate_badge as badge
import services_certificate_changes as changes
import services_certificate_views as views
import services_certificates as certs
from services_certificate_badge_picture import KINDS, picture_of, word
from tests.test_certificate_delivery import _issue, mail, site  # noqa: F401  (fixtures)
from tests.test_integration_flow import _login, _unique, _user

with open(os.path.join(os.path.dirname(__file__), 'data', 'ob_v3p0_achievementcredential.rules.json'), encoding='utf-8') as f:
    RULES = json.load(f)
BROWSER = {'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8'}


def _new_key(key=None) -> str:
    key = key or rsa.generate_private_key(public_exponent=65537, key_size=2048)
    return base64.b64encode(key.private_bytes(Encoding.PEM, PrivateFormat.PKCS8, NoEncryption())).decode()


FIRST, SECOND = _new_key(), _new_key()


@pytest.fixture
def made(site, monkeypatch):  # noqa: F811
    """An event with Asha's and Ravi's certificates issued, and a key for badges."""
    monkeypatch.setenv(badge.SETTING, FIRST)
    monkeypatch.setattr(badge, 'STATUS_SECONDS', 0)                # every look at the status is a new one
    d = dict(site)
    d['event_id'] = d['event']()
    d['asha'], d['ravi'] = d['person'](d['event_id'], 'Asha Rao'), d['person'](d['event_id'], 'Ravi Kumar')
    _issue(d, d['event_id'])
    d['cert'] = {c['email']: c for c in certs.for_event(d['event_id'])}
    d['number'] = d['cert'][d['asha']]['number']
    d['me'] = _login(d['app'], d['asha'], 'Student')
    return d


# ── A small checker of JSON Schema (draft 2019-09): the words the published schema uses ──

TYPES = {'object': dict, 'array': list, 'string': str, 'boolean': bool, 'null': type(None)}
KNOWN = {'$defs', '$ref', '$schema', 'additionalItems', 'additionalProperties', 'allOf', 'anyOf', 'contains', 'enum', 'format',
         'items', 'minItems', 'oneOf', 'pattern', 'properties', 'propertyNames', 'required', 'type'}


def _is(value, name):
    if name in ('number', 'integer'):
        return not isinstance(value, bool) and isinstance(value, int if name == 'integer' else (int, float))
    return isinstance(value, TYPES[name])


def _formatted(value, form):
    try:
        if form == 'date-time':
            return 'T' in value and datetime.datetime.fromisoformat(value.replace('Z', '+00:00')).tzinfo is not None
        if form == 'date':
            return bool(datetime.date.fromisoformat(value))
    except ValueError:
        return False
    raise AssertionError(f'unknown format {form}')


def faults(value, rule, at='$'):
    """What in `value` doesn't fit the rule."""
    if rule is True or rule is False:
        return [] if rule else [f'{at}: not allowed']
    assert set(rule) <= KNOWN, set(rule) - KNOWN                     # no word of the schema is passed over
    out = []
    if '$ref' in rule:
        assert rule['$ref'].startswith('#/$defs/')
        out += faults(value, RULES['$defs'][rule['$ref'][8:]], at)
    if 'type' in rule and not any(_is(value, t) for t in ([rule['type']] if isinstance(rule['type'], str) else rule['type'])):
        return out + [f"{at}: not {rule['type']}"]
    if 'enum' in rule and value not in rule['enum']:
        out.append(f'{at}: {value!r} is not one of the choices')
    if isinstance(value, str):
        if 'pattern' in rule and not re.search(rule['pattern'], value):
            out.append(f'{at}: {value!r} has another pattern')
        if 'format' in rule and not _formatted(value, rule['format']):
            out.append(f"{at}: {value!r} is no {rule['format']}")
    if isinstance(value, dict):
        out += [f'{at}: {k} is missing' for k in rule.get('required', []) if k not in value]
        known = rule.get('properties', {})
        for k, v in value.items():
            out += faults(v, known[k] if k in known else rule.get('additionalProperties', True), f'{at}.{k}')
            out += faults(k, rule.get('propertyNames', True), f'{at}.{k}')
    if isinstance(value, list):
        if len(value) < rule.get('minItems', 0):
            out.append(f'{at}: too few')
        items = rule.get('items', True)
        for i, v in enumerate(value):
            each = (items[i] if i < len(items) else rule.get('additionalItems', True)) if isinstance(items, list) else items
            out += faults(v, each, f'{at}[{i}]')
        if 'contains' in rule and all(faults(v, rule['contains'], at) for v in value):
            out.append(f'{at}: what it must contain is missing')
    for part in rule.get('allOf', []):
        out += faults(value, part, at)
    for name, enough in (('anyOf', lambda n: n >= 1), ('oneOf', lambda n: n == 1)):
        if name in rule:
            tried = [faults(value, part, at) for part in rule[name]]
            if not enough(sum(not t for t in tried)):
                out.append(f'{at}: fits {sum(not t for t in tried)} of {name}: ' + '; '.join(min((t for t in tried if t), key=len, default=[])))
    return out


# ── What a program that checks badges does ──────────────────────────────────

def _path(url):
    parts = urlsplit(url)
    assert f'{parts.scheme}://{parts.netloc}' == urlsplit(badge.base())._replace(path='').geturl(), url
    return parts.path


def _checked(client, jws):
    """The record inside, once its signature fits the key at the address it names."""
    header = jwt.get_unverified_header(jws)
    assert set(header) == {'alg', 'kid', 'typ'} and (header['alg'], header['typ']) == ('RS256', 'JWT')
    answer = client.get(_path(header['kid']))
    assert answer.status_code == 200 and answer.headers['Access-Control-Allow-Origin'] == '*'
    return jwt.decode(jws, jwt.PyJWK(answer.get_json()).key, algorithms=['RS256'])


def _status(client, record):
    """Does the status list say that this badge was revoked?"""
    entry = record['credentialStatus']
    answer = client.get(_path(entry['statusListCredential']))
    assert answer.status_code == 200
    given = _checked(client, answer.get_data(as_text=True))
    subject = given['credentialSubject']
    assert given['type'] == ['VerifiableCredential', 'BitstringStatusListCredential'] and given['id'] == entry['statusListCredential']
    assert (subject['type'], subject['statusPurpose']) == ('BitstringStatusList', entry['statusPurpose']) == ('BitstringStatusList', 'revocation')
    assert subject['encodedList'][0] == 'u'
    text = subject['encodedList'][1:]
    bits = gzip.decompress(base64.urlsafe_b64decode(text + '=' * (-len(text) % 4)))
    assert len(bits) >= 16 * 1024
    place = int(entry['statusListIndex'])
    return bool(bits[place // 8] & (0x80 >> place % 8))


def _inside(png):
    """The record inside a picture, read chunk by chunk as the PNG standard says."""
    assert png[:8] == b'\x89PNG\r\n\x1a\n'
    at, found = 8, []
    while at < len(png):
        size, = struct.unpack('>I', png[at:at + 4])
        kind, data = png[at + 4:at + 8], png[at + 8:at + 8 + size]
        assert struct.unpack('>I', png[at + 8 + size:at + 12 + size])[0] == zlib.crc32(kind + data)
        if kind == b'iTXt':
            name, _, rest = data.partition(b'\0')
            assert rest[:2] == b'\0\0'                               # not compressed
            _, _, text = rest[2:].split(b'\0', 2)
            found.append((name, text.decode()))
        at += 12 + size
    [(name, text)] = found
    assert name == b'openbadgecredential'
    return text


def _claims(jws):
    return jwt.decode(jws, options={'verify_signature': False})


# ── Criterion 1 ─────────────────────────────────────────────────────────────

def test_the_record_fits_the_published_schema(made):
    d = made
    png = d['me'].get(f"/badges/{d['number']}.png")
    assert png.status_code == 200 and png.mimetype == 'image/png'
    assert f"Badge-{d['number']}.png" in png.headers['Content-Disposition']
    record = _checked(d['visitor'], _inside(png.data))
    assert faults(record, RULES) == []

    cert, issued = d['cert'][d['asha']], record['validFrom']
    assert record['@context'][0] == 'https://www.w3.org/ns/credentials/v2'
    assert (record['iss'], record['jti'], record['sub']) == (record['issuer']['id'], record['id'], record['credentialSubject']['id'])
    assert datetime.datetime.fromisoformat(issued.replace('Z', '+00:00')).timestamp() == record['nbf']
    subject = record['credentialSubject']
    assert subject['activityStartDate'].startswith('2031-03-03')
    assert cert['data']['event_title'] in subject['achievement']['name']
    assert subject['achievement']['criteria']['narrative'].startswith('Given for participating in ')
    assert record['issuer']['name'] and record['evidence'][0]['id'].endswith(f"/verify/{d['number']}")

    # the checker itself finds what is wrong
    for spoil in (lambda r: r.pop('issuer'), lambda r: r.update(validFrom='3 March'), lambda r: r['type'].pop(),
                  lambda r: r['credentialSubject'].pop('achievement'), lambda r: r['credentialSubject']['achievement'].pop('criteria'),
                  lambda r: r['credentialSubject']['achievement']['image'].update(colour='red')):
        bad = json.loads(json.dumps(record))
        spoil(bad)
        assert faults(bad, RULES)


@pytest.mark.parametrize('kind', list(certs.TYPES))
def test_every_kind_of_certificate_has_its_badge(kind, monkeypatch, real_app):
    monkeypatch.setenv(badge.SETTING, FIRST)
    cert = {'number': f'SE-TEST-{kind[:4].upper()}-{len(kind):04d}-X', 'version': 1, 'event_id': 'ev', 'cert_type': kind, 'position': 4,
            'name': 'ಆಶಾ Rao', 'email': None, 'issued_at': datetime.datetime(2026, 5, 4, 3, 2, 1, 999),
            'data': {'event_title': 'Tech “Fest” <2026>', 'date': '2026-05-01', 'end_date': '2026-05-03'}}
    with real_app[0].app_context():
        for own in (False, True):
            assert faults(badge.credential(cert, own), RULES) == []
        record = badge.credential(cert, True)
        assert (record['validFrom'], [i['identityType'] for i in record['credentialSubject']['identifier']]) == ('2026-05-04T03:02:01Z', ['name'])
        image = Image.open(io.BytesIO(badge.picture(cert)))
    assert image.size == (720, 720) and image.mode == 'RGBA'
    assert image.getpixel((2, 2))[3] == 0 and image.getpixel((360, 420))[3] == 255        # clear outside, full inside
    assert word(kind, '4th') in record['credentialSubject']['achievement']['name']


def test_each_kind_of_certificate_has_a_picture_of_its_own():
    assert set(KINDS) == set(certs.TYPES)
    brand = {'name': 'Example College', 'primary': '#ffffff', 'accent': '#ffffff'}               # the hardest colours
    assert len({hashlib.sha256(picture_of(k, 'Fest', '4th', brand)).hexdigest() for k in KINDS}) == len(KINDS)


# ── Criterion 2 ─────────────────────────────────────────────────────────────

def test_one_altered_letter_fails(made):
    d = made
    jws = d['visitor'].get(f"/badges/{d['number']}/v1").get_data(as_text=True)
    _checked(d['visitor'], jws)
    head, body, mark = jws.split('.')
    name = base64.urlsafe_b64decode(body + '=' * (-len(body) % 4)).replace(b'Asha Rao', b'Asha Roy')
    forged = base64.urlsafe_b64encode(name).rstrip(b'=').decode()
    for bad in (f'{head}.{forged}.{mark}', f"{head}.{body}.{'B' if mark[0] != 'B' else 'C'}{mark[1:]}"):
        with pytest.raises(jwt.InvalidSignatureError):
            _checked(d['visitor'], bad)


def test_the_issuers_page_leads_to_the_key_which_is_only_the_public_one(made):
    d = made
    page = d['visitor'].get('/badges/issuer', headers=BROWSER)
    assert page.mimetype == 'text/html' and 'Accept' in page.headers['Vary']
    link = re.search(r'href="(/badges/keys/[\w-]+)"', page.get_data(as_text=True)).group(1)
    jws = d['visitor'].get(f"/badges/{d['number']}/v1").get_data(as_text=True)
    assert _path(jwt.get_unverified_header(jws)['kid']) == link
    assert set(d['visitor'].get(link).get_json()) == {'kty', 'n', 'e', 'alg', 'use', 'kid'}       # and never d, p or q

    profile = d['visitor'].get('/badges/issuer').get_json()                                       # a program
    assert profile['id'] == _claims(jws)['iss'] and profile['type'] == ['Profile']
    assert faults({k: v for k, v in profile.items() if k != '@context'}, RULES['$defs']['Profile']) == []
    assert d['visitor'].get('/badges/keys/unknown').status_code == 404


def test_badges_of_an_older_key_can_still_be_checked(made, monkeypatch):
    d = made
    old = d['visitor'].get(f"/badges/{d['number']}/v1").get_data(as_text=True)
    monkeypatch.setenv(badge.SETTING, SECOND)
    new = d['visitor'].get(f"/badges/{d['number']}/v1").get_data(as_text=True)
    assert jwt.get_unverified_header(old)['kid'] != jwt.get_unverified_header(new)['kid']
    assert _checked(d['visitor'], old)['id'] == _checked(d['visitor'], new)['id']
    monkeypatch.delenv(badge.SETTING)
    assert _checked(d['visitor'], old)                                                            # also with no key at all


# ── Criterion 3 ─────────────────────────────────────────────────────────────

def _gone(d, number):
    for path in (f'/badges/{number}.png', f'/badges/{number}.jwt', f'/badges/{number}/v1'):
        assert d['me'].get(path).status_code == 410, path


def test_a_certificate_taken_back_shows_in_the_status(made):
    d, n = made, made['number']
    record = _claims(_inside(d['me'].get(f'/badges/{n}.png').data))
    other = _claims(d['visitor'].get(f"/badges/{d['cert'][d['ravi']]['number']}/v1").get_data(as_text=True))
    assert not _status(d['visitor'], record) and not _status(d['visitor'], other)

    changes.revoke(d['db'], n, 'spoc@test.edu', 'Issued by mistake')
    assert _status(d['visitor'], record) and not _status(d['visitor'], other)
    _gone(d, n)
    page = d['visitor'].get(f'/badges/{n}')
    assert page.status_code == 302 and page.headers['Location'].endswith(f'/verify/{n}')
    assert f'/badges/{n}' not in d['visitor'].get(f'/verify/{n}').get_data(as_text=True)
    assert f'/badges/{n}' not in d['me'].get('/certificates/mine').get_data(as_text=True)

    # valid again: what was revoked stays revoked, a new download counts
    changes.restore(d['db'], n, 'spoc@test.edu')
    again = _claims(d['me'].get(f'/badges/{n}.jwt').get_data(as_text=True))
    assert _status(d['visitor'], record) and not _status(d['visitor'], again)
    changes.revoke(d['db'], n, 'spoc@test.edu', 'Once more')
    assert _status(d['visitor'], again)


def test_a_replaced_certificate_shows_in_the_status(made):
    d, n = made, made['number']
    record = _claims(_inside(d['me'].get(f'/badges/{n}.png').data))
    d['me'].post(f'/certificates/c/{n}/correction', data={'new_name': 'Asha S. Rao'})
    [asked] = changes.for_event(d['db'], d['event_id'])
    d['owner'].post(f"/certificates/events/{d['event_id']}/corrections/{asked['id']}/approve")
    assert certs.by_number(n)['version'] == 2
    assert _status(d['visitor'], record)
    assert d['me'].get(f'/badges/{n}/v1').status_code == 410 and d['me'].get(f'/badges/{n}/v3').status_code == 404
    new = _checked(d['visitor'], _inside(d['me'].get(f'/badges/{n}.png').data))
    assert new['id'].endswith('/v2') and not _status(d['visitor'], new)
    assert new['credentialSubject']['identifier'][0]['identityHash'] == 'Asha S. Rao'


def test_every_badge_has_its_own_place_also_when_many_are_asked_at_once(real_app, monkeypatch):
    monkeypatch.setattr(badge, 'PLACES', 24)                      # so narrow that they get in each other's way
    monkeypatch.setattr(badge, 'STATUS', _unique('badge_status'))
    got, wrong = {}, []

    def ask(number):
        try:
            with real_app[0].app_context():
                got.setdefault(number, set()).add(badge.status_place(number, 1))
        except Exception as exc:
            wrong.append(exc)
    threads = [threading.Thread(target=ask, args=(f'SE-{i % 8}',)) for i in range(16)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert wrong == [] and all(len(places) == 1 for places in got.values())
    assert len(set.union(*got.values())) == 8 == len(atomic_docs.every(badge.STATUS))


# ── Criterion 4 ─────────────────────────────────────────────────────────────

def test_nothing_private_is_in_the_badge(made):
    d = made
    reg = certs.by_number(d['number'])['reg_id']
    assert reg
    own = _claims(_inside(d['me'].get(f"/badges/{d['number']}.png").data))
    for client in (d['visitor'], _login(d['app'], d['ravi'], 'Student'), d['owner']):
        public = [_claims(_inside(client.get(f"/badges/{d['number']}.png").data)),
                  _claims(client.get(f"/badges/{d['number']}.jwt").get_data(as_text=True)),
                  _claims(client.get(f"/badges/{d['number']}/v1").get_data(as_text=True))]
        for record in public:
            text = json.dumps(record).lower()
            assert '@test.edu' not in text and reg.lower() not in text and 'emailaddress' not in text
            assert [i['identityType'] for i in record['credentialSubject']['identifier']] == ['name']
    assert '@test.edu' not in json.dumps(own).lower() and reg.lower() not in json.dumps(own).lower()

    # only the owner's own file has the mark of their address, which a badge collection compares
    [mark] = [i for i in own['credentialSubject']['identifier'] if i['identityType'] == 'emailAddress']
    assert mark['hashed'] is True and len(mark['salt']) == 16
    assert mark['identityHash'] == 'sha256$' + hashlib.sha256((d['asha'] + mark['salt']).encode()).hexdigest()


def test_an_award_line_with_something_private_in_it_is_left_out():
    cert = {'cert_type': 'merit', 'name': 'Asha Rao', 'email': 'asha@test.edu', 'reg_id': 'REG-77', 'position': None,
            'data': {'phrase': 'for the best poster in', 'usn': '1SN22CS001'}}
    assert badge._line(cert) == 'for the best poster in'
    for line in ('for Asha Rao, the best in', 'for 1sn22cs001 in', 'for reg-77 in', 'write to me@example.edu about'):
        assert badge._line(dict(cert, data=dict(cert['data'], phrase=line))) == certs.TYPES['merit']['phrase']


# ── Criterion 5 ─────────────────────────────────────────────────────────────

def test_the_owner_and_anybody_with_the_link_find_the_badge(made):
    d, n = made, made['number']
    assert f'href="/badges/{n}"' in d['me'].get('/certificates/mine').get_data(as_text=True)
    assert f'href="/badges/{n}"' in d['visitor'].get(f'/verify/{n}').get_data(as_text=True)

    for client, own in ((d['visitor'], False), (d['me'], True)):
        html = client.get(f'/badges/{n.lower()}').get_data(as_text=True)
        assert 'Asha Rao' in html and f'/badges/{n}.png' in html and '@test.edu' not in html
        assert ('Back to My certificates' in html) is own
        picture = client.get(re.search(r'<img class="badge-picture" src="([^"]+)"', html).group(1))
        assert picture.status_code == 200 and Image.open(io.BytesIO(picture.data)).size == (720, 720)
    assert d['visitor'].get('/badges/SE-NONE-NONE-NONE-N').status_code == 404
    assert d['visitor'].get('/badges/SE-NONE-NONE-NONE-N.png').status_code == 404

    # its owner's download is counted, nobody else's
    was = (atomic_docs.read(views.COLLECTION, n) or {}).get('downloaded', {'n': 0})['n']
    d['visitor'].get(f'/badges/{n}.png')
    d['me'].get(f'/badges/{n}.png')
    assert atomic_docs.read(views.COLLECTION, n)['downloaded']['n'] == was + 1


def test_the_addresses_inside_a_badge_answer(made):
    d = made
    record = _claims(d['visitor'].get(f"/badges/{d['number']}/v1").get_data(as_text=True))
    given_for = record['credentialSubject']['achievement']
    answer = d['visitor'].get(_path(given_for['id'])).get_json()
    assert {k: answer[k] for k in given_for} == given_for
    assert faults({k: v for k, v in answer.items() if k != '@context'}, RULES['$defs']['Achievement']) == []
    assert d['visitor'].get(_path(given_for['image']['id'])).mimetype == 'image/png'
    assert d['visitor'].get(_path(record['id'])).get_data(as_text=True).count('.') == 2
    # Ravi's is for the same thing
    ravi = _claims(d['visitor'].get(f"/badges/{d['cert'][d['ravi']]['number']}/v1").get_data(as_text=True))
    assert ravi['credentialSubject']['achievement'] == given_for and ravi['sub'] != record['sub']
    for path in ('achievements/none/participation-00000000', f"achievements/{d['event_id']}/winner-00000000", 'status/2'):
        assert d['visitor'].get(f'/badges/{path}').status_code == 404


# ── Criterion 6 ─────────────────────────────────────────────────────────────

@pytest.mark.parametrize('setting, says', [
    ('', 'BADGE_SIGNING_KEY is missing'), ('not a key', 'can’t be read'), (_new_key(ec.generate_private_key(ec.SECP256R1())), 'can’t be read')])
def test_without_a_key_all_is_as_before_and_the_super_admin_is_told(made, monkeypatch, setting, says):
    d, n = made, made['number']
    monkeypatch.setenv(badge.SETTING, setting)
    mine, verify = d['me'].get('/certificates/mine'), d['visitor'].get(f'/verify/{n}')
    assert mine.status_code == verify.status_code == 200
    assert '/badges/' not in mine.get_data(as_text=True) + verify.get_data(as_text=True)
    assert d['me'].get(f'/certificates/c/{n}/pdf').status_code == 200
    for path in (n, f'{n}.png', f'{n}.jwt', f'{n}/v1', 'issuer', 'status/1', f"achievements/{d['event_id']}/participation-00000000"):
        assert d['me'].get(f'/badges/{path}').status_code == 404, path

    admin = f"{_unique('badgeadmin')}@test.edu"
    _user(d['db'], admin, 'SuperAdmin')
    html = _login(d['app'], admin, 'SuperAdmin').get('/admin/system').get_data(as_text=True)
    row = re.search(r'<strong>Digital badges</strong>.*?</li>', html, re.S).group(0)
    assert says in row and 'Not set up' in row and (not setting or setting not in html)
    monkeypatch.setenv(badge.SETTING, FIRST)
    html = _login(d['app'], admin, 'SuperAdmin').get('/admin/system').get_data(as_text=True)
    assert 'Set up' in re.search(r'<strong>Digital badges</strong>.*?</li>', html, re.S).group(0) and FIRST[:40] not in html
