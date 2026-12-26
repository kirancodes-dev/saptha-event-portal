"""
certstudio/build.py — writes the files of static/certstudio/ (UPG-800, UPG-802, UPG-803).

    python -m certstudio.build            everything whose source changed
    python -m certstudio.build --check    says what is out of date, writes nothing

fonts.json comes from the font files and font-names.webp is each font's name
in its own letters; shapes.json, art/*.json and the event pictures (pictures.json and
pictures/*.json) come from certstudio/artwork/, templates/*.json from certstudio/templates/, and the template pictures
(thumbs/*.webp) from printing each template.
"""
import hashlib
import importlib
import io
import json
import os
import pkgutil
import sys
from concurrent.futures import ProcessPoolExecutor
from typing import Dict

from . import document, fonts, library, shelves

FOLDER = library.FOLDER
THUMB = 480                       # the longer side of a template's picture, in pixels


def _json(value) -> bytes:
    return (json.dumps(value, ensure_ascii=False, separators=(',', ':')) + '\n').encode()


def _modules(package: str):
    """The modules of certstudio.artwork or certstudio.templates, in order."""
    folder = os.path.join(os.path.dirname(os.path.abspath(__file__)), package)
    if not os.path.isdir(folder):
        return []
    names = sorted(m.name for m in pkgutil.iter_modules([folder]) if not m.name.startswith('_'))
    return [importlib.import_module(f'certstudio.{package}.{name}') for name in names]


def library_files() -> Dict[str, bytes]:
    """fonts.json, shapes.json, art/*.json and the event pictures. A module of
    certstudio/artwork has SHAPES, ART or PICTURES: lists of what library.py describes."""
    out = {'fonts.json': _json(fonts.listing())}
    shapes, named = [], []
    for module in _modules('artwork'):
        shapes.extend(getattr(module, 'SHAPES', []))
        if getattr(module, 'ART', None):
            out[f"art/{module.__name__.rsplit('.', 1)[1]}.json"] = _json({'art': module.ART})
        for one in getattr(module, 'PICTURES', []):
            named.append({k: v for k, v in one.items() if k != 'p'})
            out[f"pictures/{one['id']}.json"] = _json(one)
    out['shapes.json'] = _json({'shapes': shapes})
    out['pictures.json'] = _json({'art': named})
    return out


def template_files() -> Dict[str, bytes]:
    """templates/index.json, with the shelves of the picker, and one file for each template. A module of
    certstudio/templates has TEMPLATES: dicts with id, n, cat, k, for and doc,
    topic and style unless shelves.py names them, and show if its picture has other example details than usual."""
    out, index = {}, []
    for module in _modules('templates'):
        for template in getattr(module, 'TEMPLATES', []):
            doc = document.clean(dict(template['doc'], about=template['id']))
            entry = {'id': template['id'], 'n': template['n'], 'cat': template['cat'], 'k': template.get('k', ''),
                     'page': doc['page'], 'for': template.get('for', []), 'c': doc['theme']['c'], **shelves.place(template, doc)}
            index.append(entry)
            show = {'show': template['show']} if template.get('show') else {}
            out[f"templates/{template['id']}.json"] = _json(dict(entry, doc=doc, **show))
    out['templates/index.json'] = _json({'shelves': shelves.shelves(index), 'styles': shelves.STYLES, 'templates': index})
    return out


def picture(doc: dict, side: int = THUMB, quality: int = 80, own_fonts=None, pictures=None, show=None) -> bytes:
    """A small picture of a design with example details, or those in show, as WebP."""
    import certificate_pdf
    from PIL import Image
    from . import pdf
    made = pdf.render(doc, dict(document.samples(), **(show or {})), people=EXAMPLE_PEOPLE, verify_url='https://example.org/v/SE-0000-0000',
                      own_fonts=own_fonts, pictures=pictures)
    image = Image.open(io.BytesIO(certificate_pdf.to_png(made, side / 842 * 2))).convert('RGB')
    image.thumbnail((side, side), Image.LANCZOS)
    out = io.BytesIO()
    image.save(out, 'WEBP', quality=quality, method=6)
    return out.getvalue()


NAMES_FILE, NAME_ROW, NAMES_WIDE = 'font-names.webp', 28, 236       # a row's height and width; the picture has two pixels for each


def _names_mark() -> str:
    """What the picture of the fonts' names was made from: their order, names and files."""
    import certificate_pdf
    given = [(key, fonts.NAMES[key], os.path.getsize(os.path.join(certificate_pdf.FONT_DIR, file)))
             for key, (_label, file, _bold) in certificate_pdf.FACES.items()]
    return hashlib.sha256(_json([2, given, NAME_ROW, NAMES_WIDE, SAMPLES])).hexdigest()[:16]


SAMPLES = ((0x0C95, 'ಕನ್ನಡ'), (0x0915, 'हिन्दी'))


def names_picture() -> bytes:
    """Every ready font's name in its own letters, one row for each in the order of
    fonts.json, so the font list shows them all without loading one. Only how dark
    a point is counts: the page colours it (certstudio.css, .cs-fonts__name)."""
    import certificate_pdf
    from PIL import Image, ImageFont, ImageOps
    from . import pdf
    keys, room, each = list(certificate_pdf.FACES), 60, 14              # drawn large and far apart first, then each fitted to its row
    whole = Image.new('L', (NAMES_WIDE * 2, len(keys) * NAME_ROW * 2), 255)
    for start in range(0, len(keys), each):
        items = []
        for n, key in enumerate(keys[start:start + each]):
            face, name = fonts.font(key), fonts.NAMES[key]
            if fonts.CATEGORIES[key] == 'Indian':
                name += '  ' + next(sample for letter, sample in SAMPLES if letter in face.chars)
            high = -ImageFont.truetype(os.path.join(certificate_pdf.FONT_DIR, certificate_pdf.FACES[key][1]), 1000).getbbox('H', anchor='ls')[1] / 1000
            items.append({'id': f'n{n}', 't': 'text', 'text': name, 'font': key, 'size': min(max(13, 12.5 / high), 27), 'fill': '#000000',
                          'al': 'l', 'va': 'm', 'x': 12, 'y': n * room, 'w': 580, 'h': room, 'lh': 1})
        doc = document.clean({'page': 'portrait', 'bg': '#ffffff', 'items': items})
        page = ImageOps.invert(Image.open(io.BytesIO(certificate_pdf.to_png(pdf.render(doc, {}), 4))).convert('L'))
        for n in range(len(items)):
            word = page.crop((0, n * room * 4, page.width, (n + 1) * room * 4))
            word = word.crop(word.getbbox())
            w, h = word.width / 4, word.height / 4
            k = min(max(1, 16 / h), (NAME_ROW - 3) / h, (NAMES_WIDE - 8) / w)          # thin scripts larger, tall letters inside their row
            word = ImageOps.invert(word.resize((round(w * k * 2), round(h * k * 2)), Image.LANCZOS))
            whole.paste(word, (6, (start + n) * NAME_ROW * 2 + (NAME_ROW * 2 - word.height) // 2))
    dark = Image.new('LA', whole.size, 0)
    dark.putalpha(ImageOps.invert(whole))
    out = io.BytesIO()
    dark.convert('RGBA').save(out, 'WEBP', quality=60, alpha_quality=70, method=6)
    return out.getvalue()


EXAMPLE_PEOPLE = [{'name': 'Dr. Asha Menon', 'title': 'Vice Chancellor'}, {'name': 'Prof. Ravi Kumar', 'title': 'Dean'}]


def _thumb(given: tuple) -> tuple:
    key, data = given
    template = json.loads(data)
    return key, picture(template['doc'], show=template.get('show'))


def _together(work, tasks: list):
    """Each task's result, by several processes when there is much to draw."""
    if len(tasks) < 8:
        yield from map(work, tasks)
        return
    with ProcessPoolExecutor(max(1, (os.cpu_count() or 2) - 2)) as pool:
        yield from pool.map(work, tasks, chunksize=4)


def _marks_path() -> str:
    return os.path.join(FOLDER, 'thumbs', 'sources.json')


def _marks() -> dict:
    try:
        with open(_marks_path(), encoding='utf-8') as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def _read(name: str) -> bytes:
    try:
        with open(os.path.join(FOLDER, name), 'rb') as f:
            return f.read()
    except OSError:
        return b''


def _write(name: str, data: bytes):
    path = os.path.join(FOLDER, name)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'wb') as f:
        f.write(data)


def source_mark(template: bytes) -> str:
    """What a template's picture was made from: the template, the artwork in it and its example details."""
    given = json.loads(template)
    source = _json(library.freeze(given['doc'])) + (_json(given['show']) if given.get('show') else b'')
    return hashlib.sha256(source).hexdigest()[:16]


def out_of_date() -> list:
    """The files that don't match their source."""
    wanted = library_files()
    wanted.update(template_files())
    stale = [name for name, data in wanted.items() if _read(name) != data]
    for folder in ('art', 'pictures', 'templates'):
        there = os.path.join(FOLDER, folder)
        stale += [f'{folder}/{n}' for n in (os.listdir(there) if os.path.isdir(there) else [])
                  if n.endswith('.json') and f'{folder}/{n}' not in wanted]
    marks = _marks()
    if marks.get('@fonts') != _names_mark() or not _read(NAMES_FILE):
        stale.append(NAMES_FILE)
    for name, data in wanted.items():
        if name.startswith('templates/') and name != 'templates/index.json':
            key = name[10:-5]
            if marks.get(key) != source_mark(data) or not _read(f'thumbs/{key}.webp'):
                stale.append(f'thumbs/{key}.webp')
    return stale


def main(check: bool = False) -> int:
    if check:
        stale = out_of_date()
        print('\n'.join(stale) or 'Everything is up to date.')
        return 1 if stale else 0
    files = library_files()
    for name, data in files.items():
        if _read(name) != data:
            _write(name, data)
            print('wrote', name)
    library.forget()
    made = template_files()
    for folder, wanted in (('art', files), ('pictures', files), ('templates', made)):
        there = os.path.join(FOLDER, folder)
        for n in (os.listdir(there) if os.path.isdir(there) else []):
            if n.endswith('.json') and f'{folder}/{n}' not in wanted:
                os.remove(os.path.join(there, n))
                print('removed', f'{folder}/{n}')
    marks, kept = _marks(), {'@fonts': _names_mark()}
    if marks.get('@fonts') != kept['@fonts'] or not _read(NAMES_FILE):
        _write(NAMES_FILE, names_picture())
        print('drew', NAMES_FILE)
    wanted = []
    for name, data in made.items():
        if _read(name) != data:
            _write(name, data)
            print('wrote', name)
        if name == 'templates/index.json':
            continue
        key = name[10:-5]
        kept[key] = source_mark(data)
        if marks.get(key) != kept[key] or not _read(f'thumbs/{key}.webp'):
            wanted.append((key, data))
    for key, drawn in _together(_thumb, wanted):
        _write(f'thumbs/{key}.webp', drawn)
        print('drew', f'thumbs/{key}.webp')
    thumbs = os.path.join(FOLDER, 'thumbs')
    for n in (os.listdir(thumbs) if os.path.isdir(thumbs) else []):
        if n.endswith('.webp') and n[:-5] not in kept:
            os.remove(os.path.join(thumbs, n))
            print('removed', f'thumbs/{n}')
    if kept != marks:
        _write('thumbs/sources.json', _json(kept))
    return 0


if __name__ == '__main__':
    sys.exit(main('--check' in sys.argv[1:]))
