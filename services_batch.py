"""
services_batch.py — read a page's records together, not one by one (UPG-619).

A dashboard that asks the database again for every event gets slower with every
event added, and on the live site each question is a trip over the network.
These helpers ask once for the whole list:

  documents(db, 'events', ids)          {id: data} of the ones that exist
  by_field(db, 'tickets', 'registration_id', ids)   {id: [(doc id, data)]}
  member_registrations(db, email)       [(id, data)] of the teams somebody is in but doesn't lead
  remembering(db, 'role_assignments')   the same database, but a question about
                                        that collection is asked only once

On a store that isn't the SQL one (a test's stand-in) they read one at a time,
so the answers are the same everywhere.
"""

CHUNK = 500   # ids in one question


def _is_sql(db) -> bool:
    from db_adapter import SQLFirestoreAdapter
    # Routes hold a stand-in that passes attributes on: its bound method's owner is the store
    return isinstance(getattr(getattr(db, 'document', None), '__self__', None), SQLFirestoreAdapter)


def _wanted(ids) -> list:
    return list(dict.fromkeys(str(i) for i in ids if i))


def _key(collection: str, value, field='id') -> str:
    """How the database writes this id: old ids like 'demo-hunt' are stored as a UUID."""
    from db_adapter import PURE_FIRESTORE_COLLECTIONS, COLLECTION_MAP, FIELD_MAP, to_uuid
    model = COLLECTION_MAP.get(collection)
    if model is None or collection in PURE_FIRESTORE_COLLECTIONS:
        return str(value)
    column = getattr(model, FIELD_MAP.get(field, field), None)
    if 'UUID' in type(getattr(column, 'type', None)).__name__:
        return str(to_uuid(value))
    return str(value)


def documents(db, collection: str, ids) -> dict:
    """{id: data} for each of these documents that exists, under the id it was asked by."""
    ids = _wanted(ids)
    if not _is_sql(db):
        docs = ((i, db.collection(collection).document(i).get()) for i in ids)
        return {i: doc.to_dict() or {} for i, doc in docs if doc.exists}
    found = {}
    for start in range(0, len(ids), CHUNK):
        for doc in db.collection(collection).where('id', 'in', ids[start:start + CHUNK]).stream():
            found[str(doc.id)] = doc.to_dict() or {}
    keys = {i: _key(collection, i) for i in ids}
    return {i: found[k] for i, k in keys.items() if k in found}


def by_field(db, collection: str, field: str, values) -> dict:
    """{value: [(doc id, data), …]} for every value asked, [] where there are none."""
    values = _wanted(values)
    if not _is_sql(db):
        return {v: [(d.id, d.to_dict() or {}) for d in db.collection(collection).where(field, '==', v).stream()]
                for v in values}
    found = {}
    for start in range(0, len(values), CHUNK):
        for doc in db.collection(collection).where(field, 'in', values[start:start + CHUNK]).stream():
            data = doc.to_dict() or {}
            found.setdefault(_key(collection, data.get(field), field), []).append((doc.id, data))
    return {v: found.get(_key(collection, v, field), []) for v in values}


class _RememberedCollection:
    def __init__(self, real, name, seen):
        self._real, self._name, self._seen = real, name, seen

    def where(self, field=None, op=None, value=None, **more):
        if more or not isinstance(value, str):
            return self._real.where(field, op, value, **more)
        return _RememberedQuery(self._real, (self._name, field, op, value), self._seen)

    def __getattr__(self, name):
        return getattr(self._real, name)


class _RememberedQuery:
    def __init__(self, real, question, seen):
        self._real, self._question, self._seen = real, question, seen

    def _query(self):
        return self._real.where(*self._question[1:])

    def stream(self):
        if self._question not in self._seen:
            self._seen[self._question] = list(self._query().stream())
        return iter(self._seen[self._question])

    def __getattr__(self, name):   # a longer question goes to the database as it is
        return getattr(self._query(), name)


class _Remembering:
    def __init__(self, db, names):
        self._db, self._names, self._seen = db, names, {}

    def collection(self, name):
        real = self._db.collection(name)
        return _RememberedCollection(real, name, self._seen) if name in self._names else real

    def __getattr__(self, name):
        return getattr(self._db, name)


def remembering(db, *names):
    """The same database for one loop on one page. Asking `can()` about 200
    events reads the person's role assignments once, not 200 times. Make a new
    one for each request and use it only to read."""
    return _Remembering(db, names)


def member_registrations(db, email) -> list:
    """(id, data) for each registration this person is listed on as a team member
    but doesn't lead (UPG-227). On the SQL layer the member rows are looked up by
    email; before, a page read every registration of every event (UPG-228)."""
    email = str(email or '').strip().lower()
    if not email:
        return []
    if _is_sql(db):
        from sqlalchemy import func
        from sqlalchemy.orm import Session

        from db_pg import get_engine
        from models_pg import TeamMember
        with Session(get_engine()) as s:
            ids = {str(row[0]) for row in s.query(TeamMember.registration_id)
                   .filter(func.lower(func.trim(TeamMember.email)) == email).distinct()}
        docs = list(documents(db, 'registrations', sorted(ids)).items())   # one read for all of them (UPG-825)
    else:
        try:
            docs = [(d.id, d.to_dict() or {}) for d in db.collection('registrations').stream() if getattr(d, 'exists', True)]
        except Exception:
            docs = []

    def mine(m):
        return isinstance(m, dict) and str(m.get('email') or '').strip().lower() == email
    return [(reg_id, data) for reg_id, data in docs
            if str(data.get('lead_email') or '').strip().lower() != email      # the lead's own, found by lead_email
            and any(mine(m) for m in data.get('members') or [])]
