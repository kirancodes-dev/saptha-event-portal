"""
certstudio/importing — a design made somewhere else, as one of ours (UPG-815).

pptx.py, svg.py and pdf.py each read one kind of file into a `Taken`: items of
document.py on an A4 page, the pictures they use, and notes on what couldn't be
taken over. What our format can't say as words, shapes or pictures of its own
(a drawing cut by another, a soft mask) is drawn once and kept as a picture, so
that the page looks as it did. The files come from outside: nothing in them is
trusted, nothing outside them is opened, and `document.clean` has the last word.
"""
from .common import Taken, Unreadable                        # noqa: F401
from .words import offers                                    # noqa: F401
