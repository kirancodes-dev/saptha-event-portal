"""
services_certificate_lists.py — reading a list of people for certificates from
pasted text, CSV or Excel (UPG-805).

`read` turns whatever an organiser has into a plain table of texts and guesses
what each column is, from its heading (in many spellings) or, without headings,
from what stands in it. `people` turns the table into one dict per person, with
the columns as the organiser matched them. Nothing here is saved, and nothing
in a cell is ever run: a formula is only its text. What is wrong with a person
is said by services_certificate_people.check.
"""
import csv
import datetime
import io
import re
import unicodedata
import zipfile
from typing import Any, Dict, List, Optional

MAX_ROWS = 2000
MAX_BYTES = 2 * 1024 * 1024
MAX_COLUMNS = 40
MAX_CELL = 500
MAX_UNPACKED = 80 * 1024 * 1024        # an Excel file is a zip: what it may unpack to

# What a column can be: key → (label, longest text). The order is the order on the page.
FIELDS = {
    'name': ('Name', 120), 'email': ('Email', 254), 'usn': ('USN or roll number', 40),
    'cert_type': ('Certificate', 80), 'position': ('Place', 20), 'college': ('College', 160), 'team': ('Team', 100),
    'designation': ('Designation', 120), 'role': ('Role', 80), 'hours': ('Hours', 20), 'points': ('Points', 20),
    'topic': ('Paper, project or topic', 200), 'grade': ('Grade or marks', 60), 'course': ('Course or semester', 120),
    'note': ('Note', 300), 'phrase': ('Own wording', 200),
}
JOINED = {'name': ' '}                 # two columns for one detail: "First name" and "Last name"

# A heading's words → the detail, the first that fits. '' is a column nobody needs.
_HEADINGS = [(re.compile(pattern), field) for pattern, field in (
    (r'\be ?mails?\b|\bg?mail( id)?\b|ಇಮೇಲ್|ई ?मेल', 'email'),
    (r'\b(phone|mobile|whats ?app|contact|address|gender|sex|signature|sign|date|dob|time|timestamp|city|state|country|'
     r'photo|fee|paid|payment|amount)\b|^(s|sl|sr|serial|si)( ?no| ?number)?$|^(no|nos|number|id)$|'
     r"\b(father|mother|parent|guardian|hod|principal|user) ?s?\b|^participant type$", ''),
    (r'\busn\b|\bsrn\b|\bprn\b|\broll\b|\benrol|\bhall ticket\b|\b(reg|regd|registration|register|registered|admission|'
     r'student|university|college) ?(no|nos|number|id)\b|\buniversity seat\b|^reg$', 'usn'),
    (r'^(team|group|squad|club|batch)( ?(name|no|number|id))?$|\bname of (the )?(team|group|club|squad)\b', 'team'),
    (r'\b(paper|project|poster|presentation|talk|session|topic|theme|thesis|idea|abstract)\b', 'topic'),
    (r'^certificate (no|number|id|link)$', ''),
    (r'\bcertificates?\b|\btype\b|\bcategory\b|\bkind\b|\baward(ed)?\b|\bprizes?\b', 'cert_type'),
    (r'\b(college|institut\w*|university|school|organi[sz]ation|company|affiliation)\b|ಕಾಲೇಜು', 'college'),
    (r'\b(designation|occupation|job title|post)\b', 'designation'),
    (r'\b(role|duty|responsibility)\b', 'role'),
    (r'^(place|position|rank|standing|result|prize|medal)( (won|secured|obtained))?$', 'position'),
    (r'\b(hours?|hrs|duration)\b', 'hours'),
    (r'\b(points?|credits?)\b', 'points'),
    (r'\b(grade|marks?|score|percentage|cgpa|sgpa)\b', 'grade'),
    (r'\b(course|semester|sem|class|branch|dept|department|programme|program|section|year|degree|stream)\b', 'course'),
    (r'\b(phrase|wording|citation)\b', 'phrase'),
    (r'\b(notes?|remarks?|comments?)\b', 'note'),
    (r'\b(names?|naam|hesaru|surname|participants?|students?|candidates?|attendees?|delegates?|members?)\b|ಹೆಸರು|नाम',
     'name'),
)]
_PART_OF_NAME = re.compile(r'\b(first|middle|last|given|family)\b|\bsurname\b')
_EMAIL = re.compile(r'[^\s<>@,;"\'()]+@[^\s<>@,;"\'()]+\.[^\s<>@,;"\'()]+')
_USN = re.compile(r'^(?=.*[A-Za-z])(?=.*\d.*\d)[A-Za-z0-9/\-]{5,20}$')
_NUMBERING = re.compile(r'^\s*(?:\(?\d{1,4}[.):]|\d{1,4}\s*-(?=\s)|[•▪●*–-](?=\s))\s*')
_INVISIBLE = re.compile('[\u0000-\u0008\u000b-\u001f\u007f\u200b\u200e\u200f\u202a-\u202e\u2060\u2066-\u2069\ufeff]')


class ListError(ValueError):
    """The list can't be read; the message says what to do."""


def tidy(value: Any, limit: int = MAX_CELL) -> str:
    """A cell as one line of text. The joiners that Kannada and Hindi need stay."""
    text = unicodedata.normalize('NFC', str(value if value is not None else ''))
    formula = re.fullmatch(r'\s*="(.*)"\s*', text, re.S)      # how some programs keep the zeros of "0012"
    text = formula.group(1) if formula else text
    text = _INVISIBLE.sub('', re.sub(r'[\t\r\n\u000b\u000c\u0085\u2028\u2029]', ' ', text))
    return ' '.join(text.split())[:limit].strip()


def _plain(heading: str) -> str:
    """A heading's words, small and without signs: 'E-Mail ID*' → 'e mail id'."""
    text = re.sub(r"[_\-/.:*#()\[\]&'’,]+", ' ', heading.lower())
    return ' '.join(text.split())


def field_of(heading: str) -> str:
    """The detail a heading stands for, or ''."""
    words = _plain(heading)
    if not words or len(words) > 60:
        return ''
    return next((field for pattern, field in _HEADINGS if pattern.search(words)), '')


# ── Files and text into a table ─────────────────────────────────────────────

def read(data: bytes = b'', filename: str = '', text: str = '', sheet: str = '') -> dict:
    """The list as a table: {'headings', 'match', 'rows', 'lines', 'sheets', 'sheet', 'notes'}.
    `match` has a detail (a key of FIELDS) or '' for each column; `lines` the
    line of the file each row stands on."""
    sheets: List[str] = []
    if data:
        if len(data) > MAX_BYTES:
            raise ListError("This file is larger than 2 MB. Save only the sheet with the names as a new file, without "
                            "pictures, and choose that.")
        if data[:4] == b'PK\x03\x04':
            sheets, sheet, table = _excel(data, sheet)
        else:
            _refuse_other_files(data, filename)
            table = _table(_decoded(data))
    else:
        if len(text.encode('utf-8', 'replace')) > MAX_BYTES:
            raise ListError("This is too much text at once. Paste at most 2,000 people at a time.")
        table = _table(text)
    return dict(_understood(table), sheets=sheets, sheet=sheet)


def _refuse_other_files(data: bytes, filename: str) -> None:
    name = filename.lower()
    if data[:8] == b'\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1':
        raise ListError("This is an older Excel file (.xls). Open it in Excel, choose Save as, and pick Excel workbook "
                        "(.xlsx) or CSV.")
    if data[:5] == b'%PDF-' or name.endswith(('.pdf', '.doc', '.docx', '.png', '.jpg', '.jpeg')):
        raise ListError("Names can't be read from this kind of file. Choose an Excel (.xlsx) or CSV file, or copy the "
                        "names and paste them.")
    if b'\x00' in data[:4000] and data[:2] not in (b'\xff\xfe', b'\xfe\xff'):
        raise ListError("This file isn't a list. Choose an Excel (.xlsx) or CSV file, or paste the names.")


def _decoded(data: bytes) -> str:
    if data[:2] in (b'\xff\xfe', b'\xfe\xff'):
        return data.decode('utf-16', 'replace')
    try:
        return data.decode('utf-8-sig')
    except UnicodeDecodeError:
        return data.decode('cp1252', 'replace')        # how Excel on Windows saves a plain CSV


def _table(text: str) -> List[List[str]]:
    """Rows of cells from CSV, from cells copied out of a spreadsheet, or from
    plain lines; an empty line is an empty row, so that lines keep their number."""
    text = text.lstrip('\ufeff').replace('\r\n', '\n').replace('\r', '\n')
    first, _, rest = text.partition('\n')
    said = re.fullmatch(r'\s*"?sep=(.)"?\s*', first, re.I)
    if said:                                           # Excel's own hint in the first line
        return [[]] + _cells(rest, said.group(1))
    lines = [line for line in text.split('\n') if line.strip()]
    if not lines:
        return []
    if sum('\t' in line for line in lines) * 2 >= len(lines):
        return _cells(text, '\t')
    if len(lines) == 1 and not re.search(r'\d', lines[0]) and '@' not in lines[0]:
        names = [tidy(n) for n in re.split(r'[,;|]', lines[0]) if n.strip()]
        if not any(field_of(n) for n in names):        # "Asha Rao, Kiran B, Meera S" in one line
            return [[n] for n in names]
    if len(lines) == 1 and len(_EMAIL.findall(lines[0])) > 1:
        return [_name_and_email(n) for n in re.split(r'[,;|]', lines[0]) if n.strip()]   # copied from an email's "To"
    best, table = 0.0, None
    for sign in ',;|':
        cells = _cells(text, sign)
        widths = [len(row) for row in cells if any(row)]
        usual = max(set(widths), key=widths.count)
        share = widths.count(usual) / len(widths) if usual > 1 else 0
        if share > best:
            best, table = share, cells
    if table is not None and best >= 0.5:
        return table
    return [_name_and_email(line) for line in text.split('\n')]


def _cells(text: str, sign: str) -> List[List[str]]:
    def parsed(**how):
        lines = csv.reader(io.StringIO(text, newline=''), delimiter=sign, skipinitialspace=sign != '\t', **how)
        return [row[:MAX_COLUMNS] for row in lines]
    try:
        rows = parsed()
        swallowed = any(cell.count('\n') > 3 or ('\n' in cell and '@' in cell) for row in rows for cell in row)
        if swallowed:                                  # one stray quote took the lines after it into its cell
            rows = [[cell.strip('"') for cell in row] for row in parsed(quoting=csv.QUOTE_NONE)]
    except csv.Error:
        raise ListError("This file can't be read as a list. Save it as Excel (.xlsx) or CSV and choose it again.")
    return [[tidy(cell) for cell in row] for row in rows]


def _name_and_email(line: str) -> List[str]:
    """'1. Asha Rao <asha@example.com>' → ['Asha Rao', 'asha@example.com']."""
    line = _NUMBERING.sub('', tidy(line, 2 * MAX_CELL))
    found = _EMAIL.search(line)
    if not found:
        return [line]
    return [tidy((line[:found.start()] + ' ' + line[found.end():]).strip(' <>()"\',;:-–')), found.group(0)]


def _excel(data: bytes, sheet: str) -> tuple:
    from openpyxl import load_workbook
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            if sum(i.file_size for i in z.infolist()) > MAX_UNPACKED:
                raise ListError("This Excel file is too large inside. Copy the names into a new, empty file and choose "
                                "that.")
            if 'xl/workbook.xml' not in z.namelist():
                raise ListError("This isn't an Excel file with a list. Save it as Excel (.xlsx) or CSV and choose it "
                                "again.")
        book = load_workbook(io.BytesIO(data), read_only=True, data_only=True)      # values, never formulas
        try:
            names = [ws.title for ws in book.worksheets]
            tables: Dict[str, list] = {}
            for name in [sheet] if sheet in names else names:
                tables[name] = _sheet(book[name])
                if any(any(row) for row in tables[name]):
                    return names, name, tables[name]
            return names, sheet if sheet in names else (names or [''])[0], []
        finally:
            book.close()
    except ListError:
        raise
    except Exception:
        raise ListError("This Excel file can't be opened. If it has a password, remove it; then save it again as .xlsx "
                        "or CSV.")


def _sheet(ws) -> List[List[str]]:
    ws.reset_dimensions()                              # some programs write a wrong size
    rows, empty = [], 0
    for row in ws.iter_rows(max_col=MAX_COLUMNS, values_only=True):
        cells = [_cell(v) for v in row]
        empty = 0 if any(cells) else empty + 1
        if empty > 200 or len(rows) > MAX_ROWS * 2:    # a sheet formatted down to its last line
            break
        rows.append(cells)
    return rows


def _cell(value) -> str:
    """An Excel cell as it reads: 12.0 is '12', a long roll number keeps all its digits."""
    if isinstance(value, bool):
        return 'Yes' if value else 'No'
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    if isinstance(value, datetime.datetime) and value.time() == datetime.time():
        value = value.date()
    if isinstance(value, datetime.date) and not isinstance(value, datetime.datetime):
        return f'{value.day} {value:%B %Y}'
    return tidy(value)


# ── What the columns are ────────────────────────────────────────────────────

def _understood(table: List[List[str]]) -> dict:
    lines = [(n, row) for n, row in enumerate(table, 1) if any(row)]
    if not lines:
        raise ListError("There is nothing in this list. Paste the names, one on each line, or choose a file with them.")
    width = max(n for _n, row in lines for n, cell in enumerate(row, 1) if cell)      # Excel gives empty cells too
    head = _heading_row(lines, width)
    notes = []
    if head is None:
        headings, rows = [''] * width, lines
        if width > 1:
            notes.append("No headings were found, so the first line counts as a person. If it has headings, leave it "
                         "out.")
    else:
        headings, rows = _wide(lines[head][1], width), lines[head + 1:]
        if head:
            title = ' '.join(c for c in lines[0][1] if c)[:80]
            notes.append(f"The first {head} lines stand above the headings and are left out." if head > 1
                         else f"“{title}” stands above the headings and is left out.")
    if not rows:
        raise ListError("This list has headings but no names under them.")
    if len(rows) > MAX_ROWS:
        raise ListError(f"This list has more than {MAX_ROWS:,} rows. At most {MAX_ROWS:,} people go in at once: split "
                        "it into parts and add them one after the other.")
    body = [_wide(row, width) for _n, row in rows]
    kept = [i for i in range(width) if headings[i] or any(row[i] for row in body)]
    headings, body = [headings[i] for i in kept], [[row[i] for i in kept] for row in body]
    match = _by_heading(headings) if head is not None else _by_content(body)
    return {'headings': headings, 'match': match, 'rows': body, 'lines': [n for n, _row in rows], 'notes': notes}


def _wide(row: List[str], width: int) -> List[str]:
    return row[:width] + [''] * (width - len(row))


def _heading_row(lines: list, width: int) -> Optional[int]:
    """Which of the first lines has the headings: it names a name, an email or a
    roll number, and stands no address itself."""
    for n, (_line, row) in enumerate(lines[:12]):
        filled = [c for c in row if c]
        if any('@' in c for c in filled):
            return None
        found = [field_of(c) for c in filled]
        if {'name', 'email', 'usn'} & set(found) and (len(filled) > 1 or width == 1):
            return n
    return None


def _by_heading(headings: List[str]) -> List[str]:
    """Each column's detail. A detail is taken once, but the parts of a name."""
    out: List[str] = []
    for heading in headings:
        field = field_of(heading)
        if field in out and not (field == 'name' and _PART_OF_NAME.search(_plain(heading))):
            field = ''
        out.append(field)
    if 'name' not in out:                              # "Team leader" has the name when nothing else does
        for n, heading in enumerate(headings):
            if not out[n] and re.search(r'\b(leader|captain|presenter|author|faculty|speaker)\b', _plain(heading)):
                out[n] = 'name'
                break
    return out


def _by_content(rows: List[List[str]]) -> List[str]:
    """Without headings: the column of addresses, of roll numbers, of certificates, then the names."""
    from services_certificate_people import kind_of
    width = len(rows[0])
    out = [''] * width

    def share(i, test):
        cells = [row[i] for row in rows if row[i]]
        return sum(bool(test(c)) for c in cells) / len(cells) if cells else 0

    def pick(field, test, least):
        best = max((i for i in range(width) if not out[i]), key=lambda i: share(i, test), default=None)
        if best is not None and share(best, test) >= least:
            out[best] = field
    pick('email', _EMAIL.fullmatch, 0.5)
    pick('usn', _USN.match, 0.6)
    if width > 1:
        pick('cert_type', lambda c: not c.isdigit() and kind_of(c)[0], 0.8)
    names = [i for i in range(width) if not out[i]
             and share(i, lambda c: sum(ch.isalpha() for ch in c) * 2 > len(c) and not re.search(r'\d', c)) >= 0.6]
    if names:
        out[names[0]] = 'name'
    return out


# ── The table as people ─────────────────────────────────────────────────────

def people(rows: List[List[str]], match: List[str], lines: Optional[List[int]] = None) -> List[dict]:
    """One dict per row, with the columns as matched: {'line', 'name', 'email', …}."""
    out = []
    for n, row in enumerate(rows[:MAX_ROWS]):
        person: Dict[str, Any] = {'line': lines[n] if lines and n < len(lines) else n + 1}
        for field, cell in zip(match, row):
            if field in FIELDS and cell:
                before = person.get(field)
                person[field] = f"{before}{JOINED.get(field, ', ')}{cell}" if before else cell
        for field in FIELDS:
            person[field] = tidy(person.get(field, ''), FIELDS[field][1])
        out.append(person)
    return out
