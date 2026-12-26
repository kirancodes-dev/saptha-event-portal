"""
services_certificate_badge.py — the digital badge of a certificate (UPG-823).

A badge is a picture with a signed record inside, in the open format
Open Badges 3.0 (https://www.imsglobal.org/spec/ob/v3p0), so badge collections
and other programs can read and check it without asking us. The record is a
VC-JWT signed with RS256; whoever checks it takes the public key from the
address in its header, and the status list says whether it still counts.

BADGE_SIGNING_KEY is the private key: RSA, PEM, written as base64 on one line.
Without it there are no badges and the rest of the portal works as before.
The public part of every key that was used is kept, so badges signed before a
change of key can still be checked.

What a badge says about the person: their name, as the public page of the
certificate does. No email address, USN or registration. Only the file its
owner downloads also has a salted hash of their email address, by which a badge
collection knows it is theirs; a college's addresses can be guessed, so the
copy that anybody can get doesn't have it.
"""
import base64
import datetime
import gzip
import hashlib
import json
import logging
import os
import struct
import time
import uuid
import zlib
from functools import lru_cache
from typing import Optional

import atomic_docs

logger = logging.getLogger(__name__)

SETTING = 'BADGE_SIGNING_KEY'
KEYS, STATUS = 'badge_keys', 'badge_status'          # collections of atomic_docs
STATUS_LIST = '1'                                    # the only list so far
PLACES = 2 ** 20                                     # places in it: a multiple of 8, at least 131,072 (W3C)
STATUS_SECONDS = 60                                  # how long a list is given out before it is made again
VC = 'https://www.w3.org/ns/credentials/v2'
OB = 'https://purl.imsglobal.org/spec/ob/v3p0/context-3.0.3.json'
SCHEMA = 'https://purl.imsglobal.org/spec/ob/v3p0/schema/json/ob_v3p0_achievementcredential_schema.json'
PNG_START = b'\x89PNG\r\n\x1a\n'
PNG_WORD = b'openbadgecredential'
ACHIEVEMENTS = {'participation': 'Certificate', 'completion': 'CertificateOfCompletion', 'extension': 'CommunityService',
                'volunteer': 'CommunityService'}     # the others are an 'Award'


# ── The key ─────────────────────────────────────────────────────────────────

def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b'=').decode()


@lru_cache(maxsize=4)
def _opened(setting: str) -> tuple:
    """(private key, its public part as a JWK, its name); ValueError when it is none."""
    from cryptography.hazmat.primitives.asymmetric import rsa
    from cryptography.hazmat.primitives.serialization import load_pem_private_key
    key = load_pem_private_key(base64.b64decode(''.join(setting.split()), validate=True), password=None)
    if not isinstance(key, rsa.RSAPrivateKey) or key.key_size < 2048:
        raise ValueError("not an RSA key of 2048 bits or more")
    public = key.public_key().public_numbers()
    e, n = (_b64(v.to_bytes((v.bit_length() + 7) // 8, 'big')) for v in (public.e, public.n))
    name = _b64(hashlib.sha256(f'{{"e":"{e}","kty":"RSA","n":"{n}"}}'.encode()).digest())        # RFC 7638
    return key, {'kty': 'RSA', 'n': n, 'e': e, 'alg': 'RS256', 'use': 'sig'}, name


def _key() -> tuple:
    return _opened((os.environ.get(SETTING) or '').strip())


def problem() -> str:
    """Why there are no badges, for the Super Admin; '' when there are."""
    if not (os.environ.get(SETTING) or '').strip():
        return f'{SETTING} is missing'
    try:
        _key()
    except Exception:              # whatever is wrong with it: never the value in a message or the log
        return f'{SETTING} can’t be read: it must be an RSA private key of 2048 bits or more, as base64 on one line'
    return ''


def ready() -> bool:
    return not problem()


def base() -> str:
    """The portal's own address. A badge keeps it for good, so never the one of a request."""
    from utils_email import _configured_base_url
    return _configured_base_url() + '/badges'


@lru_cache(maxsize=8)
def _kept(name: str, jwk: str) -> bool:
    """The public part is in the database, once for each key."""
    from sqlalchemy.exc import IntegrityError
    try:
        atomic_docs.start(KEYS, name, {'rev': 1, 'jwk': json.loads(jwk), 'since': _utc(_now())})
    except IntegrityError:
        pass
    return True


def public_key(name: str) -> Optional[dict]:
    """The public key with this name, one we use or once used."""
    found = atomic_docs.read(KEYS, name)
    if found:
        return dict(found['jwk'], kid=f'{base()}/keys/{name}')
    if ready() and name == _key()[2]:
        return dict(_key()[1], kid=f'{base()}/keys/{name}')
    return None


def key_name() -> str:
    return _key()[2]


def _signed(credential: dict) -> str:
    """The credential as a compact JWS (VC-JWT, Open Badges 3.0 section 8.2)."""
    import jwt
    key, jwk, name = _key()
    _kept(name, json.dumps(jwk))
    moment = datetime.datetime.fromisoformat(credential['validFrom'].replace('Z', '+00:00'))
    issuer_id = credential['issuer'] if isinstance(credential['issuer'], str) else credential['issuer']['id']
    claims = dict(credential, iss=issuer_id, jti=credential['id'], sub=credential['credentialSubject']['id'],
                  nbf=int(moment.timestamp()))
    return jwt.encode(claims, key, algorithm='RS256', headers={'kid': f'{base()}/keys/{name}'})


# ── What a badge says ───────────────────────────────────────────────────────

def _now() -> datetime.datetime:
    return datetime.datetime.now(datetime.timezone.utc)


def _utc(moment: datetime.datetime) -> str:
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=datetime.timezone.utc)
    return moment.astimezone(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')


def issuer() -> dict:
    """Who gives the badges, as an Open Badges profile."""
    import certificate_pdf
    from utils_email import _configured_base_url
    return {'id': f'{base()}/issuer', 'type': ['Profile'], 'name': certificate_pdf.branding()['name'],
            'url': _configured_base_url() + '/'}


def _nth(cert: dict) -> str:
    from services_certificates import _ordinal
    return _ordinal(int(cert['position'])) if cert['cert_type'] == 'position' and cert.get('position') else ''


def _line(cert: dict) -> str:
    """What it was given for. The organiser's own line for an award is used too,
    unless there is something in it that belongs to the person."""
    from services_certificates import AWARD_TYPES, TYPES
    kind, data = cert['cert_type'], cert['data'] or {}
    own = str(data.get('phrase') or '')
    private = [str(v).lower() for v in (cert.get('email'), cert.get('reg_id'), data.get('usn'), cert.get('name')) if v]
    if kind in AWARD_TYPES and own and '@' not in own and not any(p in own.lower() for p in private):
        return own
    if _nth(cert):
        return f'for securing the {_nth(cert)} place in'
    return TYPES.get(kind, TYPES['participation'])['phrase']


def achievement(cert: dict) -> dict:
    """What the badge is for: the same for everybody with this kind of certificate of the event."""
    import certificate_pdf
    from services_certificate_badge_picture import word
    from services_certificates import _date_text
    data, kind = cert['data'] or {}, cert['cert_type']
    event, held = data.get('event_title') or 'Event', _date_text(data)
    name = f'{event}: {word(kind, _nth(cert))}'
    line = ' '.join(f'Given {_line(cert)} {event}'.split()) + (f', held on {held}' if held else '') + '.'
    slug = f"{kind.replace('_', '-')}-{hashlib.sha256(json.dumps([name, line]).encode()).hexdigest()[:8]}"
    where = f"{base()}/achievements/{cert['event_id']}/{slug}"
    return {'id': where, 'type': ['Achievement'], 'achievementType': ACHIEVEMENTS.get(kind, 'Award'), 'name': name,
            'description': f"{line[:-1]}. Issued by {certificate_pdf.branding()['name']}.",
            'criteria': {'narrative': line}, 'image': {'id': f'{where}.png', 'type': 'Image', 'caption': name}}


def _with_slug(event_id: str, slug: str) -> Optional[dict]:
    import services_certificates as certs
    kind = slug.rpartition('-')[0].replace('-', '_')
    ending = f'/achievements/{event_id}/{slug}'
    return next((c for c in certs.for_event(event_id, current_only=False)
                 if c['cert_type'] == kind and achievement(c)['id'].endswith(ending)), None)


def achievement_at(event_id: str, slug: str) -> Optional[dict]:
    """The achievement behind an address that stands in a badge."""
    cert = _with_slug(event_id, slug)
    return dict({'@context': [VC, OB]}, **achievement(cert), creator=issuer()) if cert else None


def picture_at(event_id: str, slug: str) -> Optional[bytes]:
    cert = _with_slug(event_id, slug)
    return picture(cert) if cert else None


def current(number: str) -> Optional[dict]:
    """The certificate if it has a badge: valid, the latest version, and made."""
    import services_certificates as certs
    cert = certs.by_number(str(number or '').strip().upper())
    return cert if cert and cert['status'] == 'valid' and cert['is_current'] and cert['pdf_key'] else None


def _identity(kind: str, value: str, salt: str = '') -> dict:
    if not salt:
        return {'type': 'IdentityObject', 'hashed': False, 'identityHash': value, 'identityType': kind}
    return {'type': 'IdentityObject', 'hashed': True, 'salt': salt, 'identityType': kind,
            'identityHash': 'sha256$' + hashlib.sha256((value + salt).encode()).hexdigest()}


def _moment(day) -> str:
    """The start of a day at the university."""
    return f'{day.isoformat()}T00:00:00+05:30'


def credential(cert: dict, own: bool = False) -> dict:
    """The record of a certificate's badge; `own`: for its owner, who alone gets the hash of their address."""
    from services_certificates import _date, verify_path
    number, version, data = cert['number'], cert['version'], cert['data'] or {}
    where, issued, given_by = f'{base()}/{number}/v{version}', _utc(cert['issued_at']), issuer()
    people = [_identity('name', cert['name'])]
    if own and cert.get('email'):
        people.append(_identity('emailAddress', cert['email'].strip().lower(),
                                hashlib.sha256(f'badge {number}'.encode()).hexdigest()[:16]))
    subject = {'id': f'urn:uuid:{uuid.uuid5(uuid.NAMESPACE_URL, f"{base()}/{number}")}', 'type': ['AchievementSubject'],
               'identifier': people, 'achievement': achievement(cert)}
    first, last = _date(data.get('date')), _date(data.get('end_date'))
    if first:
        subject.update(activityStartDate=_moment(first), activityEndDate=_moment(last if last and last > first else first))
    list_at, place = f'{base()}/status/{STATUS_LIST}', status_place(number, version)
    return {
        '@context': [VC, OB], 'id': where, 'type': ['VerifiableCredential', 'OpenBadgeCredential'],
        'name': subject['achievement']['name'], 'issuer': given_by, 'validFrom': issued, 'awardedDate': issued,
        'credentialSubject': subject,
        'evidence': [{'id': verify_path(number), 'type': ['Evidence'], 'name': 'The certificate'}],
        'credentialSchema': [{'id': SCHEMA, 'type': '1EdTechJsonSchemaValidator2019'}],
        'credentialStatus': {'id': f'{list_at}#{place}', 'type': 'BitstringStatusListEntry', 'statusPurpose': 'revocation',
                             'statusListIndex': str(place), 'statusListCredential': list_at}}


def signed(cert: dict, own: bool = False) -> str:
    return _signed(credential(cert, own))


# ── Whether it still counts ─────────────────────────────────────────────────
#
# Every version of a certificate whose badge was asked for has a place in one
# list of bits (W3C Bitstring Status List). Its bit is on when the certificate
# was taken back or replaced. By the W3C's rules a badge that was revoked stays
# so; a certificate that is made valid again therefore gets a new place, and
# its owner downloads the badge once more.

def _places(number: str, version: int):
    """The places this version may take, one after the other: spread out, and always the same."""
    for n in range(10_000):
        yield int.from_bytes(hashlib.sha256(f'{number} {version} {n}'.encode()).digest()[:8], 'big') % PLACES


def status_place(number: str, version: int) -> int:
    from sqlalchemy.exc import IntegrityError
    for place in _places(number, version):
        mine = {'number': number, 'version': version}
        doc = atomic_docs.read(STATUS, str(place))
        if doc is None:
            try:
                atomic_docs.start(STATUS, str(place), dict({'rev': 1}, **mine))
                return place
            except IntegrityError:                   # taken at this very moment, maybe for the same badge
                doc = atomic_docs.read(STATUS, str(place)) or {}
        if {k: doc.get(k) for k in mine} == mine and not doc.get('off'):
            return place
    raise RuntimeError('The status list is full')


def made_valid_again(number: str, version: int) -> None:
    """The badge from before stays revoked; the next one gets a new place. Never raises."""
    try:
        for place in _places(number, version):
            doc = atomic_docs.read(STATUS, str(place))
            if doc is None:
                return
            if (doc.get('number'), doc.get('version')) == (number, version) and not doc.get('off'):
                atomic_docs.swap(STATUS, str(place), doc['rev'], dict(doc, rev=doc['rev'] + 1, off=True))
                return
    except Exception:
        logger.warning("The badge of %s keeps its place in the status list", number, exc_info=True)


def revoked_places() -> list:
    import services_certificates as certs
    taken = atomic_docs.every(STATUS)
    good = certs.valid_versions({d['number'] for d in taken.values()})
    return sorted(int(place) for place, d in taken.items() if d.get('off') or (d['number'], d['version']) not in good)


def encoded(places) -> str:
    """A list of bits, the first one the left-most, as the W3C writes it."""
    bits = bytearray(PLACES // 8)
    for place in places:
        bits[place // 8] |= 0x80 >> place % 8
    return 'u' + _b64(gzip.compress(bytes(bits), mtime=0))


_given = {'at': 0.0, 'key': '', 'jws': ''}


def status_list(name: str) -> Optional[str]:
    """The signed list; at most STATUS_SECONDS old."""
    if name != STATUS_LIST:
        return None
    if _given['key'] != (base(), key_name()) or not 0 <= time.monotonic() - _given['at'] < STATUS_SECONDS:
        where = f'{base()}/status/{name}'
        moment = _utc(_now() - datetime.timedelta(minutes=5))        # a checker's clock may be a little behind
        jws = _signed({'@context': [VC], 'id': where, 'type': ['VerifiableCredential', 'BitstringStatusListCredential'],
                       'issuer': issuer()['id'], 'validFrom': moment,
                       'credentialSubject': {'id': f'{where}#list', 'type': 'BitstringStatusList', 'statusPurpose': 'revocation',
                                             'ttl': STATUS_SECONDS * 1000, 'encodedList': encoded(revoked_places())}})
        _given.update(at=time.monotonic(), key=(base(), key_name()), jws=jws)
    return _given['jws']


# ── The picture ─────────────────────────────────────────────────────────────

def picture(cert: dict) -> bytes:
    from services_certificate_badge_picture import picture_of
    return picture_of(cert['cert_type'], (cert['data'] or {}).get('event_title') or 'Event', _nth(cert))


def baked(png: bytes, jws: str) -> bytes:
    """The picture with the record inside it (Open Badges 3.0 section 5.3.1.1)."""
    if png[:8] != PNG_START or png[12:16] != b'IHDR':
        raise ValueError('not a PNG')
    # iTXt: the word, not compressed, no language, no translated word, the text
    chunk = b'iTXt' + PNG_WORD + b'\0\0\0\0\0' + jws.encode()
    after = 8 + 25                                                  # behind the header, which has 13 bytes
    return png[:after] + struct.pack('>I', len(chunk) - 4) + chunk + struct.pack('>I', zlib.crc32(chunk)) + png[after:]


def file_of(cert: dict, own: bool = False) -> bytes:
    """The badge to download."""
    return baked(picture(cert), signed(cert, own))
