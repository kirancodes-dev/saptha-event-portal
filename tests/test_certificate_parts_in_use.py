"""
tests/test_certificate_parts_in_use.py — UPG-806: no certificate module, function,
page, script or style is left without a use, and the ones that were removed stay
gone (the borrowed drawing library with the page around it, the second and third
PDF writers). Links to certificates from before are in test_certificate_verification.
"""
import collections
import functools
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
GONE = ('utils_certificate.py', 'services_certificate.py', 'static/vendor/fabric', 'templates/certificates/designer.html',
        'static/js/pages/certificates__designer.js', 'static/css/designer.css', 'tests/js/designer_smoke.js')
OURS = ('certificate_pdf.py', 'services_certificate*.py', 'services_signatories.py', 'routes_certificate*.py', 'certstudio/*.py')
SCRIPTS = ('static/js/certstudio/*.js', 'static/js/certificates/*.js', 'static/js/pages/certificates__*.js')
STYLES = ('static/css/certstudio.css', 'static/css/certificates.css')
# Called by many tests only: the words of a printed certificate, and issuing without the run's chunks around it
FOR_TESTS = {('certificate_pdf.py', 'text_of'), ('services_certificates.py', 'issue_event')}


def _files(*patterns):
    return sorted(p for pattern in patterns for p in ROOT.glob(pattern))


@functools.lru_cache(maxsize=None)
def _text(path):
    return path.read_text(encoding='utf-8', errors='ignore')


@functools.lru_cache(maxsize=None)
def _everything():
    """All the portal's own code, tests aside: how often each word is in it."""
    words = collections.Counter()
    for path in _files('*.py', 'certstudio/**/*.py', 'tasks/*.py', 'ops/**/*.py', 'scripts/*.py', 'templates/**/*.html',
                       'static/js/**/*.js'):
        words.update(re.findall(r'\w+', _text(path)))
    return words


def test_what_was_removed_stays_gone():
    assert not [name for name in GONE if (ROOT / name).exists()]
    # Only the text of a certificate link is left of it: nothing imports or loads what was removed
    for path in _files('*.py', 'certstudio/**/*.py', 'tasks/*.py', 'templates/**/*.html', 'static/js/**/*.js'):
        assert not re.search(r'\b(utils_certificate|services_certificate)\b(?!s)\s*(import|\.)|import (utils_certificate|services_certificate)\b|'
                             r'vendor/fabric|certificates__designer|css/designer\.css', _text(path)), path.name


def test_every_function_and_constant_has_a_use():
    words, unused = _everything(), []
    for path in _files(*OURS):
        name = str(path.relative_to(ROOT))
        for m in re.finditer(r'((?:^@.*\n)*)^(?:    )?(?:def|class) (\w+)|^([A-Z][A-Z_0-9]+)\b[^=\n]*=', _text(path), re.M):
            found = m.group(2) or m.group(3)
            if 'route(' in (m.group(1) or '') or found.startswith('__') or (name, found) in FOR_TESTS:
                continue
            if words[found] < 2:
                unused.append(f'{name}: {found}')
    assert not unused


def test_every_module_page_script_and_style_is_used():
    code = {p: _text(p) for p in _files('*.py', 'certstudio/**/*.py', 'tasks/*.py')}
    pages = {p: _text(p) for p in _files('templates/**/*.html')}
    alone = []
    for path in _files(*OURS):
        if path.stem not in ('__init__', '__main__', 'build') and not any(
                re.search(rf'\b{path.stem}\b', text) for other, text in code.items() if other != path):
            alone.append(path.name)
    for path in _files('templates/certificates/*.html'):
        if not any(f'certificates/{path.name}' in text for other, text in {**code, **pages}.items() if other != path):
            alone.append(path.name)
    for path in _files(*SCRIPTS):
        # studio.html names its parts in a list, without the .js
        if not any(re.search(rf"""[/'"]{re.escape(path.stem)}(\.js)?['"]""", text) for text in pages.values()):
            alone.append(path.name)
    for path in _files(*STYLES):
        if not any(f'css/{path.name}' in text for text in pages.values()):
            alone.append(path.name)
    assert not alone


def test_every_style_is_worn():
    """Each class in the certificate styles is on a page or put there by a script."""
    worn = set()
    for path in _files('templates/**/*.html', 'static/js/**/*.js', 'routes_certificate*.py', 'services_certificate*.py'):
        worn.update(re.findall(r'[A-Za-z][\w-]*', _text(path)))
    idle = {}
    for path in _files(*STYLES):
        css = re.sub(r'/\*.*?\*/|url\([^)]*\)', '', _text(path), flags=re.S)
        named = {c for rule in re.findall(r'([^{}]+)\{', css) for c in re.findall(r'\.(-?[A-Za-z_][\w-]*)', rule)}
        # 'cs-chip--' + kind: a class whose ending comes from a value is found by its beginning
        left = sorted(c for c in named if c not in worn and not any(c.startswith(w) for w in worn if w.endswith('--')))
        if left:
            idle[path.name] = left
    assert not idle
