"""
services_pdf_read.py — reading PDFs, one at a time (BLK-22).

PDFium, the library behind `pypdfium2`, can't be used by two threads at once:
the whole process crashes, and with it every visitor's request. The portal
answers many people from one process, so every read goes through `open_pdf`,
which makes the next one wait (a certificate takes about a tenth of a second).
Nothing else in the app may import pypdfium2 (tests/test_pdf_one_at_a_time.py).
"""
import threading
from contextlib import contextmanager

_ONE_AT_A_TIME = threading.RLock()


@contextmanager
def open_pdf(data: bytes):
    """The open document. Don't keep its pages or pictures after the block:
    `picture` gives one that can be kept."""
    with _ONE_AT_A_TIME:
        import pypdfium2
        doc = pypdfium2.PdfDocument(data)
        try:
            yield doc
        finally:
            doc.close()


def picture(page, scale: float):
    """The page as an image of its own, free of PDFium's memory."""
    bitmap = page.render(scale=scale)
    try:
        return bitmap.to_pil().copy()
    finally:
        bitmap.close()
