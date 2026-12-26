"""
old_portal.py — reads what `gcloud run services describe --format=json` said
about the old portal, for deploy/aws/leave-google.sh (UPG-771).

  old_portal.py secrets SERVICE            NAME, secret, version: one a line
  old_portal.py settings FOLDER SERVICE    every setting as JSON, with FOLDER/secret.NAME as the secrets' values
  old_portal.py value NAME [FOLDER] SERVICE  one setting
  old_portal.py database PART FOLDER SERVICE  its database: instance, user, password or name
  old_portal.py about SERVICE              its bucket and its addresses, as JSON
  old_portal.py url SERVICE                its main address
  old_portal.py image SERVICE              the image it runs
  old_portal.py serving SERVICE            the version that gets the visitors
  old_portal.py tag NAME SERVICE           the address of a version with that tag
"""
import json
import os
import re
import sys
from urllib.parse import parse_qsl, unquote

# As SQLAlchemy reads it, so a password the portal works with is read here too.
URL = re.compile(r'[\w+]+://(?:(?P<user>[^:/]*)(?::(?P<password>[^@]*))?@)?(?P<host>[^/?]*)'
                 r'(?:/(?P<name>[^?]*))?(?:\?(?P<query>.*))?')


def env_of(service):
    return service['spec']['template']['spec']['containers'][0].get('env') or []


def secrets(service):
    for item in env_of(service):
        ref = (item.get('valueFrom') or {}).get('secretKeyRef')
        if ref:
            yield item['name'], ref['name'].rsplit('/', 1)[-1], str(ref.get('key') or 'latest')


def settings(service, folder=''):
    out = {i['name']: i.get('value', '') for i in env_of(service) if 'valueFrom' not in i}
    for name, _, _ in secrets(service):
        path = os.path.join(folder, f'secret.{name}')
        if folder and os.path.exists(path):
            with open(path, encoding='utf-8') as fh:
                out[name] = fh.read().rstrip('\r\n')
    return out


def database(service, folder):
    """The Cloud SQL database the portal uses. Like the portal (db_pg.py), DATABASE_URL comes first (UPG-790)."""
    known = settings(service, folder)
    url = URL.fullmatch(known.get('DATABASE_URL', '').strip())
    if not url:
        return {'instance': known.get('CLOUD_SQL_INSTANCE', ''), 'user': known.get('DB_USER', ''),
                'password': known.get('DB_PASS', ''), 'name': known.get('DB_NAME', '')}
    host = dict(parse_qsl(url['query'] or '')).get('host') or unquote(url['host'])
    linked = (service['spec']['template'].get('metadata', {}).get('annotations') or {}).get(
        'run.googleapis.com/cloudsql-instances', '')
    instance = host.split('/')[2] if host.startswith('/cloudsql/') else '' if host or ',' in linked else linked
    return {'instance': instance, 'user': unquote(url['user'] or ''), 'password': unquote(url['password'] or ''),
            'name': url['name'] or ''}


def addresses(service):
    status, notes = service.get('status', {}), service['metadata'].get('annotations') or {}
    found = [settings(service).get('BASE_URL', ''), status.get('url', '')]
    try:
        found += json.loads(notes.get('run.googleapis.com/urls') or '[]')
    except ValueError:
        pass
    clean = [a.rstrip('/') for a in found if str(a).startswith('https://')]
    return list(dict.fromkeys(clean))


def serving(service):
    """The one version that gets the visitors; '' when they are shared between two."""
    getting = {t.get('revisionName') or service['status'].get('latestReadyRevisionName')
               for t in service['status'].get('traffic') or [] if t.get('percent')}
    return getting.pop() if len(getting) == 1 else ''


def main(args):
    what, more, path = args[0], args[1:-1], args[-1]
    with open(path, encoding='utf-8') as fh:
        service = json.load(fh)
    if what == 'secrets':
        print('\n'.join('\t'.join(row) for row in secrets(service)))
    elif what == 'settings':
        json.dump(settings(service, more[0]), sys.stdout)
    elif what == 'value':
        print(settings(service, more[1] if more[1:] else '').get(more[0], ''))
    elif what == 'database':
        print(database(service, more[1])[more[0]])
    elif what == 'about':
        json.dump({'bucket': settings(service).get('GCS_BUCKET_NAME', ''), 'addresses': addresses(service)}, sys.stdout)
    elif what == 'url':
        print((addresses(service) or [''])[0])
    elif what == 'image':
        print(service['spec']['template']['spec']['containers'][0]['image'])
    elif what == 'serving':
        print(serving(service))
    elif what == 'tag':
        print(next((t['url'] for t in service['status'].get('traffic') or [] if t.get('tag') == more[0]), ''))
    else:
        sys.exit(f'old_portal.py: {what}?')


if __name__ == '__main__':
    main(sys.argv[1:])
