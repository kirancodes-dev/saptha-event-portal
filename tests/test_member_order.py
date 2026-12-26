"""
tests/test_member_order.py — UPG-623: a team's members come back in the order
they were saved. PostgreSQL returns rows as they lie on disk, and the gate marks
attendance by each member's place in the list.
"""
import json
import uuid

import pytest
from sqlalchemy.orm import Session

from db_adapter import member_row_id, to_uuid
from tests.test_integration_flow import _unique

NAMES = ['Pia Lead', 'Raj Mate', 'Sam Mate', 'Tia Mate']


@pytest.fixture
def team(real_app):
    """A saved team whose member rows are then stored again in another order."""
    _, db = real_app
    from db_pg import get_engine
    from models_pg import TeamMember
    event_id = str(uuid.uuid4())
    db.collection('events').document(event_id).set({'title': _unique('Order'), 'date': '2027-01-10', 'status': 'active'})

    def save(reg_id, ids=None):
        db.collection('registrations').document(reg_id).set({
            'event_id': event_id, 'lead_name': NAMES[0], 'lead_email': f'{_unique("lead")}@test.edu', 'team_name': 'T',
            'status': 'Confirmed', 'members': [{'name': n, 'usn': f'U{i}'} for i, n in enumerate(NAMES)]})
        with Session(get_engine()) as s, s.begin():
            rows = s.query(TeamMember).filter(TeamMember.registration_id == to_uuid(reg_id)).all()
            by_name = {r.name: r.extra_json for r in rows}
            for r in rows:
                s.delete(r)
            s.flush()
            for i in reversed(range(len(NAMES))):
                s.add(TeamMember(id=(ids or (lambda n: member_row_id(reg_id, n)))(i), registration_id=to_uuid(reg_id),
                                 name=NAMES[i], extra_json=by_name[NAMES[i]]))
                s.flush()
        return reg_id

    def read(reg_id):
        """One at a time, in the event's list, and through the search by email."""
        one = db.collection('registrations').document(reg_id).get().to_dict()
        [listed] = [r.to_dict() for r in db.collection('registrations').where('event_id', '==', event_id).stream()
                    if str(r.id) in (reg_id, str(to_uuid(reg_id)))]
        [found] = [r.to_dict() for r in db.registrations_with_people(event_id, [one['lead_email']])]
        return [[m['name'] for m in d['members']] for d in (one, listed, found)]
    return db, save, read


@pytest.mark.parametrize('reg_id', [str(uuid.uuid4()), 'REG-2027-41'])
def test_members_come_back_in_the_order_they_were_saved(team, reg_id):
    _, save, read = team
    save(reg_id)
    assert read(reg_id) == [NAMES] * 3


def test_a_team_saved_before_this_keeps_its_order_too(team):
    db, save, _ = team
    reg_id = _unique('REG')
    save(reg_id, ids=lambda i: uuid.uuid5(uuid.NAMESPACE_DNS, f'{reg_id}_member_{i}'))     # how rows were numbered
    reg = db.collection('registrations').document(reg_id).get().to_dict()
    assert [m['name'] for m in reg['members']] == NAMES


def test_rows_with_other_ids_are_returned_after_the_ones_in_place(team):
    db, save, read = team
    reg_id = str(uuid.uuid4())
    save(reg_id, ids=lambda i: member_row_id(reg_id, i) if i in (0, 2) else uuid.uuid4())
    for names in read(reg_id):
        assert names[:2] == [NAMES[0], NAMES[2]] and sorted(names) == sorted(NAMES)


def test_someone_who_joins_goes_to_the_end_of_the_list(team):
    import routes_teams
    db, save, read = team
    reg_id = save(str(uuid.uuid4()))
    for name in ('Uma New', 'Vik New'):
        assert routes_teams._add_member(reg_id, {'name': name, 'email': f'{_unique("new")}@test.edu'}, 8) == 'added'
    assert read(reg_id)[0] == NAMES + ['Uma New', 'Vik New']
    # The list saved again in a new order is read in that order
    ref = db.collection('registrations').document(reg_id)
    members = ref.get().to_dict()['members']
    ref.update({'members': members[::-1]})
    assert [m['name'] for m in ref.get().to_dict()['members']] == (NAMES + ['Uma New', 'Vik New'])[::-1]
    assert json.dumps(members)            # plain data, as before
