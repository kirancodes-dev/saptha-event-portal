"""UPG-824, criterion 4: designs for single events are printed the same by both engines.

A third of them; the rest are in tests/test_certificate_event_print_more.py and
tests/test_certificate_studio_library.py, to run beside this.
"""
import pytest

from tests.studio_browser import Studio
from tests.test_certificate_studio_library import EVENT_FAMILIES, PRINTED_NEXT, prints_alike


@pytest.fixture(scope='module')
def studio():
    with Studio() as s:
        yield s
        assert s.errors == []


@pytest.mark.parametrize('family', PRINTED_NEXT)
def test_every_event_design_looks_the_same_in_the_browser_and_in_the_pdf(studio, family):
    prints_alike(studio, EVENT_FAMILIES[family])
