"""
services_certificate_assets.py — the pictures and fonts people bring to their
certificate designs (UPG-801, UPG-804).

A picture (JPG, PNG or WebP) is turned upright, made no larger than print
needs, freed of its hidden details (place, camera) and stored privately; a
design names it as `asset:<id>`. A font is a TrueType file the PDF can embed.
The records are in `certificate_assets`; one that came out of a design file
(UPG-815) is `part` of it and isn't listed. Removing one takes it off the lists
and nothing else: designs and certificates that use it keep it. A picture is kept as a
picture, a logo, a sticker or a signature (`use`, UPG-818), which only its owner changes. The ids can't
be guessed, and routes_certificate_studio.py shows a picture only to organisers.
"""
import datetime
import hashlib
import io
import re
import uuid
from functools import lru_cache
from typing import Dict, Iterable, List, Optional

ASSETS = 'certificate_assets'
MAX_BYTES = 10 * 1024 * 1024
MAX_PIXELS = 50_000_000
LONG_SIDE = 3508                  # A4 at 300 dots per inch
LONG_SIDE_CLEAR = 2000            # a cut-out picture, which can't be a JPEG
MAX_PICTURES, MAX_PARTS, MAX_FONTS = 300, 3000, 30
USES = ('picture', 'logo', 'sticker', 'signature')       # where a picture is kept in the editor (UPG-818)
FONT_ID = re.compile(r'^up-[0-9a-f]{12}$')


class AssetError(ValueError):
    pass


def _now() -> str:
    return datetime.datetime.now(datetime.timezone.utc).isoformat()


# ── Pictures ────────────────────────────────────────────────────────────────

def prepared(data: bytes, part: bool = False) -> dict:
    """{'data', 'mime', 'w', 'h'} of an upload, ready to store, or AssetError. A `part` of
    a design may be a cut-out over the whole page, so it stays as fine as any other."""
    from PIL import Image, ImageOps, UnidentifiedImageError
    if not data:
        raise AssetError("Choose a picture to upload.")
    if len(data) > MAX_BYTES:
        raise AssetError("The picture must be 10 MB or smaller.")
    try:
        image = Image.open(io.BytesIO(data), formats=('JPEG', 'PNG', 'WEBP'))   # no other decoder is tried (UPG-851)
        if image.format not in ('PNG', 'JPEG', 'WEBP'):
            raise AssetError("Upload the picture as a JPG, PNG or WebP file.")
        if image.width * image.height > MAX_PIXELS:
            raise AssetError("The picture is too large. Make it smaller than 7,000 × 7,000 pixels.")
        image.load()
        image = ImageOps.exif_transpose(image)
    except AssetError:
        raise
    except (UnidentifiedImageError, OSError, ValueError, SyntaxError, Image.DecompressionBombError):
        raise AssetError("That file couldn't be opened as a picture. Upload a JPG, PNG or WebP file.")
    clear = image.mode in ('RGBA', 'LA', 'PA') or 'transparency' in image.info
    if clear:
        image = image.convert('RGBA')
        clear = image.getchannel('A').getextrema()[0] < 255
    most = LONG_SIDE_CLEAR if clear and not part else LONG_SIDE
    if max(image.size) > most:
        image.thumbnail((most, most), Image.LANCZOS)
    out = io.BytesIO()
    if clear:
        image.save(out, 'PNG', optimize=not part)
    else:
        image.convert('RGB').save(out, 'JPEG', quality=90, optimize=True)
    return {'data': out.getvalue(), 'mime': 'image/png' if clear else 'image/jpeg', 'w': image.width, 'h': image.height}


def _name(filename: str) -> str:
    base = re.sub(r'\.[A-Za-z0-9]{1,5}$', '', str(filename or '').replace('\\', '/').rsplit('/', 1)[-1])
    return ' '.join(re.sub(r'[\x00-\x1f\x7f]', ' ', base).split())[:80] or 'Picture'


def _records(db, kind: str) -> List[dict]:
    return [dict(d.to_dict() or {}, id=d.id) for d in db.collection(ASSETS).where('kind', '==', kind).stream()]


def _own(records: List[dict], owner: str) -> List[dict]:
    kept = [r for r in records if not r.get('gone') and (r.get('owner') == owner or r.get('shared'))]
    return sorted(kept, key=lambda r: str(r.get('at')), reverse=True)


def add_picture(db, owner: str, data: bytes, filename: str = '', part: bool = False, use: str = '') -> dict:
    """Keep a picture; the same file again gives back the one that is there. `part`: of an opened
    design. `use`: the folder it goes to, one of USES."""
    use = use if use in USES else ''
    made = prepared(data, part)
    digest = hashlib.sha256(made['data']).hexdigest()
    mine = [r for r in _records(db, 'picture') if r.get('owner') == owner]
    same = next((r for r in mine if r.get('sha256') == digest), None)
    if same:
        change = {'gone': False, 'part': False, 'at': _now()} if (same.get('gone') or same.get('part')) and not part else {}
        if use and use != use_of(same):
            change['use'] = use
        if change:
            db.collection(ASSETS).document(same['id']).update(change)
        return dict(same, **change)
    kept, most = sum(1 for r in mine if not r.get('gone') and bool(r.get('part')) == part), MAX_PARTS if part else MAX_PICTURES
    if kept >= most:
        raise AssetError(f"You can keep {MAX_PICTURES} pictures. Remove some you no longer use." if not part else
                         "You have opened very many designs with pictures. Ask the Super Admin to clear the old ones.")
    from utils_storage import put_private
    asset_id = uuid.uuid4().hex
    ext = 'png' if made['mime'] == 'image/png' else 'jpg'
    key = put_private(made['data'], f'certificate_assets/{asset_id}.{ext}', made['mime'])
    return keep_stored(db, owner, key, digest, made, _name(filename), asset_id, part, use)


def keep_stored(db, owner: str, key: str, digest: str, made: dict, name: str, asset_id: str = '', part: bool = False,
                use: str = '') -> dict:
    """The record of a picture that is stored already (an older design's page)."""
    asset_id = asset_id or uuid.uuid4().hex
    record = {'kind': 'picture', 'owner': owner, 'name': name, 'key': key, 'sha256': digest, 'mime': made['mime'],
              'w': made['w'], 'h': made['h'], 'shared': False, 'at': _now(), **({'part': True} if part else {}),
              **({'use': use} if use else {})}
    db.collection(ASSETS).document(asset_id).set(record)
    return dict(record, id=asset_id)


def pictures(db, owner: str) -> List[dict]:
    """The person's uploads and the university's, the newest first."""
    return [dict(shown(r), mine=r.get('owner') == owner) for r in _own(_records(db, 'picture'), owner) if not r.get('part')]


def use_of(record: dict) -> str:
    return record['use'] if record.get('use') in USES else 'picture'


def shown(record: dict) -> dict:
    return {'id': record['id'], 'url': f"/certificates/studio/assets/{record['id']}", 'w': record.get('w'),
            'h': record.get('h'), 'name': record.get('name') or 'Picture', 'use': use_of(record)}


def find(db, asset_id: str) -> Optional[dict]:
    if not re.fullmatch(r'[A-Za-z0-9-]{8,64}', str(asset_id or '')):
        return None
    doc = db.collection(ASSETS).document(asset_id).get()
    return dict(doc.to_dict() or {}, id=asset_id) if doc.exists else None


def change(db, record: dict, use: Optional[str] = None, name: Optional[str] = None) -> dict:
    """Move a picture to another folder, or give it another name."""
    new = {}
    if use is not None:
        if use not in USES:
            raise AssetError('Choose logos, stickers, signatures or pictures.')
        new['use'] = use
    if name is not None:
        new['name'] = ' '.join(re.sub(r'[\x00-\x1f\x7f]', ' ', str(name)).split())[:80]
        if not new['name']:
            raise AssetError('Give the picture a name.')
    if new:
        db.collection(ASSETS).document(record['id']).update(new)
    return dict(record, **new)


def remove(db, record: dict) -> None:
    db.collection(ASSETS).document(record['id']).update({'gone': True})


@lru_cache(maxsize=48)
def stored(key: str) -> bytes:
    """A stored file; its key never gets another file, so it can be kept in memory."""
    from utils_storage import get_private
    return get_private(key)


# ── Fonts ───────────────────────────────────────────────────────────────────

def add_font(db, owner: str, data: bytes, filename: str = '') -> dict:
    """Keep a font the PDF can embed; AssetError says why it can't."""
    import services_certificate_design as design
    try:
        name = design.check_font(data)
    except design.FontError as exc:
        raise AssetError(str(exc))
    digest = hashlib.sha256(data).hexdigest()
    mine = [r for r in _records(db, 'font') if r.get('owner') == owner]
    same = next((r for r in mine if r.get('sha256') == digest), None)
    if same:
        if same.get('gone'):
            db.collection(ASSETS).document(same['id']).update({'gone': False, 'at': _now()})
        return same
    if sum(1 for r in mine if not r.get('gone')) >= MAX_FONTS:
        raise AssetError(f"You can keep {MAX_FONTS} fonts. Remove one first.")
    from utils_storage import put_private
    token = uuid.uuid4().hex[:12]
    key = put_private(data, f'certificate_assets/font-{token}.ttf', 'font/ttf')
    return keep_font(db, owner, {'id': f'up-{token}', 'name': name, 'key': key, 'sha256': digest})


def keep_font(db, owner: str, entry: dict) -> dict:
    record = {'kind': 'font', 'owner': owner, 'name': entry['name'], 'key': entry['key'], 'sha256': entry['sha256'],
              'shared': False, 'at': _now()}
    db.collection(ASSETS).document(entry['id']).set(record)
    return dict(record, id=entry['id'])


def font_keys(doc: dict) -> List[str]:
    """The uploaded fonts a design uses."""
    named = list(doc['theme']['f'].values())
    for item in doc['items']:
        named += [item.get('font'), item.get('font2'), (item.get('merge') or {}).get('font')]
    return sorted({k for k in named if k and FONT_ID.match(k)})


def fonts_of(db, keys: Iterable[str]) -> Dict[str, dict]:
    """{id: entry} of the uploaded fonts with these ids."""
    out = {}
    for key in keys:
        record = find(db, key) if FONT_ID.match(str(key or '')) else None
        if record and record.get('kind') == 'font':
            out[key] = {k: record[k] for k in ('id', 'name', 'key', 'sha256')}
    return out


def fonts(db, owner: str, also: Iterable[str] = ()) -> List[dict]:
    """What the editor needs to know of the fonts this person can use, and of
    those (`also`) that the open design uses already."""
    records = _records(db, 'font')
    listed = _own(records, owner)
    listed += [r for r in records if r['id'] in set(also) and r['id'] not in {x['id'] for x in listed}]
    return for_browser({r['id']: r for r in listed})


def for_browser(entries: Dict[str, dict]) -> List[dict]:
    from certstudio import fonts as engine
    out = []
    for key, entry in entries.items():
        font = engine.font(key, entries)
        if font.key == key:                      # a file that can't be read falls back on the default
            out.append(engine.entry(font, name=entry['name'], category='Uploaded',
                                    url=f'/certificates/studio/fonts/{key}.ttf', own=True))
    return out
