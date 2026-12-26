"""
tests/test_coordinator_card_on_a_phone.py — UPG-719: an event's card on the
coordinator's page listed up to fourteen buttons, more than a phone's screen per
event. The ones opened most stay on the card; the rest are behind one "More"
button on a phone and all shown on a wider screen.
"""
import re

from tests.test_running_statuses import run  # noqa: F401  (fixture: a SPOC's event with one event coordinator)


def _card(client, event_id):
    page = client.get('/coordinator/dashboard?q=Running').get_data(as_text=True)
    card = page[page.index(f'data-event-card="{event_id}"'):]
    card = card[:card.index('MODALS FOR THIS EVENT')]
    more = card[card.index(f'id="more-{event_id}"'):]
    return card[:card.index(f'id="more-{event_id}"')], more[:more.index('</div></div>')], card


def test_what_is_opened_most_stays_on_the_card_and_the_rest_is_behind_more(run):  # noqa: F811
    run['put']('registration_open')
    for client in (run['client'], run['coord']()):
        always, more, card = _card(client, run['id'])
        for link in (f'/coordinator/registrations/{run["id"]}', f'/coordinator/runsheet/{run["id"]}',
                     f'#broadcastModal{run["id"]}'):
            assert link in always and card.count(link) == 1, link
        for link in (f'/ticket/badges/{run["id"]}.pdf', f'/interact/{run["id"]}/host', f'#allocateModal{run["id"]}',
                     f'/coordinator/trigger_reminders/{run["id"]}', f'/coordinator/export_registrations/{run["id"]}'):
            assert link in more and card.count(link) == 1, link
    always, more, card = _card(run['client'], run['id'])
    assert f'#editModal{run["id"]}' in more and f'#staffModal{run["id"]}' in more
    after = card[card.index('</div></div>', card.index(f'id="more-{run["id"]}"')):]       # ending the event is never hidden
    assert f'#publishModal{run["id"]}' in after


def test_more_is_a_labelled_button_on_phones_only_and_wider_screens_show_everything(run):  # noqa: F811
    run['put']('registration_open')
    card = _card(run['client'], run['id'])[2]
    button = re.search(r'<button[^>]*data-more-tools[^>]*>(.*?)</button>', card, re.S)
    assert 'd-md-none' in button[0] and 'aria-expanded="false"' in button[0]
    assert f'data-bs-target="#more-{run["id"]}"' in button[0] and f'aria-controls="more-{run["id"]}"' in button[0]
    assert 'More' in button[1]
    assert re.search(rf'<div class="collapse d-md-block" id="more-{run["id"]}">', card)
