"""
init_superadmin.py — Create the SuperAdmin account, or give it a new password.

Usage:
    SUPER_ADMIN_EMAIL=you@college.edu SUPER_ADMIN_PASS='a strong password' \
        python init_superadmin.py            # create if missing
    python init_superadmin.py --reset        # a new password; nothing else changes
    python init_superadmin.py --list         # which Super Admin accounts there are

The values can also come from .env. Uses the same database as the app
(DATABASE_URL, or the local SQLite file in development). On the Amazon server:
`sudo saptha admin` (UPG-797).
"""

# BLK-10: refuse production-looking databases before anything connects
from seed_safety import guard  # noqa: E402
guard()

import datetime
import os
import sys

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

from werkzeug.security import generate_password_hash

from utils import validate_password_strength

SUPER_ADMIN = ('SuperAdmin', 'Super Admin')


def _database():
    from models import db
    if db is None:
        print("Database is not available — check DATABASE_URL.")
    return db


def show_accounts():
    db = _database()
    if db is None:
        return 1
    for role in SUPER_ADMIN:
        for doc in db.collection('users').where('role', '==', role).stream():
            print(f"Super Admin account: {doc.id}")
    return 0


def main(argv):
    if '--list' in argv:
        return show_accounts()
    email = os.environ.get('SUPER_ADMIN_EMAIL', '').strip().lower()
    password = os.environ.get('SUPER_ADMIN_PASS', '')
    reset = '--reset' in argv

    if not email or not password:
        print("SUPER_ADMIN_EMAIL and SUPER_ADMIN_PASS must be set (environment or .env).")
        return 1
    ok, message = validate_password_strength(password)
    if not ok:
        print(f"SUPER_ADMIN_PASS is too weak: {message}")
        return 1

    db = _database()
    if db is None:
        return 1

    ref = db.collection('users').document(email)
    account = ref.get()
    hashed = generate_password_hash(password, method='pbkdf2:sha256')
    if account.exists:
        if not reset:
            print(f"SuperAdmin {email} already exists. Use --reset to overwrite the password.")
            return 0
        if (account.to_dict() or {}).get('role') not in SUPER_ADMIN:
            print(f"{email} is not a Super Admin, so its password was not changed.")
            return 1
        ref.update({'password': hashed})        # the name, the day it was made and the rest stay (UPG-797)
        print(f"SuperAdmin reset: {email}")
        return 0

    ref.set({
        'email': email,
        'name': 'System Administrator',
        'role': 'SuperAdmin',
        'category': 'All',
        'password': hashed,
        'created_at': datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        'needs_password_reset': False,
        'is_active': True,
    }, merge=True)
    print(f"SuperAdmin created: {email}")
    print("Log in with role 'Super Admin' (plus MASTER_SECRET_KEY if it is set).")
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
