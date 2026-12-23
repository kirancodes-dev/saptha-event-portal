"""
tests/test_certificates_after_a_correction.py — UPG-360: a place taken back by a
corrected result and given again is certified again (the next version of the same
number), and a revoked certificate can be restored from the certificates page.
A certificate an organiser revoked by hand never comes back by itself.
UPG-750: when a final or a chess result is corrected after the certificates are
out, the page names the ones that no longer match and one button puts them right.
"""
import services_certificates as certs
import services_signatories
from tests.test_athletics_chess import meet_event  # noqa: F401  (fixture)
from tests.test_certificate_changes import _audit, _flash, issued  # noqa: F401  (fixture)
from tests.test_certificate_delivery import _signature, mail  # noqa: F401
from tests.test_marks_and_totals import _text
from tests.test_sport_places import _meet, _now, _put, chess_event  # noqa: F401
from tests.test_sports_tournament import _play, _t, cup  # noqa: F401


# ── UPG-360 ─────────────────────────────────────────────────────────────────

def _score(d, event_id, match, home, away):
    d['owner'].post(f"/tournament/{event_id}/match/{match['id']}/result",
                    data={'home_score': str(home), 'away_score': str(away)})
    return d['owner'].post(f'/tournament/{event_id}/publish', follow_redirects=True).get_data(as_text=True)


def _places(event_id):
    return {(c['reg_id'], c['cert_type']): c for c in certs.for_event(event_id) if c['cert_type'] in certs.POSITION_TYPES}


def _final(d):
    event_id, _ = d['event'](['Ants', 'Bees'])
    services_signatories.add(d['db'], event_id, name='Dr. A. Kumar', title='Principal', image=_signature(), actor='test')
    d['owner'].post(f'/tournament/{event_id}/generate', data={'format': 'knockout'})
    final = _t(d, event_id)['matches'][0]
    _play(d['owner'], event_id, final, 30, 20)
    d['owner'].post(f'/tournament/{event_id}/publish')
    return event_id, final


def test_a_team_corrected_back_to_first_has_a_valid_winners_certificate_again(cup, mail):  # noqa: F811
    d = cup
    event_id, final = _final(d)
    home, away = final['home'], final['away']
    first = _places(event_id)
    assert {k: c['status'] for k, c in first.items()} == {(home, 'winner'): 'valid', (away, 'runner_up'): 'valid'}
    number = first[(home, 'winner')]['number']

    _score(d, event_id, final, 20, 30)                      # the score was the other way round
    assert {k: c['status'] for k, c in _places(event_id).items()} == {
        (home, 'winner'): 'revoked', (away, 'runner_up'): 'revoked',
        (away, 'winner'): 'valid', (home, 'runner_up'): 'valid'}
    visitor = d['app'].test_client()
    assert 'Revoked certificate' in visitor.get(f'/verify/{number}').get_data(as_text=True)

    mail.clear()
    _score(d, event_id, final, 30, 20)                      # and it was right the first time
    now = _places(event_id)
    assert {k: c['status'] for k, c in now.items()} == {
        (home, 'winner'): 'valid', (away, 'runner_up'): 'valid',
        (away, 'winner'): 'revoked', (home, 'runner_up'): 'revoked'}
    winner = now[(home, 'winner')]
    assert (winner['number'], winner['version']) == (number, 2) and winner['pdf_key'] and winner['pdf_sha256']
    assert 'Valid certificate' in visitor.get(f'/verify/{number}').get_data(as_text=True)
    assert _audit(d['db'], 'CERT_ISSUED', f'{number} version 2')
    assert d['db'].collection('registrations').document(home).get().to_dict()['certificate_type'] == 'winner'
    assert certs.by_number(number, 1)['status'] == 'superseded'


def test_a_certificate_revoked_by_hand_is_not_issued_again_by_a_run(cup, mail):  # noqa: F811
    d = cup
    event_id, final = _final(d)
    number = _places(event_id)[(final['home'], 'winner')]['number']
    d['owner'].post(f'/certificates/events/{event_id}/revoke', data={'number': number, 'reason': 'Played under a false name'})
    d['owner'].post(f'/certificates/events/{event_id}/issue')
    cert = certs.by_number(number)
    assert (cert['status'], cert['version']) == ('revoked', 1)
    assert not _audit(d['db'], 'CERT_ISSUED', f'{number} version 2')


def test_the_organiser_restores_a_revoked_certificate_from_the_page(issued):  # noqa: F811
    d, eid = issued, issued['event_id']
    number = d['cert']['number']
    action = f'action="/certificates/events/{eid}/restore"'
    assert action not in d['owner'].get(f'/certificates/events/{eid}').get_data(as_text=True)
    d['owner'].post(f'/certificates/events/{eid}/restore', data={'number': number})
    assert "isn't revoked" in _flash(d['owner'])

    d['owner'].post(f'/certificates/events/{eid}/revoke', data={'number': number, 'reason': 'Wrong person'})
    page = d['owner'].get(f'/certificates/events/{eid}').get_data(as_text=True)
    assert action in page and 'Wrong person' in page
    for who in ('student', 'stranger', 'other'):
        assert d[who].post(f'/certificates/events/{eid}/restore', data={'number': number}).status_code == 403
    d['visitor'].post(f'/certificates/events/{eid}/restore', data={'number': number})
    assert certs.by_number(number)['status'] == 'revoked'

    d['owner'].post(f'/certificates/events/{eid}/restore', data={'number': number})
    assert 'is valid again' in _flash(d['owner'])
    cert = certs.by_number(number)
    assert (cert['status'], cert['version'], cert['revoked_at'], cert['revoked_reason']) == ('valid', 1, None, None)
    assert cert['pdf_sha256'] == d['cert']['pdf_sha256']                # the file they already have
    assert 'Valid certificate' in d['visitor'].get(f'/verify/{number}').get_data(as_text=True)
    assert d['student'].get(f'/certificates/c/{number}/pdf').status_code == 200
    [entry] = _audit(d['db'], 'CERT_RESTORED', number)
    assert 'Wrong person' in entry['details']


def test_a_place_the_results_no_longer_give_is_not_restored(cup, mail):  # noqa: F811
    d = cup
    event_id, final = _final(d)
    number = _places(event_id)[(final['home'], 'winner')]['number']
    _score(d, event_id, final, 20, 30)
    page = d['owner'].get(f'/certificates/events/{event_id}').get_data(as_text=True)
    assert f'value="{number}"' not in page and number in page and 'Revoked' in page
    told = d['owner'].post(f'/certificates/events/{event_id}/restore', data={'number': number},
                           follow_redirects=True).get_data(as_text=True)
    assert 'give' in told and 'this place now' in told
    assert certs.by_number(number)['status'] == 'revoked'


# ── UPG-750 ─────────────────────────────────────────────────────────────────

NOTICE = 'data-certs-out-of-date'


def _can_issue(d):
    services_signatories.add(d['db'], d['event_id'], name='Dr. A. Kumar', title='Principal', image=_signature(), actor='test')
    _put(d, status='completed')


def _by_name(event_id, *kinds):
    return {c['name']: c for c in certs.for_event(event_id) if c['cert_type'] in kinds}


def test_a_corrected_chess_result_puts_the_certificates_right_with_one_button(chess_event, mail):  # noqa: F811
    d, eid = chess_event, chess_event['event_id']
    _can_issue(d)
    d['owner'].post(f'/spoc/publish_results/{eid}')
    before = _by_name(eid, *certs.POSITION_TYPES)
    assert {n: c['cert_type'] for n, c in before.items()} == {
        'Athlete 0': 'winner', 'Athlete 1': 'runner_up', 'Athlete 2': 'position'}
    for page in (f'/chess/{eid}', f'/certificates/events/{eid}'):
        assert NOTICE not in d['owner'].get(page).get_data(as_text=True)

    # 3 beat 4 on the last board to be third; it was the other way round
    third, fourth = d['ids'][2], d['ids'][3]
    rnd, game = next((r['no'], g) for r in _now(d)['chess']['rounds'] for g in r['pairings']
                     if {g['white'], g.get('black')} == {third, fourth})
    d['owner'].post(f'/chess/{eid}/result', data={'round': str(rnd), 'fix_board': str(game['board']),
                                                  'fix_result': '1-0' if game['white'] == fourth else '0-1'})
    page = d['owner'].get(f'/chess/{eid}')
    assert NOTICE in page.get_data(as_text=True)
    assert '1 certificate no longer matches the results. Athlete 2: Third place on the certificate, no place in the results' in _text(page)
    assert NOTICE not in d['coord'].get(f'/chess/{eid}').get_data(as_text=True)         # may enter results, not issue
    for who in ('coord', 'other'):
        assert d[who].post(f'/certificates/events/{eid}/match_results').status_code == 403
    assert _by_name(eid, 'position')['Athlete 2']['status'] == 'valid'

    told = _text(d['owner'].post(f'/certificates/events/{eid}/match_results', follow_redirects=True))
    assert '1 certificate taken back, 1 issued for the corrected results.' in told
    after = _by_name(eid, *certs.POSITION_TYPES)
    assert after['Athlete 2']['status'] == 'revoked' and after['Athlete 2']['revoked_reason'] in certs.RESULT_CORRECTED
    assert (after['Athlete 3']['cert_type'], after['Athlete 3']['status']) == ('position', 'valid')
    for name in ('Athlete 0', 'Athlete 1'):                                            # nobody else's changes
        assert after[name] == before[name]
    assert NOTICE not in d['owner'].get(f'/chess/{eid}').get_data(as_text=True)
    assert 'matches the results already' in _text(
        d['owner'].post(f'/certificates/events/{eid}/match_results', follow_redirects=True))


def test_a_corrected_final_renames_the_medals_on_the_certificates(meet_event, mail):  # noqa: F811
    d, eid = meet_event, meet_event['event_id']
    meet = _meet(d)                    # long jump: 0, 1, 2 · shot put: 1, 0, 5
    _put(d, athletics=meet)
    _can_issue(d)
    ids = [e['id'] for e in meet['disciplines'][0]['rounds'][0]['heats'][0]['entries']]
    assert certs.award(d['db'], eid, certs.registered_people(d['db'], eid)[6]['person_key'], 'merit',
                       'for the fairest play at', 'test')                       # another award: not a medal
    d['owner'].post(f'/athletics/{eid}/certificates')
    before = _by_name(eid, 'merit')
    assert before['Athlete 2']['data']['phrase'] == 'for winning bronze in Long jump at'
    assert NOTICE not in d['owner'].get(f'/athletics/{eid}').get_data(as_text=True)

    # Athlete 3 jumped further than Athlete 2, and further than Athlete 1
    marks = {ids[0]: '9.00', ids[1]: '8.90', ids[2]: '8.80', ids[3]: '8.95'}
    disc = meet['disciplines'][0]['id']
    d['owner'].post(f'/athletics/{eid}/{disc}/0/1/marks', data=dict(
        {'athlete': ids}, **{f'mark_{x}': m for x, m in marks.items()}))
    page = _text(d['owner'].get(f'/athletics/{eid}'))
    assert '2 certificates no longer match the results.' in page
    assert ('Athlete 1: gold in Shot put and silver in Long jump on the certificate, '
            'gold in Shot put and bronze in Long jump in the results') in page
    assert 'Athlete 2: bronze in Long jump on the certificate, no place in the results' in page

    mail.clear()
    d['owner'].post(f'/certificates/events/{eid}/match_results')
    after = _by_name(eid, 'merit')
    assert after['Athlete 2']['status'] == 'revoked'
    assert after['Athlete 3']['data']['phrase'] == 'for winning silver in Long jump at'
    changed = after['Athlete 1']
    assert (changed['number'], changed['version'], changed['status']) == (before['Athlete 1']['number'], 2, 'valid')
    assert changed['data']['phrase'] == 'for winning gold in Shot put and bronze in Long jump at'
    same = set(before) - {'Athlete 1', 'Athlete 2'}
    assert {n: after[n] for n in same} == {n: before[n] for n in same} and len(same) == 3    # 0, 5 and the fair player
    assert len(mail) == 2                                                       # the two with a new certificate

    # Corrected back: Athlete 2's own certificate is valid again
    d['owner'].post(f'/athletics/{eid}/{disc}/0/1/marks', data=dict(
        {'athlete': ids}, **{f'mark_{x}': m for x, m in dict(marks, **{ids[3]: '8.00'}).items()}))
    d['owner'].post(f'/certificates/events/{eid}/match_results')
    again = _by_name(eid, 'merit')
    assert (again['Athlete 2']['number'], again['Athlete 2']['status']) == (before['Athlete 2']['number'], 'valid')
    assert again['Athlete 3']['status'] == 'revoked'


def test_nothing_is_taken_back_while_the_right_ones_cannot_be_issued(chess_event, mail):  # noqa: F811
    d, eid = chess_event, chess_event['event_id']
    _can_issue(d)
    d['owner'].post(f'/spoc/publish_results/{eid}')
    c = _now(d)['chess']
    for r in c['rounds']:
        for g in r['pairings']:
            g['result'] = {'1-0': '0-1', '0-1': '1-0'}.get(g['result'], g['result'])
    _put(d, chess=c, cert_signatories=[])
    told = _text(d['owner'].post(f'/certificates/events/{eid}/match_results', follow_redirects=True))
    assert 'signatory' in told and 'no longer match the results' in told
    assert {c['status'] for c in certs.for_event(eid)} == {'valid'}


def test_a_judged_events_changed_places_are_named_too(chess_event, mail):  # noqa: F811
    d, eid = chess_event, chess_event['event_id']
    d['db'].collection('events').document(eid).update({'chess': {}, 'event_type': 'technical'})
    regs = d['db'].collection('registrations')

    def marks(*totals):
        for rid, total in zip(d['ids'], totals):
            regs.document(rid).update({'scores': {'j@test.edu': {'total': total, 'raw_total': total}}})

    marks(9, 8, 7, 6)
    _can_issue(d)
    d['owner'].post(f'/spoc/publish_results/{eid}')
    assert _by_name(eid, 'position')['Athlete 2']['status'] == 'valid'
    marks(9, 8, 7, 7.5)
    page = _text(d['owner'].get(f'/certificates/events/{eid}'))
    assert 'Athlete 2: Third place on the certificate, no place in the results' in page
    d['owner'].post(f'/certificates/events/{eid}/match_results')
    assert _by_name(eid, 'position')['Athlete 3']['status'] == 'valid'
    assert _by_name(eid, 'position')['Athlete 2']['status'] == 'revoked'


# ── UPG-757, UPG-758: awards given by hand ──────────────────────────────────

def test_an_award_given_by_mistake_is_revoked_and_restored_from_the_page(meet_event, mail):  # noqa: F811
    d, eid = meet_event, meet_event['event_id']
    _can_issue(d)
    person = certs.registered_people(d['db'], eid)[0]['person_key']
    d['owner'].post(f'/certificates/events/{eid}/award', data={'person': person, 'kind': 'merit', 'note': 'for fair play at'})
    [cert] = [c for c in certs.for_event(eid) if c['cert_type'] == 'merit']
    page = d['owner'].get(f'/certificates/events/{eid}').get_data(as_text=True)
    assert f'id="revoke-{cert["number"]}"' in page
    d['owner'].post(f'/certificates/events/{eid}/revoke', data={'number': cert['number'], 'reason': 'Wrong athlete'})
    page = d['owner'].get(f'/certificates/events/{eid}').get_data(as_text=True)
    assert f'id="revoke-{cert["number"]}"' not in page and 'Wrong athlete' in page and 'Revoked' in page
    assert f'action="/certificates/events/{eid}/restore"' in page


def test_an_athlete_with_another_award_still_gets_the_medal_certificate(meet_event, mail):  # noqa: F811
    d, eid = meet_event, meet_event['event_id']
    _put(d, athletics=_meet(d))
    _can_issue(d)
    winner = next(p for p in certs.registered_people(d['db'], eid) if p['name'] == 'Athlete 0')
    assert certs.award(d['db'], eid, winner['person_key'], 'merit', 'for the fairest play at', 'test')
    for _ in range(2):                                    # pressed twice: still one of each
        d['owner'].post(f'/athletics/{eid}/certificates')
        assert sorted(c['data']['phrase'] for c in certs.for_event(eid)
                      if c['cert_type'] == 'merit' and c['name'] == 'Athlete 0') == [
            'for the fairest play at', 'for winning gold in Long jump and silver in Shot put at']
