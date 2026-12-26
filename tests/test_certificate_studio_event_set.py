"""UPG-808: 100 designs for single events, each with its own picture and a proper place for the QR code."""
import collections
from io import BytesIO

import pytest
from PIL import Image

import services_certificates as certs
import services_pdf_read
from certstudio import build, checks, document, library, pdf
from certstudio.templates import event_set

DESIGNS = {t['id']: t for t in event_set.TEMPLATES}
LONG = 'Venkata Subrahmanya Lakshmi Narasimha Rajagopalan'
PEOPLE = [{'name': 'Dr. Asha Menon', 'title': 'Vice Chancellor'}, {'name': 'Prof. Ravi Kumar', 'title': 'Dean'},
          {'name': 'Dr. Lakshmi Narayanan', 'title': 'Head of Department'}, {'name': 'Prof. S. Iyer', 'title': 'Convener'}]


def _doc(key):
    return document.clean(dict(DESIGNS[key]['doc'], about=key))


def test_there_are_100_and_they_cover_culture_technology_and_sports():
    assert len(event_set.TEMPLATES) == len(DESIGNS) == 100
    count = collections.Counter(t['cat'] for t in DESIGNS.values())
    assert set(count) == {'Culture', 'Tech', 'Sports'} and min(count.values()) >= 30, count
    assert len({t['n'] for t in DESIGNS.values()}) == 100
    assert {k for t in DESIGNS.values() for k in t['for']} <= set(certs.TYPES)
    for kind in certs.TYPES:                                    # there is something to choose for everybody
        assert sum(kind in t['for'] for t in DESIGNS.values()) >= 20, kind


@pytest.mark.parametrize('key', sorted(DESIGNS))
def test_the_code_has_its_own_place_and_everything_fits(key):
    doc = _doc(key)
    codes = [i for i in doc['items'] if i['t'] == 'qr']
    assert len(codes) == 1
    code = codes[0]
    assert min(code['w'], code['h']) >= checks.QR_LEAST and code['pad'] >= checks.QR_QUIET
    assert code['bg'] and not code.get('r') and code.get('o', 1) == 1 and code['style'] == 'square'
    scan = [i for i in doc['items'] if i['t'] == 'text' and '{{number}}' in i['text']]
    assert len(scan) == 1 and 'Scan to verify' in scan[0]['text']
    for n in range(1, 5):
        assert checks.problems(doc, people=PEOPLE[:n], look=n == 3) == []


@pytest.mark.parametrize('key', sorted(DESIGNS))
def test_a_design_fits_any_event_and_uses_its_own_picture(key):
    design, doc = DESIGNS[key], _doc(key)
    words = ' '.join(i['text'] for i in doc['items'] if i['t'] == 'text')
    assert design['n'].lower() not in words.lower(), 'the event comes from the certificate, not from the design'
    for field in ('title_first', 'title_rest', 'name', 'phrase', 'event', 'date', 'department'):
        assert '{{%s}}' % field in words, field
    assert sum(i['t'] == 'signs' for i in doc['items']) == 1
    art = [i['art'] for i in doc['items'] if i['t'] == 'art']
    assert any(a.startswith('event-') for a in art) and all(library.piece(a) for a in art)
    assert design['show']['event'] == design['n'] and set(design['show']) <= set(document.MERGE)


def test_a_design_prints_with_a_very_long_name_and_its_gallery_picture_shows_its_event():
    made = pdf.render(_doc('event-kabaddi'), dict(document.samples(), name=LONG, title='Special Mention'), people=PEOPLE[:3],
                      verify_url='https://example.org/verify/SE-7KQ4-M2XD-9HTR-P')
    with services_pdf_read.open_pdf(made) as printed:
        page = ' '.join(printed[0].get_textpage().get_text_bounded().split())
    assert LONG in page and 'CERTIFICATE' in page and 'OF SPECIAL MENTION' in page and 'Scan to verify' in page
    design = DESIGNS['event-kabaddi']
    usual, own = build.picture(_doc('event-kabaddi')), build.picture(_doc('event-kabaddi'), show=design['show'])
    assert usual != own and Image.open(BytesIO(own)).size == Image.open(BytesIO(usual)).size
    assert build.source_mark(build._json({'doc': _doc('event-kabaddi')})) != build.source_mark(
        build._json({'doc': _doc('event-kabaddi'), 'show': design['show']}))


@pytest.mark.parametrize('style', ['classic', 'modern'])
def test_a_certificate_without_a_design_has_a_place_for_its_code_too(style):
    import certificate_pdf
    link = 'https://saptha-events.pages.dev/verify/SE-ABCD-EFGH-JKMN-P'
    made = certificate_pdf.render(number='SE-ABCD-EFGH-JKMN-P', name=LONG, cert_type='participation', style=style,
                                  data={'title': 'Certificate of Participation', 'phrase': 'for participating in',
                                        'event_title': 'Saptha Hackathon', 'date': '2026-12-20', 'end_date': '2026-12-21'},
                                  signatories=[dict(p, id=p['name'], order=i) for i, p in enumerate(PEOPLE[:3])],
                                  verify_url=link, issued_on='24 December 2026')
    said = ' '.join(certificate_pdf.text_of(made).split())
    assert 'Scan to verify' in said and 'held on 20 December 2026 to 21 December 2026.' in said and '2026-12' not in said
    side, empty = 66, 66 * 3 / 31                       # the picture brings one empty square of its own
    assert side >= checks.QR_LEAST
    page = Image.open(BytesIO(certificate_pdf.to_png(made, 3))).convert('L')
    left, top = 842 - 112, 595 - 50 - side
    for box in ((left - empty, top - empty, left, top + side + empty), (left + side, top - empty, left + side + empty, top + side + empty),
                (left, top - empty, left + side, top), (left, top + side, left + side, top + side + empty)):
        strip = page.crop([round(v * 3) for v in box])
        assert strip.getextrema()[0] > 200, (style, box)
