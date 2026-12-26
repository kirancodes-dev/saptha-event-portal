"""
atomic_docs.py — documents that several people may change at the same moment.

`db.collection(...).update()` reads a document and then writes it: of two
changes at once, one is lost. Here a change names the state it began from,
and the database puts it in only while that is still the latest. Every
document starts with its number: {"rev": 3, ...}.

They are kept in the portal's own document table, past the cache in front of
it, so nobody works from an old copy. Used by the certificate studio (UPG-802)
and for what happens to a certificate after it was issued (UPG-821).
"""
import json
from typing import Dict, Iterable, Optional

AT_ONCE = 400           # documents asked for in one statement


def packed(doc: dict) -> str:
    if next(iter(doc), None) != 'rev':
        raise ValueError("A document changed in one statement starts with its number, 'rev'.")
    return json.dumps(doc, ensure_ascii=False, separators=(',', ':'), sort_keys=False)


def _run(statement: str, values: dict, many: Optional[list] = None):
    from sqlalchemy import bindparam, text
    from db_adapter import _ensure_native_table
    from db_pg import get_session
    said = text(statement)
    if many is not None:
        said, values = said.bindparams(bindparam('ids', expanding=True)), dict(values, ids=many)
    with get_session(primary=True) as s:
        _ensure_native_table(s)
        done = s.execute(said, values)
        return done.fetchall() if done.returns_rows else done.rowcount


def read(collection: str, doc_id: str) -> Optional[dict]:
    return read_many(collection, [doc_id]).get(doc_id)


def read_many(collection: str, ids: Iterable[str]) -> Dict[str, dict]:
    ids, found = list(ids), {}
    for i in range(0, len(ids), AT_ONCE):
        rows = _run("SELECT doc_id, data_json FROM native_document_store WHERE collection_name = :c AND doc_id IN :ids",
                    {'c': collection}, ids[i:i + AT_ONCE])
        found.update({doc_id: json.loads(data) for doc_id, data in rows})
    return found


def every(collection: str) -> Dict[str, dict]:
    """All documents of a small collection."""
    rows = _run("SELECT doc_id, data_json FROM native_document_store WHERE collection_name = :c", {'c': collection})
    return {doc_id: json.loads(data) for doc_id, data in rows}


def start(collection: str, doc_id: str, doc: dict) -> None:
    """Put in a new document; sqlalchemy's IntegrityError when there is one already."""
    _run("INSERT INTO native_document_store (collection_name, doc_id, data_json, updated_at) "
         "VALUES (:c, :i, :d, CURRENT_TIMESTAMP)", {'c': collection, 'i': doc_id, 'd': packed(doc)})


def swap(collection: str, doc_id: str, rev: int, doc: dict) -> bool:
    """Put `doc` in the place of the state numbered `rev`; False when that isn't the latest any more."""
    mark = '{"rev":%d,' % rev
    return _run("UPDATE native_document_store SET data_json = :d, updated_at = CURRENT_TIMESTAMP "
                "WHERE collection_name = :c AND doc_id = :i AND substr(data_json, 1, :n) = :m",
                {'c': collection, 'i': doc_id, 'd': packed(doc), 'n': len(mark), 'm': mark}) == 1


def drop(collection: str, doc_id: str, rev: Optional[int] = None) -> bool:
    """Take the document away; with `rev` only while that is its latest state."""
    mark = '' if rev is None else '{"rev":%d,' % rev
    return _run("DELETE FROM native_document_store WHERE collection_name = :c AND doc_id = :i AND substr(data_json, 1, :n) = :m",
                {'c': collection, 'i': doc_id, 'n': len(mark), 'm': mark}) == 1
