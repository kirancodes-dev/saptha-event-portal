"""UPG-849: a browser test that fails doesn't silence the ones after it, and
each run keeps its sessions to itself."""
import os
import pathlib
import subprocess
import sys

import pytest

from tests import headless

ROOT = pathlib.Path(__file__).resolve().parent.parent
LEAVES_IT_OPEN = '''
from tests.headless import chromium

def test_fails_before_it_closes_the_browser():
    p, browser = chromium()
    assert browser.new_page().goto('about:blank') and False
    p.stop()
'''
NEXT = '''
from tests.headless import chromium

def test_%s():
    p, browser = chromium()
    page = browser.new_page()
    page.set_content('<h1>here</h1>')
    assert page.inner_text('h1') == 'here'
    browser.close()
    p.stop()
'''


def _run(folder, *files):
    return subprocess.run([sys.executable, '-m', 'pytest', *map(str, files), '-q', '-rs', '-p', 'no:cacheprovider', '-o', 'addopts=',
                           '--rootdir', str(folder), '-c', os.devnull],
                          cwd=ROOT, env=dict(os.environ, PYTHONPATH=str(ROOT)), capture_output=True, text=True, timeout=100)


def test_the_tests_after_a_failed_one_run(tmp_path):
    p, browser = headless.chromium()       # skips here when Chromium isn't installed at all
    browser.close()
    p.stop()
    first, second = tmp_path / 'test_first.py', tmp_path / 'test_second.py'
    first.write_text(LEAVES_IT_OPEN + NEXT % 'in_the_same_file')
    second.write_text(NEXT % 'in_the_next_file')
    said = _run(tmp_path, first, second).stdout
    assert '1 failed, 2 passed' in said and 'skipped' not in said, said[-2000:]


def test_only_a_missing_chromium_is_a_skip(monkeypatch):
    sync_api = pytest.importorskip('playwright.sync_api')

    def fails(words):
        class Stub:
            chromium = property(lambda self: self)

            def start(self):
                return self

            def launch(self):
                raise sync_api.Error(words)

            def stop(self):
                pass
        return lambda: Stub()
    monkeypatch.setattr(sync_api, 'sync_playwright', fails("Executable doesn't exist at /nowhere"))
    with pytest.raises(pytest.skip.Exception):
        headless.chromium()
    monkeypatch.setattr(sync_api, 'sync_playwright', fails('Target crashed'))
    with pytest.raises(sync_api.Error):
        headless.chromium()
    assert headless._running == {}


def test_two_runs_share_no_folder_of_sessions():
    ask = "import tests, os; print(os.environ['SESSION_FILE_DIR'], os.path.isdir(os.environ['SESSION_FILE_DIR']))"
    env = {k: v for k, v in os.environ.items() if k != 'SESSION_FILE_DIR'}
    one, two = (subprocess.run([sys.executable, '-c', ask], cwd=ROOT, env=env, capture_output=True, text=True,
                               timeout=60).stdout.split() for _ in range(2))
    assert one[1] == two[1] == 'True' and one[0] != two[0]
    assert not os.path.exists(one[0])                                     # and nothing is left behind
    kept = subprocess.run([sys.executable, '-c', ask], cwd=ROOT, env=dict(env, SESSION_FILE_DIR=str(ROOT)),
                          capture_output=True, text=True, timeout=60).stdout.split()
    assert kept == [str(ROOT), 'True']                                    # a folder named for the run is used
