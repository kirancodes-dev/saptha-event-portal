"""
tests/headless.py — run a page the app rendered in headless Chromium and
collect its script errors and CSP violations (UPG-67, UPG-70, UPG-72).

The page's own /static files are served from disk; every other request
(CDNs, the network) is blocked, so a test never leaves the machine. Tests that
use it skip when Playwright or its Chromium isn't installed
(`pip install playwright && python -m playwright install chromium`).
"""
import mimetypes
import os
from urllib.parse import urlparse

import pytest

ORIGIN = 'http://localhost'
STATIC = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'static')


_running = {}     # the one Playwright of this process, and who still uses it (UPG-849)


class _Use:
    """What chromium() hands out as Playwright: the last one to stop it does so."""

    def __init__(self, browser):
        self.browser = browser

    def stop(self):
        if self in _running.get('uses', ()):
            _running['uses'].remove(self)
            if not _running['uses']:
                _stop()


def _stop():
    uses, playwright = _running.get('uses', []), _running.get('playwright')
    _running.clear()
    for use in uses:
        try:
            use.browser.close()
        except Exception:   # nosec B110 - closed already, or its test broke it
            pass
    if playwright:
        playwright.stop()


def chromium():
    """(Playwright, browser); the caller closes the one and stops the other.

    Only one Playwright can run at a time. A test that failed before it closed
    its own used to leave it running, and then every later browser test was
    skipped as if Chromium weren't installed. A skip now means just that; any
    other trouble is a failure, and what an earlier test file left is closed."""
    sync_api = pytest.importorskip('playwright.sync_api')
    test_file = os.environ.get('PYTEST_CURRENT_TEST', '').split('::')[0]
    if _running and _running['file'] != test_file:
        _stop()
    if not _running:
        _running.update(playwright=sync_api.sync_playwright().start(), file=test_file, uses=[])
    try:
        browser = _running['playwright'].chromium.launch()
    except sync_api.Error as exc:
        if not _running['uses']:
            _stop()
        if "Executable doesn't exist" in str(exc):
            pytest.skip(f'headless Chromium unavailable: {exc}')
        raise
    use = _Use(browser)
    _running['uses'].append(use)
    return use, browser


def _serve_static(route):
    path = urlparse(route.request.url).path
    if path.startswith('/static/'):
        local = os.path.normpath(os.path.join(STATIC, path[len('/static/'):]))
        if local.startswith(STATIC) and os.path.isfile(local):
            with open(local, 'rb') as fh:
                return route.fulfill(status=200, body=fh.read(),
                                     content_type=mimetypes.guess_type(local)[0] or 'application/octet-stream')
    return route.abort()


def page_problems(html, path='/', csp=None, wait_ms=500, stand_ins=None):
    """Load `html` as if served at `path` (with the given CSP header, if any);
    return (page errors, CSP violations, navigations). `stand_ins` maps a URL
    substring to (body, content type) for an outside file the test replaces."""
    p, browser = chromium()
    try:
        page = browser.new_page()
        errors, csp_violations, navigations = [], [], []
        page.on('pageerror', lambda e: errors.append(str(e)))
        page.on('console', lambda m: csp_violations.append(m.text)
                if m.type == 'error' and 'Content Security Policy' in m.text else None)
        page.on('framenavigated', lambda f: navigations.append(f.url) if f == page.main_frame else None)

        def handle(route):
            if urlparse(route.request.url).path == path and route.request.resource_type == 'document':
                headers = {'Content-Type': 'text/html; charset=utf-8'}
                if csp:
                    headers['Content-Security-Policy'] = csp
                return route.fulfill(status=200, body=html, headers=headers)
            for needle, (body, ctype) in (stand_ins or {}).items():
                if needle in route.request.url:
                    return route.fulfill(status=200, body=body, content_type=ctype)
            return _serve_static(route)
        page.route('**/*', handle)
        page.goto(ORIGIN + path, wait_until='load')
        page.wait_for_timeout(wait_ms)
        return errors, csp_violations, navigations
    finally:
        browser.close()
        p.stop()


class live_server:
    """Serve the test app on 127.0.0.1 (a free port) in a thread, for checks
    that need real requests, such as a service worker installing (UPG-72)."""
    def __init__(self, flask_app):
        from werkzeug.serving import make_server
        self.server = make_server('127.0.0.1', 0, flask_app, threaded=True)
        self.url = f'http://127.0.0.1:{self.server.server_port}'

    def __enter__(self):
        import threading
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        return self

    def __exit__(self, *exc):
        self.server.shutdown()
        self.thread.join(timeout=5)


def navigations_on_first_visit(url, cookies=(), settle_ms=2500):
    """Open `url` in a fresh browser profile and count main-frame navigations
    while the page settles (a service worker installs and takes control)."""
    p, browser = chromium()
    try:
        context = browser.new_context()
        if cookies:
            context.add_cookies(list(cookies))
        page = context.new_page()
        navigations = []
        page.on('framenavigated', lambda f: navigations.append(f.url) if f == page.main_frame else None)
        page.goto(url, wait_until='load')
        page.wait_for_timeout(settle_ms)
        controlled = page.evaluate('!!(navigator.serviceWorker && navigator.serviceWorker.controller)')
        return navigations, controlled
    finally:
        browser.close()
        p.stop()


# ── The CDN files the templates load, for browser checks that need them ──────
# Every CDN <script>/<link> carries an integrity hash (UPG-24). A copy is
# downloaded once into tests/.cdn-cache (git-ignored), kept only if it matches
# that hash, and served in place of the CDN; the browser checks the hash again.

CDN_CACHE = os.path.join(os.path.dirname(os.path.abspath(__file__)), '.cdn-cache')


def cdn_files():
    """{url: integrity} for every hashed CDN file a template loads."""
    import glob
    import re
    found = {}
    root = os.path.join(os.path.dirname(STATIC), 'templates')
    for path in glob.glob(os.path.join(root, '**', '*.html'), recursive=True):
        with open(path, encoding='utf-8') as fh:
            for tag in re.findall(r'<(?:script|link)\b[^>]*>', fh.read(), re.S):
                url = re.search(r'''(?:src|href)="(https://[^"]+)"''', tag)
                sri = re.search(r'integrity="(sha(?:256|384|512)-[^"]+)"', tag)
                if url and sri:
                    found[url.group(1)] = sri.group(1)
    return found


def _matches(body, integrity):
    import base64
    import hashlib
    algo, _, digest = integrity.partition('-')
    return base64.b64encode(hashlib.new(algo, body).digest()).decode() == digest


def cdn_body(url, integrity):
    """The file's bytes from the cache, downloading it once; None when it can't
    be fetched or doesn't match its hash."""
    import hashlib
    import urllib.request
    os.makedirs(CDN_CACHE, exist_ok=True)
    local = os.path.join(CDN_CACHE, hashlib.sha256(url.encode()).hexdigest())
    if os.path.isfile(local):
        with open(local, 'rb') as fh:
            body = fh.read()
        if _matches(body, integrity):
            return body
    try:
        with urllib.request.urlopen(url, timeout=30) as resp:   # nosec B310 (fixed https CDN URLs from our templates)
            body = resp.read()
    except Exception:
        return None
    if not _matches(body, integrity):
        return None
    with open(local, 'wb') as fh:
        fh.write(body)
    return body


def cdn_stand_ins():
    """{url: (body, content type)} for every hashed CDN file; skips the test if
    any can't be had (offline and not cached yet)."""
    out = {}
    for url, sri in cdn_files().items():
        body = cdn_body(url, sri)
        if body is None:
            pytest.skip(f'CDN file unavailable offline and not cached: {url}')
        out[url] = (body, 'text/css' if url.endswith('.css') else 'application/javascript')
    return out


def until(page, js, seconds=10):
    """Waits until js is true on the page. Playwright's own wait_for_function asks again with eval,
    which the portal's page rules (CSP) forbid: it works only when the first look is already true."""
    for _ in range(seconds * 20):
        if page.evaluate(js):
            return
        page.wait_for_timeout(50)
    raise AssertionError(f'not true after {seconds} s: {js}')
