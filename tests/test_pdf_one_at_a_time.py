"""
tests/test_pdf_one_at_a_time.py — BLK-22: two PDF reads at the same moment
crashed the whole portal process.
"""
import os
import re
import subprocess
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# In a process of its own: before the fix it died (exit -6, -5 or -11).
AT_ONCE = '''
import io, threading
from reportlab.pdfgen import canvas
import certificate_pdf, services_certificate_design as design, services_hackathon_eval as hack, utils_storage

out = io.BytesIO()
page = canvas.Canvas(out, pagesize=(842, 595))
page.drawString(100, 300, "Certificate of Asha")
page.showPage(); page.save()
pdf = out.getvalue()
utils_storage.get_private = lambda key: pdf
wrong = []

def visitor(n):
    for _ in range(15):
        try:
            if n % 3 == 0:
                assert certificate_pdf.to_png(pdf, scale=1.4)[:4] == b"\\x89PNG"
            elif n % 3 == 1:
                assert design._from_pdf(pdf).size[0] == design.LONG_SIDE
            else:
                assert hack.pdf_text("a-key") == "Certificate of Asha"
        except Exception as exc:
            wrong.append(repr(exc))

visitors = [threading.Thread(target=visitor, args=(n,)) for n in range(6)]
[v.start() for v in visitors]
[v.join() for v in visitors]
print("wrong:", wrong)
'''


def test_six_people_reading_pdfs_at_once_do_not_crash_the_portal():
    done = subprocess.run([sys.executable, '-c', AT_ONCE], cwd=ROOT, capture_output=True, text=True, timeout=120)
    assert done.returncode == 0, done.stderr[-1500:]
    assert done.stdout.strip().endswith('wrong: []'), done.stdout


def test_every_pdf_is_read_through_the_one_doorway():
    direct = []
    for name in os.listdir(ROOT):
        if name.endswith('.py') and name != 'services_pdf_read.py':
            with open(os.path.join(ROOT, name), encoding='utf-8') as fh:
                if re.search(r'^\s*(import|from) pypdfium2', fh.read(), re.M):
                    direct.append(name)
    assert direct == []


def test_a_broken_pdf_lets_the_next_reader_in():
    import services_certificate_design as design
    with pytest.raises(design.DesignError, match="couldn't be opened"):
        design._from_pdf(b'%PDF-1.4 not really')
    done = subprocess.run([sys.executable, '-c', (
        'import threading, services_certificate_design as d\n'
        'try: d._from_pdf(b"%PDF-1.4 no")\n'
        'except d.DesignError: pass\n'
        'import services_pdf_read as r\n'
        'got = []\n'
        't = threading.Thread(target=lambda: got.append(r._ONE_AT_A_TIME.acquire(timeout=5))); t.start(); t.join()\n'
        'print(got)')], cwd=ROOT, capture_output=True, text=True, timeout=60)
    assert done.stdout.strip().endswith('[True]'), done.stderr[-800:]
