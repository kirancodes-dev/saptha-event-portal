"""
services_team_page.py — a team's own tournament page (UPG-344)

What /tournament/<event_id>/team shows the lead and the members of one entry:
its next match, all its matches with how each went, its place in the table, its
players' points where the sport has them, and its place and the person's own
certificate once the results are out. Every number is the one the public
fixtures page or the player profile shows; nothing is worked out a second way.
"""
import services_players
import services_sports as sports


def entry_for(db, event_id: str, email: str, tournament: dict = None) -> tuple:
    """(registration id, registration) of the entry this person leads or is a
    member of (by email, or by USN when entered without one), or (None, None).
    Only an entry taking part counts; one in the fixtures comes first."""
    from services_event_types import id_variants
    from services_own_entry import is_in, usn_of
    from services_registration_state import taking_part
    if not str(email or '').strip():
        return None, None
    usn, playing = usn_of(db, email), sports.names(tournament or {})
    mine = []
    for variant in id_variants(event_id):
        for doc in db.collection('registrations').where('event_id', '==', variant).stream():
            reg = doc.to_dict() or {}
            if taking_part(reg) and is_in(reg, email, usn):
                mine.append((doc.id, reg))
    return min(mine, key=lambda entry: entry[0] not in playing) if mine else (None, None)


def matches_of(tournament: dict, team_id: str) -> list:
    """The team's matches in the fixtures' order; a bye isn't a match."""
    return [m for m in tournament.get('matches') or []
            if team_id in (m.get('home'), m.get('away')) and m.get('status') != 'bye']


def next_match(tournament: dict, team_id: str, live=()) -> 'dict | None':
    """The match being played now, else the earliest one still to play: by date
    and time once they are set, else in the fixtures' order. A postponed match
    waits behind the others."""
    def when(m):
        return (m['id'] not in live and m.get('status') != 'live', bool(m.get('postponed')),
                m.get('date') or '9999', m.get('time') or '99:99')
    waiting = [m for m in matches_of(tournament, team_id) if m.get('status') != 'played']
    return min(waiting, key=when) if waiting else None


def finished(tournament: dict, team_id: str) -> bool:
    """No match left for this team, and none can come: a league is played out,
    or the knockout is drawn and the team isn't waiting in it."""
    if next_match(tournament, team_id) or not tournament.get('matches'):
        return False
    return tournament.get('format') == 'league' or any(
        sports.knockout_match(tournament, m) for m in tournament['matches'])


def table_of(tournament: dict, team_id: str) -> 'dict | None':
    """The league, pool or group table the team is in: {'name', 'rows',
    'place' (0 before the first result), 'row', 'through'}; None in a knockout."""
    fmt = tournament.get('format')
    if fmt not in ('league', 'league_knockout', 'groups'):
        return None
    if fmt == 'groups':
        tables, word, through = sports.group_tables(tournament), 'Group ', tournament.get('advance') or 2
    else:
        tables, word = sports.pool_tables(tournament), 'Pool '
        through = 2 if tables and fmt == 'league_knockout' else 0
    for letter, rows in tables or [('', sports.standings(tournament))]:
        for place, row in enumerate(rows, start=1):
            if row['id'] == team_id:
                begun = any(r['played'] for r in rows)
                return {'name': f'{word}{letter}' if letter else '', 'rows': rows, 'place': place if begun else 0,
                        'row': row, 'through': through}
    return None


def certificates(event_id: str, email: str) -> list:
    """This person's own valid certificates for the event: a certificate opens
    only for the person it names, so nobody else's are listed."""
    import services_certificates as certs
    from services_event_types import id_variants
    ids = set(id_variants(event_id))
    return [dict(c, title=certs.TYPES.get(c.get('cert_type'), {}).get('title', 'Certificate'))
            for c in certs.for_person([email]) if str(c.get('event_id')) in ids and c.get('status') == 'valid']


def view(db, event: dict, reg_id: str, live_ids=()) -> dict:
    """What the page shows of the team's tournament."""
    import services_live_match
    t = event.get('tournament') or {}
    kabaddi, cricket = sports.is_kabaddi(t), sports.rules_of(t).get('scoring') == 'cricket'
    rows = []
    for m in matches_of(t, reg_id):
        doc = services_live_match.get(db, event['id'], m['id']) if m['id'] in live_ids else None
        word, score = services_players.result_for(m, reg_id, doc)
        if word == 'Tied' and not (kabaddi or cricket):
            word = 'Drawn'
        rows.append({'m': m, 'word': word, 'score': score,
                     'opponent': m.get('away') if m.get('home') == reg_id else m.get('home')})
    upcoming = next_match(t, reg_id, live_ids)
    return {'rows': rows, 'next': next((r for r in rows if upcoming and r['m']['id'] == upcoming['id']), None),
            'finished': finished(t, reg_id), 'table': table_of(t, reg_id),
            'in_fixtures': reg_id in sports.names(t), 'withdrawn': reg_id in sports.withdrawn(t),
            'kabaddi': kabaddi}
