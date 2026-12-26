"""
services_dictation.py — a judge's spoken marks (UPG-694).

"Innovation 8, demo 17, remarks good work" becomes a mark for each criterion,
within that criterion's own maximum, and the remarks. `ask_for()` is the
request to Gemini and `fit()` keeps only the marks that fit, whoever read them;
`read()` is the simple reading, used without a Gemini key.
"""
import re

_UNITS = {w: n for n, w in enumerate(
    'zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen '
    'seventeen eighteen nineteen'.split())}
_TENS = {w: 10 * n for n, w in enumerate('twenty thirty forty fifty sixty seventy eighty ninety hundred'.split(), 2)}
_WORDS = {**_UNITS, **_TENS}
_WORD = '(?:' + '|'.join(_WORDS) + ')'
_NUMBER = (rf'(?:(?P<digits>\d+(?:\.\d+)?)|(?P<words>\b{_WORD}(?:[\s-]+{_WORD})*(?:\s+point\s+{_WORD})?\b(?!\s+of\b)))'
           r'(?P<half>\s*½|\s+1/2\b|\s+and\s+a\s+half\b)?'
           r'(?:\s*(?:points?|marks?)\b)?(?:\s*(?:out\s+of|/)\s*\d+)?')
_REMARKS = re.compile(r'\b(?:remarks?|comments?)\b\s*(?:(?:is|are|was)\b)?[\s:,.-]*(.*)', re.I | re.S)
_NEXT_TO = r'\W*(?:(?:scores?|marks?|points?|is|was|gets?|got|has|at|an?|of)\b\W*)*'   # "innovation score is" eight
_BEFORE = r'\W*(?:(for|to|on|in|at)\b)?\W*(?:the\b\W*)?'                               # 8 "for the" demo


def _name_pattern(name: str) -> str:
    """A criterion as it is said: "Impact & cost" is heard as "impact and cost"."""
    parts = ['(?:and|&)' if p == '&' else re.escape(p) for p in re.findall(r'\w+|&', name)]
    return r'\b' + r'\W*'.join(parts) + r'\b' if parts else ''


def _value(match):
    """The number said, or None when it can't be told for certain."""
    if match['digits']:
        value = float(match['digits'])
    else:
        said, _, tenth = re.sub(r'[\s-]+', ' ', match['words'].lower()).partition(' point ')
        run = [_WORDS[w] for w in said.split()]
        if len(run) == 2 and 20 <= run[0] <= 90 and 1 <= run[1] <= 9:
            run = [sum(run)]
        if len(run) != 1 or (tenth and _WORDS.get(tenth, 10) > 9):
            return None
        value = run[0] + (_WORDS[tenth] / 10 if tenth else 0)
    value += 0.5 if match['half'] else 0
    return int(value) if value == int(value) else value


def _said(text: str, criteria: list) -> dict:
    """{criterion name: the number said for it}: after its name ("demo 17") or
    before it ("17 for the demo"), whichever way the sentence goes."""
    names = sorted(((c['name'], _name_pattern(c['name'])) for c in criteria), key=lambda n: -len(n[1]))
    names = [(name, pattern) for name, pattern in names if pattern]
    if not names:
        return {}
    either = re.compile('|'.join(f'(?P<n{i}>{p})' for i, (_, p) in enumerate(names)) + '|' + _NUMBER, re.I)
    items = []   # (name or None, number, start, end)
    for m in either.finditer(text):
        name = next((names[i][0] for i in range(len(names)) if m[f'n{i}']), None)
        if name is None and m['words']:   # "one of the best" is no mark: a word counts only beside a name
            after = items and items[-1][0] and re.fullmatch(_NEXT_TO, text[items[-1][3]:m.start()], re.I)
            before = re.match(_BEFORE + '(?:' + '|'.join(p for _, p in names) + ')', text[m.end():], re.I)
            if not (after or before):
                continue
        items.append((name, None if name else _value(m), m.start(), m.end()))
    named_first, number_first, sure = {}, {}, False
    for left, right in zip(items, items[1:]):
        if left[0] and right[0] is None:
            named_first[left[0]] = (right[1], right[2])
        elif left[0] is None and right[0]:
            between = re.fullmatch(_BEFORE, text[left[3]:right[2]], re.I)
            if between:
                number_first[right[0]] = (left[1], left[2])
                sure = sure or (between[1] or '').lower() in ('for', 'to')
    first, second = named_first, number_first
    if (len(number_first), sure) > (len(named_first), False):
        first, second = second, first
    found = dict(first)
    for name, number in second.items():
        if name not in found and number[1] not in [at for _, at in found.values()]:
            found[name] = number
    return {name: value for name, (value, _) in found.items() if value is not None}


def read(transcript: str, criteria: list) -> dict:
    """{'scores', 'remarks'} as said, without any help."""
    spoken = _REMARKS.search(transcript)
    scores = _said(transcript[:spoken.start()] if spoken else transcript, criteria) or _said(transcript, criteria)
    remarks = spoken[1].strip() if spoken else ('' if scores else transcript)
    return {'scores': scores, 'remarks': remarks}


def ask_for(transcript: str, criteria: list) -> str:
    """The request to Gemini: each criterion with its own maximum."""
    wanted = ', '.join(f"{c['name']} (out of {c['max_score']})" for c in criteria)
    shape = ',\n'.join(f'    "{c["name"]}": <number from 0 to {c["max_score"]}, or null if no mark was said>' for c in criteria)
    return (f"You are a speech-to-score parser for an event judging panel. Extract the marks and the remarks "
            f"from this transcript: '{transcript}'.\n"
            f"The criteria are: {wanted}.\nNever change or scale a number that was said.\n"
            f"Return ONLY a JSON object with this exact structure (no markdown fences, no prose):\n"
            f'{{\n  "scores": {{\n{shape}\n  }},\n  "remarks": "<string: extracted remarks/comments>"\n}}\n')


def fit(result: dict, criteria: list) -> dict:
    """{'scores', 'remarks', 'message'}: only the marks a criterion can have;
    the message says what was left out and what to do next."""
    given = result.get('scores') if isinstance(result.get('scores'), dict) else {}
    given = {str(k).strip().lower(): v for k, v in given.items()}
    scores, over, missed = {}, [], []
    for c in criteria:
        value = given.get(c['name'].lower())
        try:
            value = float(value)
        except (TypeError, ValueError):
            value = None
        if value is None or value != value:
            missed.append(c['name'])
        elif not 0 <= value <= c['max_score']:
            over.append(f"{c['name']} is out of {c['max_score']}, so {value:g} wasn't filled in.")
        else:
            scores[c['name']] = int(value) if value == int(value) else value
    if not scores and not over:
        message = f"No marks heard. Say each criterion and its mark, like “{criteria[0]['name']} {criteria[0]['max_score']}”."
    else:
        message = ' '.join(over + ([f"No mark heard for {', '.join(missed)}."] if missed else [])
                           + ['Check the marks, then save.'])
    return {'scores': scores, 'remarks': str(result.get('remarks') or '').strip(), 'message': message}
