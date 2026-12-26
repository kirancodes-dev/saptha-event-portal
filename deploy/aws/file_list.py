"""
file_list.py — which files belong to the portal that moves (UPG-792).

The pictures and files are sent to Amazon while the old portal is still open, and
once more, only what is new, when it is closed. Both computers use this list, so
nothing is left behind and nothing is sent twice:

  file_list.py make FOLDER         every file in it with its SHA-256, as JSON
  file_list.py new LIST SENT       the names in LIST that SENT lacks or has differently, each ended by a NUL
  file_list.py check FOLDER LIST   is every file of LIST here and whole? What the old portal deleted meanwhile goes.
"""
import hashlib
import json
import os
import sys


def make(folder):
    found = {}
    for where, _, names in os.walk(folder):
        for name in names:
            path = os.path.join(where, name)
            digest = hashlib.sha256()
            with open(path, 'rb') as fh:
                for block in iter(lambda: fh.read(1024 * 1024), b''):
                    digest.update(block)
            found[os.path.relpath(path, folder).replace(os.sep, '/')] = digest.hexdigest()
    return found


def new(wanted, sent):
    return sorted(name for name, digest in wanted.items() if sent.get(name) != digest)


def check(folder, wanted):
    """How many files of the list are missing or damaged."""
    here = make(folder)
    for name in here.keys() - wanted.keys():
        os.remove(os.path.join(folder, name))
    return len(new(wanted, here))


def read(path):
    with open(path, encoding='utf-8') as fh:
        return json.load(fh)


if __name__ == '__main__':
    what, first, *second = sys.argv[1:]
    if what == 'make':
        json.dump(make(first), sys.stdout)
    elif what == 'new':
        sys.stdout.buffer.write(b''.join(os.fsencode(name) + b'\0' for name in new(read(first), read(second[0]))))
    elif what == 'check':
        wanted = read(second[0])
        wrong = check(first, wanted)
        if wrong:
            sys.exit(f'{wrong} of the {len(wanted)} files did not arrive as they were.')
        print(f'All {len(wanted)} pictures and files are here.')
