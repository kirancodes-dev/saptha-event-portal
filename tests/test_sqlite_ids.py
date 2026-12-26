"""
tests/test_sqlite_ids.py — UPG-622: an ID that reads as a number is kept as text
on SQLite. "12345678e123…" was stored as infinity, and every later read of the
table failed.
"""
import uuid

from sqlalchemy import create_engine, text
from sqlalchemy.dialects import postgresql, sqlite
from sqlalchemy.orm import Session
from sqlalchemy.schema import CreateTable

from models_pg import Base, Event, TeamMember

NUMBER_LIKE = uuid.UUID('12345678-e123-4567-8901-234567890123')


def test_an_id_that_reads_as_a_number_is_saved_and_read_back(real_app):
    _, db = real_app
    ref = db.collection('events').document(str(NUMBER_LIKE))
    ref.set({'title': 'Number-like ID', 'date': '2027-01-10', 'status': 'draft'})
    try:
        assert ref.get().to_dict()['title'] == 'Number-like ID'
        assert str(NUMBER_LIKE) in {e.id for e in db.collection('events').stream()}
    finally:
        ref.delete()


def test_sqlite_stores_ids_as_text_and_postgresql_as_uuid():
    engine = create_engine('sqlite://')
    Base.metadata.create_all(engine, tables=[Event.__table__])
    with Session(engine) as s:
        kinds = {r[1]: r[2] for r in s.execute(text('PRAGMA table_info(events)'))}
        assert kinds['id'] == 'CHAR(32)'
    for table in (Event.__table__, TeamMember.__table__):
        assert ' UUID' in str(CreateTable(table).compile(dialect=postgresql.dialect()))
        assert ' UUID' not in str(CreateTable(table).compile(dialect=sqlite.dialect()))
