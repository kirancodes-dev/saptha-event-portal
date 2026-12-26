"""
services_criteria.py — UPG-311: an event's judging criteria as a line of text,
and back, without losing what each one is out of.

The coordinator's and the admin's edit forms show the criteria as names with
commas between. The event keeps more than the names: each one's marks, weight
and description. Saving the form keeps those for every name still there.
"""
import json

DEFAULT = 'Overall Score'


def stored(raw) -> list:
    """The criteria as a list: a list as it is, an older event's JSON or
    comma-separated text taken apart."""
    if isinstance(raw, str):
        try:
            raw = json.loads(raw)
        except ValueError:
            raw = [c.strip() for c in raw.split(',') if c.strip()]
    if isinstance(raw, dict):
        raw = [raw]
    return list(raw) if isinstance(raw, (list, tuple)) else []


def name_of(entry) -> str:
    if isinstance(entry, dict):
        entry = entry.get('name') or entry.get('criterion') or ''
    return str(entry or '').strip()


def names_text(raw) -> str:
    """The names for the form's box: "Innovation, Impact"."""
    return ', '.join(n for n in (name_of(c) for c in stored(raw)) if n)


def from_text(text, raw) -> list:
    """The criteria the form's text asks for. A name the event has already keeps
    its marks, weight and description, in the text's order; a new name is
    added; a name that has a comma in it isn't cut in two."""
    known = [(name_of(c), c) for c in stored(raw) if name_of(c)]
    known.sort(key=lambda pair: -len(pair[0]))
    rest, out = str(text or '').strip(), []
    while rest:
        rest = rest.lstrip(', \t\r\n')
        if not rest:
            break
        for name, entry in known:
            tail = rest[len(name):].lstrip()
            if rest[:len(name)].lower() == name.lower() and (not tail or tail[0] == ','):
                out.append(entry)
                rest = tail
                break
        else:
            first, _, rest = rest.partition(',')
            out.append(first.strip())
    return out or [DEFAULT]
