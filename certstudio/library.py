"""
certstudio/library.py — the ready shapes and artwork a design can use (UPG-803).

They are JSON files under static/certstudio/, read here for the PDF and by the
browser for the editor, so both draw the same outlines:

  shapes.json      {"shapes": [{"id", "n" name, "k" search words, "cat", "d" path in a 100 × 100 box, "e"?: 1,
                               "ar"?: the width / height it looks right at when it isn't square}]}
  art/<file>.json  {"art": [{"id", "n", "k", "cat", "vb": [w, h], "c": [colours], "p": [part, …]}]}
  pictures.json    the event pictures in the same way, but without "p": there are hundreds, so
  pictures/<id>.json   holds each one's drawing, read when a design has it (UPG-824)

A part of an artwork is [path, fill, stroke, stroke width, more]: fill and
stroke are a number (which of the artwork's colours), "#rrggbb" or null; more
is {"o": opacity, "e": 1 for even-odd, "cap": "r"} or left out.
"""
import glob
import json
import os
import re
from functools import lru_cache
from typing import Dict, Optional

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FOLDER = os.path.join(ROOT, 'static', 'certstudio')


@lru_cache(maxsize=1)
def shapes() -> Dict[str, dict]:
    path = os.path.join(FOLDER, 'shapes.json')
    if not os.path.isfile(path):
        return {}
    with open(path, encoding='utf-8') as f:
        return {s['id']: s for s in json.load(f)['shapes']}


@lru_cache(maxsize=1)
def art() -> Dict[str, dict]:
    out: Dict[str, dict] = {}
    for path in sorted(glob.glob(os.path.join(FOLDER, 'art', '*.json'))):
        with open(path, encoding='utf-8') as f:
            out.update({a['id']: a for a in json.load(f)['art']})
    return out


@lru_cache(maxsize=1)
def pictures() -> Dict[str, dict]:
    """The event pictures' names, words and colours, without their drawings."""
    path = os.path.join(FOLDER, 'pictures.json')
    if not os.path.isfile(path):
        return {}
    with open(path, encoding='utf-8') as f:
        return {a['id']: a for a in json.load(f)['art']}


@lru_cache(maxsize=128)
def event_picture(key: str) -> Optional[dict]:
    """One event picture with its drawing."""
    path = os.path.join(FOLDER, 'pictures', f'{key}.json')
    if not re.fullmatch(r'[a-z0-9-]+', key) or not os.path.isfile(path):
        return None
    with open(path, encoding='utf-8') as f:
        return json.load(f)


def forget():
    """The files were written again: what was read from them no longer counts."""
    for kept in (shapes, art, pictures, event_picture):
        kept.cache_clear()


def shape(key: str, doc: Optional[dict] = None) -> Optional[dict]:
    """A named shape: the design's own frozen copy, else the library's."""
    return ((doc or {}).get('lib') or {}).get('shapes', {}).get(key) or shapes().get(key)


def piece(key: str, doc: Optional[dict] = None) -> Optional[dict]:
    """An artwork, in the same way."""
    return ((doc or {}).get('lib') or {}).get('art', {}).get(key) or art().get(key) or event_picture(key)


def used(doc: dict) -> tuple:
    """(names of the shapes, names of the artwork) a design uses."""
    names, works = set(), set()
    for item in doc['items']:
        if item['t'] == 'shape' and item['shape'] not in ('rect', 'ellipse'):
            names.add(item['shape'])
        elif item['t'] == 'image' and item.get('mask') not in (None, 'round', 'ellipse'):
            names.add(item['mask'])
        elif item['t'] in ('art', 'pattern'):
            works.add(item['art'])
        elif item['t'] == 'frame':
            works.update(item.get('motif', {})[k] for k in ('corner', 'edge') if item.get('motif', {}).get(k))
    return names, works


def freeze(doc: dict) -> dict:
    """The design with its shapes and artwork inside it, so a certificate looks
    the same after the library changes."""
    names, works = used(doc)
    kept = {'shapes': {k: {'d': shape(k, doc)['d'], **({'e': 1} if shape(k, doc).get('e') else {})}
                       for k in sorted(names) if shape(k, doc)},
            'art': {k: {part: piece(k, doc)[part] for part in ('vb', 'c', 'p')} for k in sorted(works) if piece(k, doc)}}
    return dict(doc, lib=kept)
