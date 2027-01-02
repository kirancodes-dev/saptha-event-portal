"""
services_signatories.py — each event's certificate signatories (UPG-123).

An event has 1 to 3 signatories, each with a name, a title, an order (left to
right on the certificate) and a signature image. The image is a PNG or JPG of
at most 1 MB: a photo or scan of a signature on paper, or one that is
see-through already. Only its ink is kept (UPG-814), trimmed and resized, then
stored privately (utils_storage.put_private), never at a public URL. The page
makes a large photo smaller first, and has a pen to sign with instead
(static/js/certstudio/signature.js). Changes are audit-logged.
A certificate keeps the signatories it was issued with (services_certificates
puts a snapshot on the record), so a later change affects only certificates
issued afterwards. A SPOC can copy the signatories of one of their own events.
"""
import io
import logging
import uuid
from typing import List, Optional

logger = logging.getLogger(__name__)

MAX_SIGNATORIES = 3
MAX_BYTES = 1024 * 1024
MAX_SIZE = (600, 200)
FIELD = 'cert_signatories'


class SignatoryError(ValueError):
    pass


def process_signature(data: bytes) -> bytes:
    """A clean, transparent, trimmed PNG of the signature, or SignatoryError
    saying what's wrong with the upload."""
    if data and len(data) > MAX_BYTES:
        raise SignatoryError("The signature image must be 1 MB or smaller.")
    return clean_signature(data, size=MAX_SIZE)


# ── Taking the paper away (UPG-814) ─────────────────────────────────────────

LONG = 1600                    # a photo is worked on at this many pixels
GRID = 200                     # and its paper is looked for at this many
MAX_PIXELS = 50_000_000
NO_PAPER = "The signature needs a white or transparent background (sign on plain white paper)."


def clean_signature(data: bytes, strength: int = 50, size=(LONG, LONG), trim: bool = True) -> bytes:
    """Only the ink of a signature, as a see-through PNG, trimmed to it unless told not to.

    A photo has shadows and grey paper, so each place is compared with the paper
    around it, not with white; the edge of a stroke stays soft. `strength` (0 to
    100) is how much counts as paper. A picture that is see-through already keeps
    its own colours, also white ones."""
    image = _opened(data)
    image = image if _see_through(image) else _ink(image, strength)
    box = image.getchannel('A').point(lambda a: 255 if a > 24 else 0).getbbox()
    if not box:
        raise SignatoryError("No signature found in the image: it's blank or too light.")
    if trim:
        image = image.crop(box)
    if image.width > size[0] or image.height > size[1]:
        image = _smaller(image, size)
    out = io.BytesIO()
    image.save(out, format='PNG', optimize=True)
    return out.getvalue()


def _opened(data: bytes):
    from PIL import Image, ImageOps, UnidentifiedImageError
    if not data:
        raise SignatoryError("Choose a signature image to upload.")
    try:
        image = Image.open(io.BytesIO(data), formats=('JPEG', 'PNG'))   # no other decoder is tried (UPG-851)
        if image.format not in ('PNG', 'JPEG'):
            raise SignatoryError("Upload the signature as a PNG or JPG image.")
        if image.width * image.height > MAX_PIXELS:
            raise SignatoryError("The signature image is too large. Take a smaller picture of only the signature.")
        image.load()
        image = ImageOps.exif_transpose(image).convert('RGBA')
    except (UnidentifiedImageError, Image.DecompressionBombError, OSError, SyntaxError, ValueError) as exc:
        if isinstance(exc, SignatoryError):
            raise
        raise SignatoryError("Upload the signature as a PNG or JPG image.")
    if image.width < 20 or image.height < 10:
        raise SignatoryError("The signature image is too small; upload a clearer scan.")
    return image if max(image.size) <= LONG else _smaller(image, (LONG, LONG))


def _smaller(image, size):
    """Made smaller with its colours weighed by how solid they are, so that no light edge appears."""
    from PIL import Image
    image = image.convert('RGBa')
    image.thumbnail(size, Image.LANCZOS)
    return image.convert('RGBA')


def _see_through(image) -> bool:
    """The background was taken out before: most of the picture's edge is see-through."""
    alpha, (w, h) = image.getchannel('A'), image.size
    edge = b''.join(alpha.crop(box).tobytes() for box in ((0, 0, w, 1), (0, h - 1, w, h), (0, 0, 1, h), (w - 1, 0, w, h)))
    return sum(a < 16 for a in edge) >= 0.6 * len(edge)


def _ink(image, strength: int):
    """The ink on a sheet of paper, without the paper."""
    import numpy as np
    from PIL import Image, ImageFilter
    ground = Image.new('RGBA', image.size, 'white')
    seen = Image.alpha_composite(ground, image).convert('RGB')

    # The paper: the lightest colour around each place, in small, then smoothed
    k = min(1.0, GRID / max(seen.size))
    small = seen.resize((max(3, round(seen.width * k)), max(3, round(seen.height * k))), Image.BOX)
    reach = max(3, round(max(small.size) * 0.09) | 1)
    light = small.filter(ImageFilter.MaxFilter(reach))
    grey = np.asarray(small.convert('L'))
    solid = _around(small)
    if (~solid).mean() < 0.3 or np.median(grey[~solid]) < 70:
        raise SignatoryError(NO_PAPER)
    light = light.filter(ImageFilter.GaussianBlur(reach / 3))

    paper = np.asarray(light.resize(seen.size, Image.BICUBIC), dtype=np.float32).clip(1, 255)
    clear = (np.asarray(seen, dtype=np.float32) / paper).clip(0, 1)            # 1 is paper, whatever its shade
    dark = 1 - (0.299 * clear[..., 0] + 0.587 * clear[..., 1] + 0.114 * clear[..., 2])
    outside = np.asarray(Image.fromarray((solid * 255).astype('uint8')).resize(seen.size, Image.BILINEAR)) > 40
    dark[outside] = 0
    dark = np.maximum(dark, (1 - clear.min(axis=2)) * 0.6 * ~outside)          # a light blue or red pen is ink too

    # What the paper's own grain is, stronger where there is less light, and how dark the ink gets
    lit = paper.mean(axis=2)
    grain = float(np.percentile(dark, 50)) * np.median(lit) / lit
    ink = float(np.percentile(dark[dark > 0.2], 80)) if (dark > 0.2).sum() > 20 else 0.0
    if ink < 0.2:
        raise SignatoryError("No signature found in the image: it's blank or too light.")
    much = 0.34 * ink * (max(0, min(100, strength)) / 100) ** 1.5
    low = np.minimum(0.7 * ink, np.maximum(0.05, 3 * grain) + much + 0.03)
    solidity = ((dark - low) / np.maximum(0.05, 0.75 * ink - low)).clip(0, 1)

    # A speck stands alone; a stroke has more of itself around it
    mask = Image.fromarray(((solidity > 0.25) * 255).astype('uint8'))
    around = np.asarray(mask.filter(ImageFilter.BoxBlur(max(4, max(seen.size) // 160))), dtype=np.float32) / 255
    solidity[around < 0.035] = 0

    # The ink's own colour: the paper that shines through a soft edge is taken out again
    share = solidity[..., None]
    colour = (clear - (1 - share)) / np.maximum(share, 0.05)
    strong = solidity > 0.9
    usual = np.median(clear[strong], axis=0) if strong.any() else np.zeros(3)
    colour = np.where(share > 0.6, colour, usual).clip(0, 1)
    out = np.dstack([colour * 255, solidity * 255]).round().astype('uint8')
    return Image.fromarray(out, 'RGBA')


def _around(small):
    """What is no paper, in small: the table around the sheet. Paper is where the
    light only changes little by little from the lightest place on. The table
    lies behind a hard step, is much darker and runs along the picture's edge."""
    import numpy as np
    from PIL import Image, ImageFilter
    grey = np.asarray(small.convert('L')).astype(float)
    level = np.asarray(small.filter(ImageFilter.MaxFilter(5)).convert('L')).astype(float)      # without the strokes
    start = np.unravel_index(int(level.argmax()), level.shape)
    paper = _spread([start], lambda here, there: level[there] > 0.9 * level[here], level.shape)
    dark = ~paper & (grey < 0.62 * np.percentile(grey, 95))
    high, wide = grey.shape
    seeds, least = [], max(6, round(0.08 * max(high, wide)))
    for side in ([(0, x) for x in range(wide)], [(high - 1, x) for x in range(wide)],
                 [(y, 0) for y in range(high)], [(y, wide - 1) for y in range(high)]):
        run: list = []
        for cell in side + [None]:
            if cell is not None and dark[cell]:
                run.append(cell)
                continue
            seeds += run if len(run) >= least else []                # a stroke that leaves the picture is a short run
            run = []
    table = _spread(seeds, lambda _here, there: dark[there], grey.shape)
    return np.asarray(Image.fromarray((table * 255).astype('uint8')).filter(ImageFilter.MaxFilter(9))) > 0


def _spread(seeds, may, shape):
    """The cells reached from the seeds by steps that `may` be taken."""
    import numpy as np
    found = np.zeros(shape, dtype=bool)
    todo = [(int(y), int(x)) for y, x in seeds]
    for cell in todo:
        found[cell] = True
    while todo:
        y, x = todo.pop()
        for there in ((y - 1, x), (y + 1, x), (y, x - 1), (y, x + 1)):
            if 0 <= there[0] < shape[0] and 0 <= there[1] < shape[1] and not found[there] and may((y, x), there):
                found[there] = True
                todo.append(there)
    return found


def _event(db, event_id: str) -> dict:
    doc = db.collection('events').document(event_id).get()
    if not doc.exists:
        raise SignatoryError("Event not found.")
    return doc.to_dict() or {}


def listing(db, event_id: str, event: Optional[dict] = None) -> List[dict]:
    event = event if event is not None else _event(db, event_id)
    return sorted((s for s in event.get(FIELD) or [] if isinstance(s, dict)), key=lambda s: s.get('order', 0))


def ready(signatories: List[dict]) -> bool:
    """Certificates can be issued once a signatory has a signature."""
    return any(s.get('image_key') for s in signatories)


def missing_message(signatories: List[dict]) -> str:
    if not signatories:
        return "Add at least one certificate signatory (name, title and signature) before issuing certificates."
    return "Upload a signature image for at least one signatory before issuing certificates."


def _save(db, event_id: str, signatories: List[dict]) -> None:
    for i, s in enumerate(sorted(signatories, key=lambda s: s.get('order', 0)), start=1):
        s['order'] = i
    db.collection('events').document(event_id).update({FIELD: signatories})


def _audit(db, actor: str, action: str, details: str) -> None:
    from utils import log_action
    log_action(db, action, f"{actor}: {details}")


def add(db, event_id: str, *, name: str, title: str, image: bytes, order: Optional[int] = None,
        actor: str = '') -> dict:
    name, title = (name or '').strip()[:120], (title or '').strip()[:160]
    if not name or not title:
        raise SignatoryError("Give the signatory's name and title, e.g. \"Dr. A. Kumar\" and \"Principal\".")
    current = listing(db, event_id)
    if len(current) >= MAX_SIGNATORIES:
        raise SignatoryError("A certificate has at most 3 signatories; remove one first.")
    png = process_signature(image)
    from utils_storage import put_private
    sig_id = uuid.uuid4().hex
    key = put_private(png, f"signatures/{event_id}/{sig_id}.png", 'image/png')
    entry = {'id': sig_id, 'name': name, 'title': title, 'image_key': key,
             'order': order if order is not None else len(current) + 1}
    _save(db, event_id, current + [entry])
    _audit(db, actor, "CERT_SIGNATORY_ADDED", f"{name} ({title}) on event {event_id}")
    return entry


def change(db, event_id: str, sig_id: str, *, name: str = '', title: str = '', image: bytes = b'',
           actor: str = '') -> dict:
    """Another name, title or signature for a signatory, at the same place. The
    old picture stays stored: certificates issued with it still show it."""
    current = listing(db, event_id)
    entry = next((s for s in current if s.get('id') == sig_id), None)
    if entry is None:
        raise SignatoryError("No such signatory.")
    entry['name'] = (name or '').strip()[:120] or entry.get('name')
    entry['title'] = (title or '').strip()[:160] or entry.get('title')
    if image:
        from utils_storage import put_private
        entry['image_key'] = put_private(process_signature(image), f"signatures/{event_id}/{uuid.uuid4().hex}.png", 'image/png')
    _save(db, event_id, current)
    _audit(db, actor, "CERT_SIGNATORY_CHANGED", f"{entry['name']} ({entry['title']}) on event {event_id}"
                                                f"{', with a new signature' if image else ''}")
    return entry


def remove(db, event_id: str, sig_id: str, actor: str = '') -> None:
    current = listing(db, event_id)
    left = [s for s in current if s.get('id') != sig_id]
    if len(left) == len(current):
        raise SignatoryError("No such signatory.")
    _save(db, event_id, left)   # the image stays stored: certificates issued with it still show it
    gone = next(s for s in current if s.get('id') == sig_id)
    _audit(db, actor, "CERT_SIGNATORY_REMOVED", f"{gone.get('name')} from event {event_id}")


def reorder(db, event_id: str, ids_in_order: List[str], actor: str = '') -> None:
    current = {s['id']: s for s in listing(db, event_id)}
    if sorted(ids_in_order) != sorted(current):
        raise SignatoryError("Give every signatory a place.")
    for i, sig_id in enumerate(ids_in_order, start=1):
        current[sig_id]['order'] = i
    _save(db, event_id, list(current.values()))
    _audit(db, actor, "CERT_SIGNATORIES_REORDERED", f"event {event_id}: {', '.join(current[i]['name'] for i in ids_in_order)}")


def copy_from(db, event_id: str, source_event_id: str, actor: str = '') -> int:
    """Copy another event's signatories (the images too, stored under this event)."""
    from utils_storage import get_private, put_private
    source = listing(db, source_event_id)
    if not source:
        raise SignatoryError("That event has no signatories to copy.")
    copied = []
    for s in source[:MAX_SIGNATORIES]:
        sig_id = uuid.uuid4().hex
        key = ''
        if s.get('image_key'):
            key = put_private(get_private(s['image_key']), f"signatures/{event_id}/{sig_id}.png", 'image/png')
        copied.append({'id': sig_id, 'name': s.get('name'), 'title': s.get('title'), 'image_key': key,
                       'order': s.get('order', len(copied) + 1)})
    _save(db, event_id, copied)
    _audit(db, actor, "CERT_SIGNATORIES_COPIED", f"event {event_id} from event {source_event_id} ({len(copied)})")
    return len(copied)


def image_bytes(signatories: List[dict]) -> dict:
    """{signatory id: PNG bytes} for drawing them on a certificate."""
    from utils_storage import get_private
    out = {}
    for s in signatories:
        if s.get('image_key'):
            try:
                out[s['id']] = get_private(s['image_key'])
            except Exception as exc:
                logger.warning("Signature %s not read: %s", s.get('id'), exc)
    return out
