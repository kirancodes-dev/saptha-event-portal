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


def test_a_waiting_list_entry_keeps_them_encrypted_too(host):  # noqa: F811
    """UPG-855: the entry holds the whole registration one level deeper."""
    from sqlalchemy import text

    from db_pg import get_session
    db, event_id = host['db'], host['event'](title='Full Camp')
    answers = {'allergies_medical_notes': 'Cashew allergy', 'date_of_birth': '2004-05-06', 'college': 'SNPSU'}
    db.collection('waitlists').document('WL-ENC-1').set({
        'event_id': event_id, 'email': 'w@test.edu', 'name': 'W', 'status': 'waiting',
        'reg_data': {'lead_name': 'W', 'form_answers': answers}})
    with get_session() as session:
        raw = session.execute(text("SELECT data_json FROM native_document_store WHERE doc_id = 'WL-ENC-1'")).scalar()
    raw = raw if isinstance(raw, str) else json.dumps(raw)
    assert 'Cashew' not in raw and '2004-05-06' not in raw and 'enc:v1:' in raw and 'SNPSU' in raw
    # read back as written, alone and in a list, so a promoted person's answers arrive
    assert db.collection('waitlists').document('WL-ENC-1').get().to_dict()['reg_data']['form_answers'] == answers
    [listed] = [d.to_dict() for d in db.collection('waitlists').where('event_id', '==', event_id).stream()]
    assert listed['reg_data']['form_answers'] == answers
