"""
services_certificate_print.py — an event's certificates in one file (UPG-805):
the print file, a PDF with a page (or half a page) for each, and the ZIP with a
PDF for each and a list. Both are made of the stored files, exactly as issued.

The print file is written straight to the disk, one certificate after the other,
and a picture that several certificates share (the background, the logo, a
signature) goes in once: 500 certificates on a photo of half a megabyte are one
file of about 10 MB and not 270, and the memory it takes stays small.
"""
import hashlib
import io
import re
import tempfile
import zipfile
from concurrent.futures import ThreadPoolExecutor
from typing import Dict, Iterable, Iterator, List, Tuple

A4 = (595.276, 841.89)
AT_ONCE = 8                 # files fetched from the storage side by side
ORDERS = {'name': 'By name', 'kind': 'By certificate, then name', 'usn': 'By USN', 'team': 'By team, then name'}
LIST_COLUMNS = ['File', 'Name', 'Certificate', 'Place', 'Number', 'USN', 'Team', 'Email', 'Issued on']


class PrintError(ValueError):
    """Why there is no file, in words for the organiser."""


# ── Which certificates, in which order ──────────────────────────────────────

def _usual(text) -> str:
    return ' '.join(str(text or '').casefold().split())


def chosen(certs: List[dict], kinds: Iterable[str] = (), numbers: Iterable[str] = (),
           order: str = 'name') -> List[dict]:
    """The valid certificates of these kinds, or with these numbers, in this order;
    those without a USN or a team come last."""
    from services_certificates import TYPES
    kinds, numbers, place = set(kinds), set(numbers), {k: i for i, k in enumerate(TYPES)}
    rows = [c for c in certs if c['status'] == 'valid' and c.get('pdf_key')
            and (not kinds or c['cert_type'] in kinds) and (not numbers or c['number'] in numbers)]

    def by(c):
        name = (_usual(c['name']), c['number'])
        if order == 'kind':
            return (place.get(c['cert_type'], 99), c.get('position') or 0) + name
        if order in ('usn', 'team'):
            own = _usual(c['data'].get(order))
            return (not own, own) + name
        return name
    return sorted(rows, key=by)


def files(certs: List[dict], leave_out: bool = False) -> Iterator[Tuple[dict, bytes]]:
    """(certificate, its PDF) in order, a few read at a time. A file that is gone
    or isn't the one issued stops it, or is left out when the organiser said so."""
    from utils_storage import StorageError, get_private

    def read(cert):
        try:
            data = get_private(cert['pdf_key'])
        except (StorageError, OSError):
            return None
        return data if hashlib.sha256(data).hexdigest() == cert['pdf_sha256'] else None
    with ThreadPoolExecutor(max_workers=AT_ONCE) as pool:
        for at in range(0, len(certs), AT_ONCE):
            group = certs[at:at + AT_ONCE]
            for cert, data in zip(group, pool.map(read, group)):
                if data is not None:
                    yield cert, data
                elif not leave_out:
                    raise PrintError(f"The file of {cert['name']}’s certificate ({cert['number']}) can’t be read. "
                                     "Correct that certificate to make a new file, or tick “Leave out files that "
                                     "can’t be read”.")


# ── The print file ──────────────────────────────────────────────────────────

_REF = re.compile(rb'(\((?:\\.|[^\\()])*\))|(?<![\d.])(\d+)\s+(\d+)\s+R(?![A-Za-z])', re.S)
_STREAM = re.compile(rb'stream\r?\n')


class _File:
    """The objects of one certificate's PDF, as the portal's PDF library writes
    them: numbered, in the open, with a plain table of where each one is."""

    def __init__(self, data: bytes):
        self.data = data
        at = int(re.search(rb'startxref\s+(\d+)\s+%%EOF\s*$', data).group(1))
        head = re.match(rb'xref\s+0 (\d+)\s+', data[at:at + 40])
        rows = at + head.end()
        starts = [int(data[rows + 20 * n:rows + 20 * n + 10]) for n in range(int(head.group(1)))
                  if data[rows + 20 * n + 17:rows + 20 * n + 18] == b'n']
        ends = dict(zip(sorted(starts), sorted(starts)[1:] + [at]))
        self.at: Dict[int, Tuple[int, int]] = {}
        for start in starts:
            number = re.match(rb'\s*(\d+)\s+\d+\s+obj\s*', data[start:start + 40])
            self.at[int(number.group(1))] = (start + number.end(), data.rindex(b'endobj', start, ends[start]))
        self.root = int(re.search(rb'/Root\s+(\d+)', data[rows:]).group(1))

    def parts(self, number: int) -> Tuple[bytes, bytes]:
        """(the object's own text, its stream with the words around it or b'')."""
        start, end = self.at[number]
        body = self.data[start:end].strip()
        cut = body.find(b'>>')
        while cut >= 0:                                  # the first >> that a stream follows
            found = _STREAM.match(body[cut + 2:].lstrip()[:12])
            if found:
                return body[:cut + 2], body[cut + 2:].lstrip()
            cut = body.find(b'>>', cut + 2)
        return body, b''

    def pages(self) -> List[int]:
        def under(number):
            text = self.parts(number)[0]
            kids = re.search(rb'/Kids\s*\[([^\]]*)\]', text)
            return [n for kid in _REF.finditer(kids.group(1)) for n in under(int(kid.group(2)))] if kids else [number]
        return under(int(re.search(rb'/Pages\s+(\d+)', self.parts(self.root)[0]).group(1)))


def _entry(text: bytes, key: bytes) -> bytes:
    """The value of one entry of a dictionary: a reference, a dictionary, a list or a word."""
    found = re.search(rb'/' + key + rb'(?![A-Za-z])\s*', text)
    if not found:
        return b''
    rest = text[found.end():]
    ref = re.match(rb'\d+\s+\d+\s+R|[^\s<\[/]+|/[^\s/<>\[\]()]+', rest)
    if ref:
        return ref.group(0)
    opened, closed = (b'<<', b'>>') if rest[:2] == b'<<' else (b'[', b']')
    deep = at = 0
    while at < len(rest):
        if rest.startswith(opened, at):
            deep, at = deep + 1, at + len(opened)
        elif rest.startswith(closed, at):
            deep, at = deep - 1, at + len(closed)
            if not deep:
                return rest[:at]
        else:
            at += 1
    return b''


class PrintFile:
    """A PDF written page by page. `per_sheet` 2 puts two on an A4 sheet, each at
    the size of an A5, with marks where to cut."""

    def __init__(self, out, per_sheet: int = 1, title: str = 'Certificates'):
        self.out, self.per_sheet, self.title = out, per_sheet, title
        self.where: Dict[int, int] = {}
        self.known: Dict[bytes, int] = {}
        self.sheets: List[int] = []
        self.waiting: List[tuple] = []                   # forms for the sheet that isn't full yet
        self.count = self.last = 0
        self.tree = self._number()                       # every page names its parent
        out.write(b'%PDF-1.5\n%\xe2\xe3\xcf\xd3\n')

    def _number(self) -> int:
        self.last += 1
        return self.last

    def _write(self, body: bytes, number: int = 0) -> int:
        number = number or self._number()
        self.where[number] = self.out.tell()
        self.out.write(b'%d 0 obj\n' % number + body + b'\nendobj\n')
        return number

    def _shared(self, text: bytes, stream: bytes) -> int:
        """The object's number here: one that is there already is used again."""
        body = text + (b'\n' + stream if stream else b'')
        mark = hashlib.sha256(body).digest()
        if mark not in self.known:
            self.known[mark] = self._write(body)
        return self.known[mark]

    def add(self, data: bytes) -> None:
        """Every page of this certificate."""
        try:
            source = _File(data)
            pages = source.pages()
        except (AttributeError, ValueError, KeyError, RecursionError):
            source = _File(_plain(data))
            pages = source.pages()
        copied: Dict[int, int] = {}
        for number in pages:
            self._page(source, source.parts(number)[0], copied)
        self.count += 1

    def _copied(self, source: _File, text: bytes, copied: Dict[int, int], above: tuple = ()) -> bytes:
        """The text with every object it refers to copied, and its number here."""
        def one(found):
            if found.group(1) is not None:               # words in brackets stay as they are
                return found.group(0)
            number = int(found.group(2))
            if number in above:
                raise ValueError('objects that name each other')
            if number not in source.at:
                return b'null'
            if number not in copied:
                own, stream = source.parts(number)
                copied[number] = self._shared(self._copied(source, own, copied, above + (number,)), stream)
            return b'%d 0 R' % copied[number]
        return _REF.sub(one, text)

    def _page(self, source: _File, page: bytes, copied: Dict[int, int]) -> None:
        box = [float(n) for n in re.findall(rb'-?[\d.]+', _entry(page, b'MediaBox'))]
        if len(box) != 4:
            raise ValueError('a page without a size')
        needs = self._copied(source, _entry(page, b'Resources') or b'<< >>', copied)
        content = _entry(page, b'Contents')
        if self.per_sheet == 1:
            self.sheets.append(self._write(
                b'<< /Type /Page /Parent %d 0 R /MediaBox [ %s ] /Resources %s /Contents %s >>' % (
                    self.tree, _numbers(*box), needs, self._copied(source, content, copied))))
            return
        text, stream = source.parts(int(content.split()[0].strip(b'[')))
        form = b'<< /Type /XObject /Subtype /Form /BBox [ %s ] /Resources %s %s' % (
            _numbers(*box), needs, self._copied(source, text, copied).split(b'<<', 1)[1])
        self._place(self._write(form + b'\n' + stream), box)

    def _place(self, form: int, box: List[float]) -> None:
        wide = box[2] - box[0] >= box[3] - box[1]
        if self.waiting and self.waiting[0][2] != wide:  # the other shape begins a sheet of its own
            self._sheet()
        self.waiting.append((form, box, wide))
        if len(self.waiting) == 2:
            self._sheet()

    def _sheet(self) -> None:
        """Two wide ones above each other on an upright A4, two upright ones side by side on a wide one."""
        wide = self.waiting[0][2]
        w, h = A4 if wide else A4[::-1]
        half = (w, h / 2) if wide else (w / 2, h)
        drawn, names = [], []
        for i, (form, box, _) in enumerate(self.waiting):
            size = (box[2] - box[0], box[3] - box[1])
            scale = min(half[0] / size[0], half[1] / size[1])
            left = (0 if wide else i * half[0]) + (half[0] - size[0] * scale) / 2 - box[0] * scale
            low = ((1 - i) * half[1] if wide else 0) + (half[1] - size[1] * scale) / 2 - box[1] * scale
            drawn.append(b'q %s cm /C%d Do Q' % (_numbers(scale, 0, 0, scale, left, low), i))
            names.append(b'/C%d %d 0 R' % (i, form))
        cuts = [(0, h / 2, 12, h / 2), (w - 12, h / 2, w, h / 2)] if wide else [
            (w / 2, 0, w / 2, 12), (w / 2, h - 12, w / 2, h)]
        drawn += [b'q 0.5 G 0.4 w'] + [b'%s m %s l S' % (_numbers(*c[:2]), _numbers(*c[2:])) for c in cuts] + [b'Q']
        content = b'\n'.join(drawn)
        stream = self._write(b'<< /Length %d >>\nstream\n%s\nendstream' % (len(content), content))
        self.sheets.append(self._write(
            b'<< /Type /Page /Parent %d 0 R /MediaBox [ 0 0 %s ] '
            b'/Resources << /XObject << %s >> >> /Contents %d 0 R >>' % (
                self.tree, _numbers(w, h), b' '.join(names), stream)))
        self.waiting = []

    def close(self) -> None:
        if self.waiting:
            self._sheet()
        self._write(b'<< /Type /Pages /Count %d /Kids [ %s ] >>' % (
            len(self.sheets), b' '.join(b'%d 0 R' % n for n in self.sheets)), self.tree)
        root = self._write(b'<< /Type /Catalog /Pages %d 0 R >>' % self.tree)
        info = self._write(b'<< /Title <%s> >>' % ('\ufeff' + self.title).encode('utf-16-be').hex().encode())
        table = self.out.tell()
        self.out.write(b'xref\n0 %d\n0000000000 65535 f \n' % (self.last + 1))
        for number in range(1, self.last + 1):
            self.out.write(b'%010d 00000 n \n' % self.where[number])
        self.out.write(b'trailer\n<< /Size %d /Root %d 0 R /Info %d 0 R >>\nstartxref\n%d\n%%%%EOF\n' % (
            self.last + 1, root, info, table))


def _numbers(*values) -> bytes:
    return b' '.join((f'{v:.4f}'.rstrip('0').rstrip('.') or '0').encode() for v in values)


def _plain(data: bytes) -> bytes:
    """A PDF from elsewhere, written again in the plain form _File reads."""
    from services_pdf_read import open_pdf
    out = io.BytesIO()
    with open_pdf(data) as doc:
        fresh = type(doc).new()
        try:
            fresh.import_pages(doc)
            fresh.save(out)
        finally:
            fresh.close()
    return out.getvalue()


def print_file(certs: List[dict], per_sheet: int = 1, title: str = 'Certificates', leave_out: bool = False):
    """(the open file, how many certificates are in it)."""
    out = tempfile.TemporaryFile()
    try:
        made = PrintFile(out, 2 if per_sheet == 2 else 1, title)
        for cert, data in files(certs, leave_out):
            try:
                made.add(data)
            except Exception as exc:
                raise PrintError(f"The file of {cert['name']}’s certificate ({cert['number']}) can’t be put in the "
                                 "print file. Correct that certificate to make a new one.") from exc
        if not made.count:
            raise PrintError('There is no certificate to print here.')
        made.close()
    except BaseException:
        out.close()
        raise
    out.seek(0)
    return out, made.count


# ── The ZIP ─────────────────────────────────────────────────────────────────

def file_name(cert: dict) -> str:
    """'Asha Rao - Certificate of Participation - SE-….pdf': the number keeps two
    people of one name apart. Signs that Windows doesn't take in a name are left out."""
    from services_certificates import TYPES
    title = TYPES.get(cert['cert_type'], {}).get('title', 'Certificate')
    safe = [' '.join(re.sub(r'[\\/:*?"<>|\x00-\x1f\u200e\u200f\u202a-\u202e]', ' ', part).split()).strip(' .')[:70]
            for part in (cert['name'], title)]
    return ' - '.join([p for p in safe if p] + [cert['number']]) + '.pdf'


def zip_file(certs: List[dict], leave_out: bool = False):
    """(the open file, how many certificates are in it)."""
    from services_certificates import TYPES, _day
    from services_export import to_csv
    out = tempfile.TemporaryFile()
    rows = []
    try:
        with zipfile.ZipFile(out, 'w', zipfile.ZIP_STORED) as archive:      # a PDF is packed already
            for cert, data in files(certs, leave_out):
                name = file_name(cert)
                archive.writestr(name, data)
                rows.append([name, cert['name'], TYPES.get(cert['cert_type'], {}).get('title', cert['cert_type']),
                             cert.get('position') or '', cert['number'], cert['data'].get('usn') or '',
                             cert['data'].get('team') or '', cert.get('email') or '',
                             _day(cert['issued_at']) if cert['issued_at'] else ''])
            if not rows:
                raise PrintError('There is no certificate to download here.')
            archive.writestr('List of certificates.csv', '\ufeff' + to_csv(rows, LIST_COLUMNS), zipfile.ZIP_DEFLATED)
    except BaseException:
        out.close()
        raise
    out.seek(0)
    return out, len(rows)
