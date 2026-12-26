"""
move_data.py — the moved portal's files and stored addresses (UPG-771).

Run by `sudo saptha move-in` in the portal's own container, after the old
database has been restored and before anyone uses it:

  python deploy/aws/move_data.py <unpacked package folder>

1. Every file goes to the new bucket. A file is public only if the database
   shows it by its public address (profile pictures, team logos); certificates,
   signatures and everything else stay private.
2. The addresses stored in the database that start with the old bucket's or
   the old portal's address start with the new one. The audit log is history
   and is left as it was written.
"""
import json
import mimetypes
import os
import re
import sys
from urllib.parse import unquote

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

LEFT_AS_WRITTEN = {'audit_log', 'alembic_version'}
TEXTS = {'text', 'character varying', 'json', 'jsonb'}


def text_columns(conn):
    """(table, column, type) of every column that can hold an address."""
    from sqlalchemy import text
    rows = conn.execute(text(
        "SELECT c.table_name, c.column_name, c.data_type FROM information_schema.columns c "
        "JOIN information_schema.tables t ON t.table_schema = c.table_schema AND t.table_name = c.table_name "
        "WHERE c.table_schema = 'public' AND t.table_type = 'BASE TABLE' ORDER BY 1, 2")).all()
    return [tuple(r) for r in rows if r[2] in TEXTS and r[0] not in LEFT_AS_WRITTEN]


def _name(identifier):
    return '"' + identifier.replace('"', '""') + '"'


def shown_files(conn, columns, old_files):
    """The files whose public address the database holds."""
    from sqlalchemy import text
    found = set()
    for table, column, _ in columns:
        rows = conn.execute(text(f"SELECT {_name(column)}::text FROM {_name(table)} "  # nosec B608 — names from the catalogue
                                 f"WHERE strpos({_name(column)}::text, :old) > 0"), {'old': old_files}).scalars()
        for value in rows:
            for rest in re.findall(re.escape(old_files) + r"""([^"'\s?#<>\\)]+)""", value):
                found.add(unquote(rest))
    return found


def rewrite(conn, columns, pairs):
    """Every stored `old` becomes `new`; returns how many values changed."""
    from sqlalchemy import text
    changed = 0
    for table, column, kind in columns:
        for old, new in pairs:
            changed += conn.execute(text(
                f"UPDATE {_name(table)} SET {_name(column)} = replace({_name(column)}::text, :old, :new)::{kind} "  # nosec B608
                f"WHERE strpos({_name(column)}::text, :old) > 0"), {'old': old, 'new': new}).rowcount
    return changed


def send_files(folder, shown):
    """Every file of the old bucket to the new one; returns (public, private) counts."""
    import utils_storage
    public = private = 0
    for where, _, names in os.walk(folder):
        for name in sorted(names):
            path = os.path.join(where, name)
            key = os.path.relpath(path, folder).replace(os.sep, '/')
            kind = mimetypes.guess_type(name)[0] or 'application/octet-stream'
            with open(path, 'rb') as fh:
                data = fh.read()
            if key in shown:
                utils_storage.upload_file(data, key, kind)
                public += 1
            else:
                utils_storage.put_private(data, key, kind)
                private += 1
    return public, private


def move(package, engine, new_site):
    import utils_storage
    with open(os.path.join(package, 'about.json'), encoding='utf-8') as fh:
        about = json.load(fh)
    old_files = f"https://storage.googleapis.com/{about['bucket']}/" if about.get('bucket') else ''
    with engine.begin() as conn:
        columns = text_columns(conn)
        shown = shown_files(conn, columns, old_files) if old_files else set()
        public, private = send_files(os.path.join(package, 'files'), shown)
        pairs = [(old.rstrip('/'), new_site.rstrip('/')) for old in about.get('addresses', []) if old]
        if old_files:
            pairs.append((old_files, utils_storage._s3_public_url(utils_storage._s3_bucket(), '')))
        changed = rewrite(conn, columns, pairs)
    print(f'Files moved: {public} shown to everyone, {private} private. Stored addresses changed: {changed}.')
    lost = sorted(key for key in shown if not os.path.exists(os.path.join(package, 'files', key)))
    if lost:
        print(f'{len(lost)} picture(s) the portal shows were not in the old storage either.')


if __name__ == '__main__':
    from db_pg import get_engine      # the portal's own connection, from DATABASE_URL
    move(sys.argv[1], get_engine(), os.environ['BASE_URL'])
