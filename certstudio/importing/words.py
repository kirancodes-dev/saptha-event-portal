"""
certstudio/importing/words.py — which words of a foreign design change for each person.

A design made elsewhere has a sample name, a date, "[Event]" or a row of dots in
their place. `offers` finds them and says what each could become; the organiser
decides (static/js/certstudio/studio.import.js).
"""
import re
from typing import List, Optional

from ..document import MERGE

MONTHS = r'(?:jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*'
DATE = re.compile(rf'^(?:date[d]?\s*[:\-]?\s*)?(?:\d{{1,2}}(?:st|nd|rd|th)?[\s,/.\-]+(?:{MONTHS}|\d{{1,2}})[\s,/.\-]+\d{{2,4}}|{MONTHS}\s+\d{{1,2}}(?:st|nd|rd|th)?,?\s+\d{{4}}|'
                  r'dd\s*[/.\-]\s*mm\s*[/.\-]\s*y{2,4}|mm\s*[/.\-]\s*dd\s*[/.\-]\s*y{2,4})$', re.I)
# What a placeholder says → the detail; the first match counts
CALLED = (
    ('number', r'(certificate|cert|serial|registration)[\s.]*(no|number|id|code)\b|^no\.?$'),
    ('usn', r'\busn\b|\b(roll|reg|register|enrol?ment|student)[\s.]*(no|number|id)\b'),
    ('team', r'\bteam\b'),
    ('event', r'\b(event|workshop|competition|course|seminar|program(me)?|webinar|conference|hackathon|contest)([\s\'’]*s)?[\s_]*(name|title)?\b'),
    ('department', r'\b(department|dept|branch)\b'),
    ('college', r'\b(college|institut(e|ion)|school|organi[sz]ation|company)\b'),
    ('university', r'\buniversity\b'),
    ('position', r'\b(position|place|rank|prize|award)\b'),
    ('topic', r'\b(topic|project|paper)\b'),
    ('venue', r'\b(venue|location)\b'),
    ('designation', r'\bdesignation\b'),
    ('hours', r'\b(hours|duration)\b'),
    ('grade', r'\b(grade|marks|score)\b'),
    ('date', r'\bdates?\b'),
    ('name', r'\b(name|recipient|participant|student|awardee|winner)\b|first\s*last'),
)
CALLED = tuple((key, re.compile(pattern, re.I)) for key, pattern in CALLED)
HOLDER = re.compile(r'\[([^\[\]\n]{2,40})\]|<<?([^<>\n]{2,40})>>?|\{\s?\{?\s*([^{}\n]{2,40}?)\s*\}?\s?\}|«([^«»\n]{2,40})»')
NAMED = re.compile(r'^(?:(?:your|the|full|recipient|participant|student|winner|person|insert|enter|add|type|write|sample|first|last)[\s\'’]*s?\s+)+'
                   r'[a-z\s\'’]*$|^(?:name(?:\s+(?:here|surname|of\s+\w+))?|(?:event|team|college|department|recipient|participant|student)\s+name(?:\s+here)?)$', re.I)
INSIDE = re.compile(r"\b(?:(?:Your|Participant|Recipient|Student|Winner|Full)(?:['’]s)?\s+(?:Full\s+)?Name|(?:Event|Workshop|Competition|Course|Team|College|"
                    r"Department|Programme|Program)(?:['’]s)?\s+(?:Name|Title)|(?:YOUR|PARTICIPANT|RECIPIENT|STUDENT|EVENT|TEAM|COLLEGE|DEPARTMENT)\s+NAME)\b(?!\s*:)")
LEADS = re.compile(r'(certif(y|ies)\s+that|(presented|awarded|given|granted)\s*(proudly\s*)?to|conferred\s+(up)?on|awarded\s+to|'
                   r'(certificate|award)\s+is[\w\s]*\bto|honou?rs)\s*:?\s*$', re.I)
GAP = re.compile(r'_{3,}|\.{5,}|…{2,}')
BEFORE = (('date', r'\b(on|dated?|held on|from)\s*:?\s*$'), ('college', r'\b(of|from|student of)\s*:?\s*$'),
          ('position', r'\b(secured|won|winning|achieved|bagged)\s*(the)?\s*$'), ('team', r'\bteam\s*$'), ('usn', r'\busn\s*:?\s*$'),
          ('event', r'\b(in|the event|at|event|participat\w+\s+in|for)\s*(the)?\s*:?\s*$'),
          ('name', r'\b(that|to|mr\W*|ms\W*|mrs\W*|dr\W*|shri|smt|kum\w*)\s*$'))
BEFORE = tuple((key, re.compile(pattern, re.I)) for key, pattern in BEFORE)
MOST = 60


def detail(words: str) -> Optional[str]:
    """The detail these words name: 'Participant name' → 'name'."""
    for key, pattern in CALLED:
        if pattern.search(words):
            return key
    return None


def holders(text: str) -> str:
    """The text with [Name], <<Event>>, "Event Name" and ____ as details."""
    def named(found):
        if found.group(1) and '{{' in found.group(1):        # "[on {{date}}]": our own way to say "only if there is a date"
            return found.group(0)
        words = next(g for g in found.groups() if g)
        key = words if words in MERGE else detail(words)
        return '{{%s}}' % key if key else found.group(0)
    text = HOLDER.sub(named, text)
    text = INSIDE.sub(lambda found: '{{%s}}' % detail(found.group(0)), text)
    out, at, used = '', 0, set(re.findall(r'{{(\w+)}}', text))
    for gap in GAP.finditer(text):
        out += text[at:gap.start()]
        key = next((k for k, pattern in BEFORE if k not in used and pattern.search(out.replace('**', ''))), None)
        out += '{{%s}}' % key if key else gap.group(0)
        used.add(key)
        at = gap.end()
    return out + text[at:]


def plain(item: dict) -> str:
    return re.sub(r'\s+', ' ', item['text'].replace('**', '')).strip()


def offers(doc: dict) -> List[dict]:
    """[{'id', 'text', 'to': the text with its details, or '', 'sure'}, …] from top to bottom. What is
    `sure` is taken unless the organiser says otherwise."""
    texts = [i for i in doc['items'] if i['t'] == 'text' and not i.get('hide') and i['text'].strip()]
    texts.sort(key=lambda i: (round((i['y'] + i['h'] / 2) / 6), i['x']))
    given = set(re.findall(r'{{(\w+)}}', ' '.join(i['text'] for i in texts)))
    out, biggest = [], max((i['size'] for i in texts), default=0)
    # A place that says it is for the name counts more than a line that comes after "presented to"
    said = any(re.fullmatch(r'\W*', re.sub(r'{{name}}', '', holders(i['text']))) or (NAMED.match(plain(i)) and detail(plain(i)) == 'name')
               for i in texts if holders(i['text']).count('{{name}}') or len(plain(i)) <= 48)

    def offer(item, to='', sure=False):
        given.update(re.findall(r'{{(\w+)}}', to))
        out.append({'id': item['id'], 'text': re.sub(r'\*\*', '', item['text'])[:300], 'to': to, 'sure': bool(to and sure)})

    awaited = False                                          # did the line before say "presented to"?
    for item in texts:
        flat = plain(item)
        new = holders(item['text'])
        key = None
        if new != item['text']:
            offer(item, new, True)
        elif len(flat) <= 48 and DATE.match(flat):
            offer(item, '' if 'date' in given else '{{date}}', True)
        elif len(flat) <= 48 and NAMED.match(flat) and (key := detail(flat)) and key not in given:
            offer(item, '{{%s}}' % key, True)
        elif awaited and not said and 'name' not in given and 3 <= len(flat) <= 40 and re.fullmatch(r"[^\d,;:!?@•▪–]+", flat) and item['size'] >= 0.3 * biggest:
            offer(item, '{{name}}', True)
        elif re.fullmatch(r'certificate\s+(of|for)\s+\w+(\s+\w+)?', flat, re.I) and 'title' not in given:
            offer(item, '{{title}}')
        elif re.fullmatch(r'certificate', flat, re.I) and 'title' not in given:
            offer(item, '{{title_first}}')
        elif re.fullmatch(r'(of|for)\s+(participation|appreciation|achievement|completion|excellence|merit|recognition|attendance)', flat, re.I):
            offer(item, '{{title_rest}}')
        else:
            offer(item)
        awaited = bool(LEADS.search(flat)) or (awaited and not flat.strip('_.… '))
    if 'name' not in given:
        for row, item in zip(out, texts):
            if re.fullmatch(r'name', row['text'].strip(), re.I):
                row.update(to='{{name}}', sure=True)
                break
    return out[:MOST]


assert all(key in MERGE for key, _p in CALLED + BEFORE)
