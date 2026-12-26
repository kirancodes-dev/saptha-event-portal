"""
tests/test_build_stamp.py — UPG-631: after a deploy, a returning visitor's first
page has the new styles and scripts, not the copy their browser kept.
"""
import re

import pytest

import services_build
import services_releases
from tests.headless import chromium, live_server


def _worker(app):
    text = app.test_client().get('/sw.js').get_data(as_text=True)
    return text, re.search(r"const CACHE_VERSION\s*=\s*'([^']+)'", text).group(1)


@pytest.fixture(autouse=True)
def fresh():
    services_build.files.cache_clear()
    yield
    services_build.files.cache_clear()


def test_the_worker_changes_with_the_release_the_deploy_and_the_files(real_app, monkeypatch, tmp_path):
    app, _ = real_app
    first, name = _worker(app)
    assert name.startswith('sapthaevent-' + services_releases.version()) and name != 'sapthaevent-dev'
    assert _worker(app)[0] == first                       # the same between two requests of one deploy
    names = {name}
    monkeypatch.setenv('K_REVISION', 'saptha-00099-abc')
    names.add(_worker(app)[1])
    monkeypatch.setattr(services_releases, 'version', lambda: 'v9.9')
    names.add(_worker(app)[1])
    for text in ('a{}', 'b{}'):
        (tmp_path / 'static' / 'css').mkdir(parents=True, exist_ok=True)
        (tmp_path / 'static' / 'css' / 'x.css').write_text(text)
        monkeypatch.setattr(services_build, 'ROOT', str(tmp_path))
        services_build.files.cache_clear()
        names.add(_worker(app)[1])
    assert len(names) == 5


def test_a_page_says_which_build_it_is(real_app):
    app, _ = real_app
    page = app.test_client().get('/login')
    assert page.headers[services_build.HEADER] == services_build.stamp()
    assert services_build.HEADER not in app.test_client().get('/robots.txt').headers


def test_the_first_page_after_a_deploy_uses_the_new_file(real_app, monkeypatch):
    """The visitor's browser holds the last build's worker and its copy of the styles."""
    app, _ = real_app
    colour = {'now': 'rgb(1, 2, 3)'}
    usual = app.view_functions['static']

    def styled(filename, **kwargs):
        if filename != 'css/global.css':
            return usual(filename=filename, **kwargs)
        return app.response_class(f"#build-probe {{ color: {colour['now']}; }}", mimetype='text/css',
                                  headers={'Cache-Control': 'no-cache'})   # as Flask sends them
    monkeypatch.setitem(app.view_functions, 'static', styled)
    monkeypatch.setattr(services_build, 'stamp', lambda: 'one')
    shown = """() => { const d = document.createElement('div'); d.id = 'build-probe'; document.body.append(d);
                       return getComputedStyle(d).color; }"""
    p, browser = chromium()
    try:
        with live_server(app) as server:
            base = server.url
            page = browser.new_context().new_page()
            page.goto(base + '/login')
            page.evaluate("() => navigator.serviceWorker.ready")
            page.wait_for_function("() => !!navigator.serviceWorker.controller")
            page.goto(base + '/login')
            page.goto(base + '/login')
            assert page.evaluate(shown) == 'rgb(1, 2, 3)'
            assert page.evaluate("() => caches.keys()") == ['sapthaevent-one']
            colour['now'] = 'rgb(4, 5, 6)'                    # a deploy
            monkeypatch.setattr(services_build, 'stamp', lambda: 'two')
            page.goto(base + '/login')
            assert page.evaluate(shown) == 'rgb(4, 5, 6)'
    finally:
        browser.close()
        p.stop()
