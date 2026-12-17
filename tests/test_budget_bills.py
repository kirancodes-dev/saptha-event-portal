"""
tests/test_budget_bills.py — UPG-511: the bill file on a budget expense.

1. The organiser attaches a PDF or image bill to an expense, when adding it or
   later; the line then counts as billed.
2. Only the organiser, admins and approvers can download it, as an attachment.
3. Anything that isn't a PDF, JPEG or PNG, and anything over the size limit,
   is refused and nothing is stored.
"""
import io

import pytest

import services_budget as sb
from tests.test_budget_ledger import _add, _setup

PDF = b'%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF\n'
PNG = b'\x89PNG\r\n\x1a\n' + b'\x00' * 64


@pytest.fixture(autouse=True)
def _private_dir(tmp_path, monkeypatch):
    monkeypatch.setenv('PRIVATE_STORAGE_DIR', str(tmp_path / 'private'))


def _expense(db, eid):
    return next(i for i in sb.items(db, eid) if i['kind'] == 'expense')


def test_the_organiser_attaches_a_bill_and_the_line_counts_as_billed(real_app):
    db, c, eid = _setup(real_app)
    _add(c['spoc'], eid, kind='expense', category='Food', amount='1200',
         bill_file=(io.BytesIO(PDF), 'lunch.pdf'))
    _add(c['spoc'], eid, kind='expense', category='Printing', amount='300')
    assert sb.summary(db, eid)['missing_bills'] == 1
    later = next(i for i in sb.items(db, eid) if i['category'] == 'Printing')
    c['spoc'].post(f"/budgets/item/{later['id']}/bill", data={'bill_file': (io.BytesIO(PNG), 'flex.png')})
    assert sb.summary(db, eid)['missing_bills'] == 0
    page = c['spoc'].get(f'/budgets/{eid}').get_data(as_text=True)
    assert page.count('class="bill-link"') == 2 and 'no bill yet' not in page


def test_only_the_organiser_admins_and_approvers_download_the_bill(real_app):
    db, c, eid = _setup(real_app)
    _add(c['spoc'], eid, kind='expense', amount='500', bill_file=(io.BytesIO(PDF), 'bill.pdf'))
    item = _expense(db, eid)
    for who in ('spoc', 'admin'):
        resp = c[who].get(f"/budgets/item/{item['id']}/bill")
        assert resp.status_code == 200 and resp.data == PDF and resp.mimetype == 'application/pdf'
        assert resp.headers['Content-Disposition'].startswith('attachment')
        assert resp.headers['X-Content-Type-Options'] == 'nosniff'
    assert c['other'].get(f"/budgets/item/{item['id']}/bill").status_code == 403
    # another SPOC can't attach a bill to someone else's line either
    _add(c['spoc'], eid, kind='expense', category='Venue', amount='50')
    bare = next(i for i in sb.items(db, eid) if i['category'] == 'Venue')
    assert c['other'].post(f"/budgets/item/{bare['id']}/bill",
                           data={'bill_file': (io.BytesIO(PDF), 'x.pdf')}).status_code == 403
    assert not sb.get_item(db, bare['id']).get('bill_file')


def test_other_files_and_oversized_bills_are_refused(real_app):
    db, c, eid = _setup(real_app)
    _add(c['spoc'], eid, kind='expense', amount='500')
    item = _expense(db, eid)
    for data, name in ((b'<html><script>alert(1)</script></html>', 'bill.pdf'),
                       (b'%PDF-' + b'0' * (sb.BILL_MB * 1024 * 1024), 'huge.pdf')):
        c['spoc'].post(f"/budgets/item/{item['id']}/bill", data={'bill_file': (io.BytesIO(data), name)})
        assert not sb.get_item(db, item['id']).get('bill_file')
    # and a disguised file on a new expense stops the whole line
    _add(c['spoc'], eid, kind='expense', category='Travel', amount='80',
         bill_file=(io.BytesIO(b'MZ\x90\x00not a bill'), 'bus.png'))
    assert not any(i['category'] == 'Travel' for i in sb.items(db, eid))
    # bills go on expenses only
    with pytest.raises(sb.BillError):
        sb.attach_bill(db, {'id': 'x', 'event_id': eid, 'kind': 'income'}, PDF)
