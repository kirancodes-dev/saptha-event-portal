"""
services_match_notices.py — teams are told about their matches (UPG-345).

Every change to a tournament is saved by services_sports.change, which asks
news() what the save made new for a team and, once it is saved, send() to tell
it: the fixtures are out (each team in them), a match got a time or moved (its
two teams), a result is in (its two teams), a place in the playoffs (the teams
that qualified). A notice in the portal and a browser push for the lead and
each member, linking the team's own page (UPG-344); never an email.

What the teams have been told is kept with the tournament as `told`, under the
same lock, so nothing is told twice: a save that changes nothing, or a result
taken back and entered again, is no news; one entered differently is a
correction.

    'told': {'fixtures': [team id, …], 'when': {match id: when, where and who},
             'results': {match id: the result}, 'playoffs': [team id, …]}
"""
import uuid

import services_sports as sports


def _facts(t: dict) -> dict:
    """What there is to tell about the tournament as it stands."""
    matches = t.get('matches') or []
    out = {'fixtures': [x['id'] for x in t.get('teams') or []] if matches else [], 'when': {}, 'results': {},
           'playoffs': []}
    for m in matches:
        if not m.get('home') or not m.get('away'):
            continue
        if m.get('status') == 'scheduled' and (m.get('postponed') or m.get('date') or m.get('time')):
            out['when'][m['id']] = 'postponed' if m.get('postponed') else '|'.join(
                str(m.get(k) or '') for k in ('date', 'time', 'venue', 'home', 'away'))
        elif m.get('status') == 'played' and not m.get('called_off'):
            tb = m.get('tiebreak') or {}
            out['results'][m['id']] = '|'.join(str(x) for x in (
                m['home'], m['away'], m.get('winner') or '', m.get('home_score'), m.get('away_score'), 'walkover' if m.get('walkover') else '',
                tb.get('decided') or '', tb.get('home'), tb.get('away'),
                ' '.join(f"{s.get('home')}-{s.get('away')}" for s in m.get('sets') or [])))
    if t.get('format') != 'knockout':
        out['playoffs'] = list(dict.fromkeys(
            m[side] for m in matches if sports.knockout_match(t, m) for side in ('home', 'away') if m.get(side)))
    return out


def news(event: dict, before: dict, after: dict) -> tuple:
    """(what the teams have been told after this save, [{'team', 'kind', 'title', 'body'}, …])."""
    from services_event_tools import unticked
    told = after.get('told')
    if told is None:                             # made before UPG-345: its teams know what there was
        told = _facts(before)
    told = {'fixtures': [], 'when': {}, 'results': {}, 'playoffs': [], **told}
    if unticked(event, 'fixtures') or str(event.get('status') or '').lower() in ('draft', 'cancelled'):
        return told, []                          # no page to open, or no event: told when there is
    now, names, title = _facts(after), sports.names(after), event.get('title') or 'your event'
    # A match not waiting to be played keeps what was told of its time: taking its result back is no news
    waiting = [m for m in after.get('matches') or [] if m.get('status') == 'scheduled' and m.get('home') and m.get('away')]
    now['when'] = {**{k: v for k, v in told['when'].items() if k not in {m['id'] for m in waiting}}, **now['when']}
    gone, come = set(sports.names(before)) - set(names), set(names) - set(sports.names(before))
    if len(gone) == len(come) == 1:              # one team took another's place, results and all: nothing is corrected
        told['results'] = {k: v.replace(*gone, *come) for k, v in told['results'].items()}
    out = sports.withdrawn(after)
    notices = []

    def tell(team, kind, head, body):
        if team in names and team not in out:
            notices.append({'team': team, 'kind': kind, 'title': head, 'body': body})

    first_time = [x for x in now['fixtures'] if x not in told['fixtures']]
    again = bool(before.get('matches')) and not told['fixtures']
    for team in first_time:
        tell(team, 'fixtures', f"{'New fixtures' if again else 'Fixtures are out'}: {title}",
             f"See who {names.get(team)} will play and when.")

    moved = {}                                   # the matches with a new time, by team
    for m in waiting:
        if now['when'].get(m['id'], '') != told['when'].get(m['id'], ''):
            for team in (m['home'], m['away']):
                if team not in first_time:
                    moved.setdefault(team, []).append(m)
    for team, matches in moved.items():
        tell(team, 'when', *_when_words(team, matches, told['when'], names, title))

    for m in after.get('matches') or []:
        was, result = told['results'].get(m['id'], ''), now['results'].get(m['id'])
        if result and result != was:
            corrected = was.startswith(f"{m['home']}|{m['away']}|")        # not a match other teams played before
            for team in (m['home'], m['away']):
                if team not in first_time:
                    tell(team, 'result', f"{'Corrected result' if corrected else 'Result'}: {_versus(m, names)}",
                         sports.result_text(m, names, sports.is_kabaddi(after), after.get('rules')))

    stage = ('final' if after.get('triangular') else 'knockout' if after.get('format') == 'groups' else 'playoffs')
    for team in now['playoffs']:
        if team not in told['playoffs'] and team not in first_time:
            tell(team, 'playoffs', f"Through to the {stage}: {title}", f"{names.get(team)} qualified. See who comes next.")
    if now['playoffs']:
        for team in told['playoffs']:
            if team not in now['playoffs']:
                tell(team, 'playoffs', f"{stage.capitalize()} changed: {title}",
                     f"After a correction, {names.get(team)} didn't qualify.")
    return {'fixtures': now['fixtures'], 'when': now['when'], 'results': {**told['results'], **now['results']},
            'playoffs': now['playoffs'] or told['playoffs']}, notices


def _versus(m: dict, names: dict) -> str:
    return f"{names.get(m['home'], '')} v {names.get(m['away'], '')}"


def _place(m: dict) -> str:
    """'Tue 5 Jan · 10:00 AM · Court 1'"""
    return ' · '.join(x for x in (sports.when(m), str(m.get('venue') or '')) if x)


def _when_words(team, matches, told, names, title) -> tuple:
    """(title, body) of one notice for all of a team's matches whose time changed in this save."""
    changed = any(told.get(m['id']) for m in matches)
    timed = sorted((m for m in matches if not m.get('postponed') and (m.get('date') or m.get('time'))),
                   key=lambda m: (m.get('date') or '9999', m.get('time') or '99:99'))
    wait = "The organisers will give a new time."
    if len(matches) == 1:
        m = matches[0]
        if told.get(m['id']) == 'postponed':
            return f"Match back on: {_versus(m, names)}", _place(m) or "The organisers will give its time."
        if not timed:
            return f"Match postponed: {_versus(m, names)}", wait
        return (f"{'Match changed' if changed else 'Match time'}: {_versus(m, names)}",
                f"{'Now ' if changed else ''}{_place(m)}")
    if not timed:
        return f"Matches postponed: {title}", wait
    m = timed[0]
    other = names.get(m['away'] if m['home'] == team else m['home'], '')
    return (f"{'New match times' if changed else 'Match times'}: {title}",
            f"{names.get(team)}: {len(matches)} matches. First: {_place(m)}, v {other}.")


def send(db, event: dict, notices: list) -> int:
    """Tell the lead and every member of each notice's team, in the portal and by
    push, unless they turned it off. Returns how many portal notices went."""
    from routes_notifications_v2 import create_bulk_notifications
    from services_automation import NotificationAutomationEngine
    from services_push import configured
    from services_recipients import registration_people
    from services_registration_state import taking_part
    link, people, count, pushes = f"/tournament/{event['id']}/team", {}, 0, []
    for n in notices:
        if n['team'] not in people:
            reg = db.collection('registrations').document(n['team']).get().to_dict() or {}
            people[n['team']] = [e for e, _n, _p in registration_people(reg, everyone=True)] if taking_part(reg) else []
        kind = 'score_published' if n['kind'] == 'result' else 'announcement'
        emails = [e for e in people[n['team']] if kind == 'announcement'
                  or NotificationAutomationEngine.check_user_preferences(db, e, 'in_app', kind)]
        if not emails:
            continue
        create_bulk_notifications(db, emails=emails, notif_type=kind, title=n['title'], message=n['body'], link=link)
        count += len(emails)
        pushes.append([emails, n['title'], n['body'], kind])
    if pushes and configured():
        from tasks.notification_tasks import push_match_notices
        push_match_notices.delay(uuid.uuid4().hex, link, pushes)
    return count
