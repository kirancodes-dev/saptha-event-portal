"""
tests/test_answers_encrypted.py — UPG-534 on the real database layer: health
notes, emergency contacts and dates of birth in form answers are stored
encrypted (the raw row shows only ciphertext) and read back as written, so
every screen and export works unchanged. Other answers stay as they were.
"""
import json

from tests.test_spoc_waitlist import host  # noqa: F401  (fixture)


def test_sensitive_answers_are_ciphertext_at_rest_and_plain_when_read(host):  # noqa: F811
    db = host['db']
    event_id = host['event'](title='Medical Camp Cup')
    reg_id, lead, _ = host['register'](event_id, team_name='Health Squad')
    db.collection('registrations').document(reg_id).update({'form_answers': {
        'allergies_medical_notes': 'Peanut allergy', 'emergency_contact_number': '9000012345',
        'date_of_birth': '2005-04-01', 'college': 'SNPSU'}})

    answers = db.collection('registrations').document(reg_id).get().to_dict()['form_answers']
    assert answers == {'allergies_medical_notes': 'Peanut allergy', 'emergency_contact_number': '9000012345',
                       'date_of_birth': '2005-04-01', 'college': 'SNPSU'}

    from db_pg import get_session
    from models_pg import Registration
    import db_adapter
    with get_session() as session:
        record = session.query(Registration).filter_by(id=db_adapter.to_uuid(reg_id)).first()
        raw = record.extra_json or ''
    stored = json.loads(raw)['form_answers']
    for key in ('allergies_medical_notes', 'emergency_contact_number', 'date_of_birth'):
        assert stored[key].startswith('enc:v1:'), key
    assert 'Peanut' not in raw and '9000012345' not in raw and '2005-04-01' not in raw
    assert stored['college'] == 'SNPSU'

    # Streamed queries read them plain too (exports, lists)
    [streamed] = [d.to_dict() for d in db.collection('registrations').where('event_id', '==', event_id).stream()
                  if d.id == reg_id]
    assert streamed['form_answers']['allergies_medical_notes'] == 'Peanut allergy'
