"""UPG-802: every ready template of the general set is printed the same by both engines.

In a file of its own because it opens some 200 pages: it can run beside
tests/test_certificate_studio_library.py, which has the tests of the library.
"""
import pytest

from tests.studio_browser import Studio
from tests.test_certificate_studio_library import FAMILIES, prints_alike


@pytest.fixture(scope='module')
def studio():
    with Studio() as s:
        yield s
        assert s.errors == []


@pytest.mark.parametrize('family', sorted(FAMILIES))
def test_every_template_looks_the_same_in_the_browser_and_in_the_pdf(studio, family):
    prints_alike(studio, FAMILIES[family])
