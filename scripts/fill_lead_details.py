#!/usr/bin/env python3
"""Fill in the USN and phone of registrations saved before UPG-223.

A USN or phone question the SPOC added by hand used to be kept only among the
form's answers, so the ticket, the certificate and the check-in search didn't
have it. This reads each event's form and copies the answer into the
registration's own USN and phone where they are empty. Nothing else changes,
and running it again changes nothing more.

    python scripts/fill_lead_details.py            # shows what it would change
    python scripts/fill_lead_details.py --save     # changes it
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def fill(db, save: bool = False) -> list:
    """[(registration id, {what is filled})] for every registration with something to fill."""
    from services_export import _form_fields, own_details
    forms, done = {}, []
    for doc in db.collection('registrations').stream():
        reg = doc.to_dict() or {}
        answers = reg.get('form_answers')
        empty = [k for k in ('usn', 'phone') if not str(reg.get(f'lead_{k}') or '').strip()]
        if not empty or not isinstance(answers, dict) or not answers:
            continue
        event_id = str(reg.get('event_id') or '')
        if event_id not in forms:
            forms[event_id] = _form_fields(db, event_id)
        found = own_details(forms[event_id], answers)
        new = {f'lead_{k}': found[k].upper() if k == 'usn' else found[k] for k in empty if found[k]}
        if not new:
            continue
        if save:
            members = [dict(m) if isinstance(m, dict) else m for m in reg.get('members') or []]
            lead = str(reg.get('lead_email') or '').strip().lower()
            for m in members:   # their own row on the team list too
                if isinstance(m, dict) and str(m.get('email') or '').strip().lower() == lead:
                    for k in empty:
                        if f'lead_{k}' in new and not str(m.get(k) or '').strip():
                            m[k] = new[f'lead_{k}']
            db.collection('registrations').document(doc.id).update(dict(new, **({'members': members} if members else {})))
        done.append((doc.id, new))
    return done


if __name__ == '__main__':
    from models import db
    save = '--save' in sys.argv[1:]
    rows = fill(db, save)
    for reg_id, new in rows:
        print(f"{reg_id}: {', '.join(sorted(k.replace('lead_', '') for k in new))}")
    print(f"{len(rows)} registration{'' if len(rows) == 1 else 's'} {'filled' if save else 'to fill. Run again with --save to change them'}.")
