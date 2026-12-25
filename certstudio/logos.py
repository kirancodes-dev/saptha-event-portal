"""
certstudio/logos.py — the university's logo for a certificate (UPG-800).

The portal's logo has white lettering, made for dark backgrounds, and can't be
read on white paper. This gives a design three pictures of it:

  logo        for light paper: the light lettering in the university's main colour
  logo-light  for dark backgrounds: dark lettering, if it has any, in white
  crest       the shield alone (the whole logo when the institution has its own)
"""
import io
import os
from functools import lru_cache
from typing import Dict, Tuple

import numpy as np
from PIL import Image

import certificate_pdf as base

OURS = os.path.join('static', 'img', 'email-logo.png')      # the portal's own logo …
FULL = os.path.join(base.ROOT, 'static', 'snpsu-logo.png')  # … and its large original
WIDE = 1100                      # sharp in print at 9 cm (300 dots an inch)


def _png(image: Image.Image) -> bytes:
    out = io.BytesIO()
    image.save(out, 'PNG', optimize=True)
    return out.getvalue()


def _trim(image: Image.Image) -> Image.Image:
    box = image.getchannel('A').point(lambda a: 255 if a > 8 else 0).getbbox()
    return image.crop(box) if box else image


def _relettered(image: Image.Image, light: bool, colour: str) -> Image.Image:
    """The picture with its light (or dark) grey-to-white parts in this colour."""
    data = np.asarray(image).astype(np.int16).copy()
    top, low = data[..., :3].max(-1), data[..., :3].min(-1)
    grey = (top - low) < 40
    chosen = grey & ((low > 170) if light else (top < 90))
    data[chosen, :3] = [int(colour[i:i + 2], 16) for i in (1, 3, 5)]
    return Image.fromarray(data.astype(np.uint8), 'RGBA')


def _crest_width(image: Image.Image) -> int:
    """Where the shield ends: the first clear gap from the left, or the whole width."""
    ink = np.asarray(image.getchannel('A')).max(0) > 8
    gap = max(4, image.width // 100)
    for x in range(image.width // 12, image.width - gap):
        if not ink[x:x + gap].any():
            return x
    return image.width


@lru_cache(maxsize=4)
def _made(path: str, stamp: float, colour: str) -> Dict[str, Tuple[bytes, float]]:
    image = _trim(Image.open(path).convert('RGBA'))
    if image.width > WIDE:
        image = image.resize((WIDE, round(image.height * WIDE / image.width)), Image.LANCZOS)
    dark = _relettered(image, True, colour)
    width = _crest_width(image)
    if width < image.width:
        # the shield keeps its white lines: only the lettering changes colour
        dark.paste(image.crop((0, 0, width, image.height)), (0, 0))
    crest = _trim(image.crop((0, 0, width, image.height)))
    made = {'logo': dark, 'logo-light': _relettered(image, False, '#ffffff'), 'crest': crest}
    return {k: (_png(v), v.width / v.height) for k, v in made.items()}


def pictures() -> Dict[str, Tuple[bytes, float]]:
    """{'logo' | 'logo-light' | 'crest': (PNG, width / height)}; empty when there is no logo."""
    brand = base.branding()
    path = brand['logo']
    if not path:
        return {}
    if os.path.relpath(path, base.ROOT) == OURS and os.path.isfile(FULL):
        path = FULL
    return _made(path, os.path.getmtime(path), brand['primary'] if len(brand['primary']) == 7 else '#0c1240')
