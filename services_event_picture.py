"""The picture on an event's card and page: uploaded from a phone or computer (UPG-867).

What is sent is opened, turned the right way up, made at most 1600 px wide and
written anew as a JPEG, so the place and camera a phone writes into a photo are gone.
"""
from __future__ import annotations

import io
import re
import secrets

MAX_BYTES = 12 * 1024 * 1024
MAX_SIDE = 1600
MIN_WIDTH = 400
ADDRESS = re.compile(r'^(?:https://[^\s/]+\.[^\s/]+|/static/)[^\s\'"<>\\]*$', re.I)
ADDRESS_WORDS = "The picture's address must start with https:// and have no spaces or quotes. Or choose a picture from your device."


class PictureError(ValueError):
    """A picture that can't be used, with the reason in plain words."""


def address_ok(address) -> bool:
    """An address this portal puts into a page: https, or a picture of its own."""
    return bool(ADDRESS.match(str(address or '')))


def jpeg(data: bytes) -> bytes:
    from PIL import Image, ImageOps, UnidentifiedImageError
    if not data:
        raise PictureError('Choose a picture first.')
    if len(data) > MAX_BYTES:
        raise PictureError('That picture is larger than 12 MB. Choose a smaller one.')
    try:
        image = Image.open(io.BytesIO(data), formats=('JPEG', 'PNG', 'WEBP'))
        if image.width * image.height > 60_000_000:
            raise PictureError('That picture has too many pixels. Choose a smaller one.')
        image.load()
    except (UnidentifiedImageError, OSError, SyntaxError, Image.DecompressionBombError):
        raise PictureError("That file isn't a picture we can read. Use a JPG, PNG or WebP picture.")
    image = ImageOps.exif_transpose(image)
    if image.width < MIN_WIDTH:
        raise PictureError(f'That picture is only {image.width} pixels wide and would look blurred. Use one at least {MIN_WIDTH} wide.')
    image.thumbnail((MAX_SIDE, MAX_SIDE))
    if image.mode != 'RGB':                       # a see-through part becomes white, not black
        image = image.convert('RGBA')
        paper = Image.new('RGB', image.size, 'white')
        paper.paste(image, mask=image.getchannel('A'))
        image = paper
    out = io.BytesIO()
    image.save(out, 'JPEG', quality=82, optimize=True, progressive=True)
    return out.getvalue()


def store(data: bytes) -> str:
    """Check, make smaller and keep a picture; its address."""
    from utils_storage import StorageError, upload_file
    clean = jpeg(data)
    try:
        url = upload_file(clean, f'event-pictures/{secrets.token_hex(12)}.jpg', 'image/jpeg')
    except StorageError:
        url = ''
    if not url:
        raise PictureError("The picture couldn't be saved. Please try again.")
    return url[url.index('/static/uploads/'):] if '/static/uploads/' in url else url
