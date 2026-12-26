"""
tests/test_move_from_google.py — UPG-771: the portal moves from Google Cloud to
its Amazon server.

Both scripts run for real against each other: `saptha move-in` with its real
receiver, and `leave-google.sh`. `gcloud`, `docker` and the outside web are
stand-ins (Fake Google below), so nothing real is read, closed or changed. On
PostgreSQL the databases are real too: dumped, restored, counted and rewritten.
"""
import base64
import contextlib
import json
import os
import re
import shutil
import signal
import socket
import subprocess
import sys
import threading
import time
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
AWS_DIR = os.path.join(ROOT, 'deploy', 'aws')
PG = os.environ.get('TEST_DATABASE_URL', '')
on_postgres = pytest.mark.skipif(not PG.startswith('postgresql'), reason='needs a PostgreSQL server')

OLD_URL = 'https://saptha-000.asia-south1.run.app'
OTHER_OLD_URL = 'https://saptha-xyz-el.a.run.app'
OLD_FILES = 'https://storage.googleapis.com/old-uploads/'
NEW = '203-0-113-7.sslip.io'
OLD_DATABASE = 'saptha-event-000:asia-south1:saptha-db'
SECRETS = {'secret-key': 'what the old portal used, 0123456789abcdef', 'db-pass': 'db pass',
           'database-url': f'postgresql://postgres:db%20p%40ss@/OLD_DB?host=/cloudsql/{OLD_DATABASE}', 'cert-key': 'cert-key-0123',
           'master-key': 'old-master-0123456', 'cron-secret': 'old-cron', 'brevo-key': 'xkeysib-old', 'gemini-key': 'gem-1',
           'razorpay-secret': 'rzp-secret', 'razorpay-hook': 'rzp-hook-0123456789'}

STUB = r'''#!%(python)s
import json, os, re, shutil, signal, subprocess, sys
state, args = os.environ['FAKE'], sys.argv[1:]
name = os.path.basename(sys.argv[0])
line = ' '.join(args)
if args != ['--version']:
    with open(os.path.join(state, 'calls'), 'a') as fh:
        fh.write(name + ' ' + line.replace('\n', ';') + '\n')
def path(p): return os.path.join(state, p)
def read(p, default=''):
    return open(path(p)).read() if os.path.exists(path(p)) else default
def write(p, text): open(path(p), 'w').write(text)
def after(flag): return args[args.index(flag) + 1]
def broken(what):
    if os.environ.get('BREAK') == what:
        sys.exit('stand-in: ' + what + ' is broken')
PG = os.environ.get('REAL_PG', '')
def real(text):      # the test's own database server in place of the portal's
    return re.sub(r'postgresql(\+\w+)?://[^@/]*@(db|127\.0\.0\.1):5432/', PG, text)
def old_database():      # and in place of the one behind Google's connection
    args[args.index('-h') + 1], args[args.index('-p') + 1] = PG.split('@')[1].rstrip('/').split(':')
    args[args.index('-U') + 1] = PG.split('//')[1].split('@')[0].split(':')[0]
    sys.exit(subprocess.run([os.environ['REAL_BIN'] + '/' + name] + args).returncode)
'''

GCLOUD = r'''
if 'config get-value project' in line: print('saptha-event-000')
elif 'run services describe' in line:
    service = json.loads(read('service.json'))
    serving = read('serving', 'saptha-v127')
    service['status']['traffic'] = [{'revisionName': serving, 'percent': 100}] + [
        {'revisionName': r, 'tag': t, 'url': 'https://%s---saptha-xyz-el.a.run.app' % t}
        for t, r in json.loads(read('tags', '{}')).items()]
    print(json.dumps(service))
elif 'secrets versions access' in line:
    sys.stdout.write(json.loads(read('secrets.json'))[after('--secret')])
elif 'sql instances describe' in line: print(os.environ.get('ENGINE', 'POSTGRES_16'))
elif 'auth print-access-token' in line: print('google-token')
elif 'storage rsync' in line:
    # the real move copies twice: with the portal still open, then once it is closed (UPG-791)
    first = '--tag closed' in read('calls') and '-closed-' not in read('serving')
    broken('first copy' if first else 'storage')
    if '--delete-unmatched-destination-objects' in args: shutil.rmtree(args[-1])
    shutil.copytree(path('bucket'), args[-1], dirs_exist_ok=True, ignore=shutil.ignore_patterns('backups'))
elif 'run deploy' in line:
    broken('deploy')
    tags = json.loads(read('tags', '{}'))
    tags[after('--tag')] = 'saptha-' + after('--revision-suffix')
    write('tags', json.dumps(tags))
    write('page.' + after('--tag'), next(a for a in args if a.startswith('--args='))[7:])
elif 'update-traffic' in line:
    new = after('--to-revisions').removesuffix('=100')
    if '-forward-' in new: broken('forwarding')
    if '-closed-' in new and os.environ.get('LATE'): write('bucket/avatars/late.png', 'a last picture')
    if '-closed-' in new and os.environ.get('GONE'): os.remove(path('bucket/avatars/a b.png'))
    write('serving', new)
elif 'scheduler jobs list' in line:
    print('saptha-reminders\thttps://saptha-000.asia-south1.run.app/internal/cron/reminders\nother\thttps://example.org/x')
'''

DOCKER = r'''
home = os.environ.get('SAPTHA_HOME', '')
def settings():
    pairs = [l.rstrip('\n').split('=', 1) for l in open(home + '/env')]
    return {k: v[1:-1] for k, v in pairs}
if args[0] == 'compose':
    rest = args[args.index('-f') + 2:]
    if 'receiver' in rest and 'up' in rest:
        child = subprocess.Popen([sys.executable, os.environ['ROOT'] + '/deploy/aws/receive.py'], start_new_session=True,
                                 env={**os.environ, 'MOVE_FOLDER': home + '/arrived'},
                                 stdout=subprocess.DEVNULL, stderr=open(path('receiver.log'), 'w'))
        write('receiver', str(child.pid))
    elif 'receiver' in rest and read('receiver'):
        os.kill(int(read('receiver')), signal.SIGTERM); os.remove(path('receiver'))
    elif 'createdb' in rest and PG:
        sys.exit(subprocess.run(['createdb', '--maintenance-db', PG + 'postgres', rest[-1]]).returncode)
    elif 'run' in rest and ('alembic' in rest or 'python' in rest):
        broken('alembic' if 'alembic' in rest else 'files')
        if 'deploy/aws/move_data.py' in rest:
            top = home + '/arrived/files'
            write('files that arrived', json.dumps(sorted(os.path.relpath(os.path.join(w, n), top) for w, _, names in os.walk(top) for n in names)))
        if PG:
            env = {**os.environ, **settings(), 'S3_ENDPOINT_URL': os.environ['FAKE_S3'], 'FLASK_ENV': 'development'}
            env['DATABASE_URL'] = real(os.environ.get('DATABASE_URL') or settings()['DATABASE_URL'])
            if env['DATABASE_URL'].endswith('/saptha'): sys.exit(0)      # the new server's own, still empty
            cmd = rest[rest.index('web') + 1:]
            cmd = [sys.executable] + (['-m'] + cmd if cmd[0] == 'alembic' else cmd[1:])
            sys.exit(subprocess.run([c.replace('/arrived', home + '/arrived') for c in cmd], cwd=os.environ['ROOT'],
                                    env=env).returncode)
'''

CURL = r'''
url = next(a for a in args if a.startswith('http'))
if '/move-in/' in url:
    broken('address')
    at = 'http://127.0.0.1:' + os.environ['MOVE_PORT'] + url[url.index('/move-in/'):]
    given = [open(a[1:]).read().strip() if a.startswith('@/dev/fd/') else a for a in args]
    with open(path('calls'), 'a') as fh: fh.write('to ' + url + '\n')
    if '-T' in args:
        if url.endswith('/files'): broken('sending')
        write('sent ' + url.rsplit('/', 1)[1], subprocess.run([os.environ['REAL_TAR'], '-tf', after('-T')], capture_output=True, text=True).stdout)
    elif url.endswith('/status') and read('files are there'): broken('waiting')
    done = subprocess.run(['/usr/bin/curl'] + [at if a.startswith('http') else a for a in given], stdout=subprocess.PIPE, text=True)
    sys.stdout.write(done.stdout)
    if done.stdout.startswith('files'): write('files are there', 'yes')
    sys.exit(done.returncode)
elif 'public-ipv4' in url: print('203.0.113.7')
elif 'api/token' in url: print('a-token')
elif '-w' in args:      # what does this address answer?
    tag = re.match(r'https://(\w+)---', url)
    serving = 'x-' + tag.group(1) + '-' if tag else read('serving', 'saptha-v127')
    where = re.sub(r'https://[^/]+', '', url)
    print('503 ' if '-closed-' in serving else '307 https://%s%s' % (os.environ['NEW'], where) if '-forward-' in serving
          else '200 ', end='')
elif url.startswith('https://' + os.environ['NEW']): broken('new portal')
'''

TAR = r'''
if '-xf' in args and args[args.index('-xf') + 1].endswith('/files.tar'): broken('unpacking')
os.execv(os.environ['REAL_TAR'], ['tar'] + args)
'''

PG_TOOLS = {
    'cloud-sql-proxy': r'''
write('proxy', str(os.getpid()))
if not os.environ.get('CSQL_PROXY_TOKEN'): sys.exit('no sign-in')
import time; time.sleep(120)''',
    'pg_dump': r'''
if args == ['--version']: sys.exit(print('pg_dump (PostgreSQL) ' + os.environ.get('DUMP_VERSION', '16.16')))
if '-h' in args:
    broken('dump')
    if os.environ.get('LOSE'): os.remove(os.environ['SAPTHA_HOME'] + '/arrived/files/certificates/c1.pdf')
    write('signed in', after('-U') + ' ' + os.environ['PGPASSWORD'] + ' ' + args[-1])
    old_database() if PG else print('dump')
elif PG: sys.exit(subprocess.run([os.environ['REAL_BIN'] + '/pg_dump'] + args).returncode)''',
    'psql': r'''
if '-h' in args: sys.exit(old_database() if PG else print('events 3\nusers 12'))
if PG: sys.exit(subprocess.run([os.environ['REAL_BIN'] + '/psql'] + [real(a) for a in args]).returncode)
print('0' if 'count(*)' in line else '' if '-Atc' in args else os.environ.get('COUNTS_HERE', 'events 3\nusers 12'))''',
    'pg_restore': r'''
broken('restore')
if PG: sys.exit(subprocess.run([os.environ['REAL_BIN'] + '/pg_restore'] + [real(a) for a in args]).returncode)''',
}


def service_json(in_parts=False):
    """As the live portal is set up: the database is in DATABASE_URL and linked to the service
    (UPG-790). in_parts: the portal's other way, CLOUD_SQL_INSTANCE with DB_USER, DB_PASS and DB_NAME."""
    def secret(name, key):
        return {'name': name, 'valueFrom': {'secretKeyRef': {'name': key, 'key': 'latest'}}}
    env = [{'name': k, 'value': v} for k, v in {
        'FLASK_ENV': 'production', 'BASE_URL': OLD_URL, 'STORAGE_TYPE': 'gcs', 'GCS_BUCKET_NAME': 'old-uploads',
        'WEB_CONCURRENCY': '1', 'MAIL_FROM': 'events@example.edu', 'RAZORPAY_KEY_ID': 'rzp_live_1',
        'COLLEGE_NAME': 'A University & "Friends" $1', 'SUPER_ADMIN_EMAIL': 'admin@example.edu'}.items()]
    if in_parts:
        env += [{'name': 'CLOUD_SQL_INSTANCE', 'value': OLD_DATABASE}, {'name': 'DB_USER', 'value': 'saptha'},
                {'name': 'DB_NAME', 'value': os.environ.get('OLD_DB', 'saptha')}, secret('DB_PASS', 'db-pass')]
    else:
        env += [secret('DATABASE_URL', 'database-url')]
    env += [secret('SECRET_KEY', 'secret-key'), secret('CERT_SECRET_KEY', 'cert-key'),
            secret('MASTER_SECRET_KEY', 'master-key'), secret('CRON_SECRET', 'cron-secret'),
            secret('BREVO_API_KEY', 'brevo-key'), secret('GEMINI_API_KEY', 'gemini-key'),
            secret('RAZORPAY_KEY_SECRET', 'razorpay-secret'), secret('RAZORPAY_WEBHOOK_SECRET', 'razorpay-hook')]
    return {'metadata': {'annotations': {'run.googleapis.com/urls': json.dumps([OLD_URL, OTHER_OLD_URL])}},
            'spec': {'template': {'metadata': {'annotations': {} if in_parts else {'run.googleapis.com/cloudsql-instances': OLD_DATABASE}},
                                  'spec': {'containers': [{'image': 'registry/saptha@sha256:1', 'env': env}]}}},
            'status': {'url': OTHER_OLD_URL, 'latestReadyRevisionName': 'saptha-v127'}}


class World:
    """The Amazon server, Google Cloud, and what passed between them."""

    def __init__(self, tmp_path, s3='', real_pg=''):
        self.fake, self.home, self.dir = tmp_path / 'fake', tmp_path / 'home', tmp_path
        bin_dir = tmp_path / 'bin'
        for d in (self.fake / 'bucket' / 'avatars', self.fake / 'bucket' / 'certificates', self.fake / 'bucket' / 'backups',
                  self.home / 'app', bin_dir, tmp_path / 'tmp'):
            d.mkdir(parents=True)
        for part in ('deploy', 'scripts'):
            os.symlink(os.path.join(ROOT, part), self.home / 'app' / part)
        (self.home / 'server.conf').write_text('BUCKET=new-files\nREGION=ap-south-1\nREF=a-branch\n')
        (self.home / 'installed').write_text('')
        (self.fake / 'service.json').write_text(json.dumps(service_json()))
        old = os.environ.get('OLD_DB', 'saptha')
        (self.fake / 'secrets.json').write_text(json.dumps({k: v.replace('OLD_DB', old) for k, v in SECRETS.items()}))
        (self.fake / 'bucket' / 'avatars' / 'a b.png').write_bytes(b'picture')
        (self.fake / 'bucket' / 'certificates' / 'c1.pdf').write_bytes(b'private paper')
        (self.fake / 'bucket' / 'backups' / 'old.dump').write_bytes(b'x')
        bodies = {'gcloud': GCLOUD, 'docker': DOCKER, 'curl': CURL, 'tar': TAR, 'sleep': 'import time; time.sleep(0.02)', 'aws': '',
                  'git': '', **PG_TOOLS}
        for name, body in bodies.items():
            (bin_dir / name).write_text(STUB % {'python': sys.executable} + body)
            (bin_dir / name).chmod(0o755)
        with socket.socket() as s:
            s.bind(('127.0.0.1', 0))
            port = s.getsockname()[1]
        real_bin = os.path.dirname(shutil.which('psql') or '')
        self.env = {
            'PATH': f'{bin_dir}:/usr/bin:/bin:/usr/sbin:/sbin' + (f':{real_bin}' if real_pg else ''), 'FAKE': str(self.fake),
            'HOME': str(tmp_path), 'ROOT': ROOT, 'TMPDIR': str(tmp_path / 'tmp'), 'NEW': NEW, 'MOVE_PORT': str(port),
            'SAPTHA_HOME': str(self.home), 'SAPTHA_CRON_FILE': str(tmp_path / 'cron'), 'SAPTHA_WAIT_TRIES': '100',
            'SAPTHA_MOVE_TRIES': '600', 'SAPTHA_HEARD_TRIES': '100', 'SETTLE_SECONDS': '0', 'STATUS_TRIES': '1500',
            'REAL_PG': real_pg, 'REAL_BIN': real_bin, 'REAL_TAR': shutil.which('tar'), 'FAKE_S3': s3, 'AWS_ACCESS_KEY_ID': 'x', 'AWS_SECRET_ACCESS_KEY': 'x',
            'LC_ALL': 'en_US.UTF-8', 'PYTHONDONTWRITEBYTECODE': '1'}

    def calls(self):
        return (self.fake / 'calls').read_text()

    def serving(self):
        path = self.fake / 'serving'
        return path.read_text() if path.exists() else 'saptha-v127'

    def settings(self):
        pairs = [line.split('=', 1) for line in (self.home / 'env').read_text().splitlines()]
        return {k: v[1:-1] for k, v in pairs}

    def sent(self, package):
        """What was in the package, but not its folders."""
        return {n for n in (self.fake / f'sent {package}').read_text().splitlines() if not n.endswith('/')}

    def arrived(self):
        return json.loads((self.fake / 'files that arrived').read_text())

    def leftovers(self):
        return [str(p) for p in (self.home / 'arrived', self.home / 'env.before') if p.exists()] + [
            str(p) for p in (self.dir / 'tmp').iterdir() if p.name.startswith('tmp')]

    def google(self, what, typed='', **env):
        return subprocess.run(['bash', os.path.join(AWS_DIR, 'leave-google.sh'), what], input=typed, text=True,
                              capture_output=True, timeout=240, env={**self.env, **env})

    def move(self, what, answer='yes\n', typed_here='', wrong_code='', **env):
        """Both windows at once → (Google's exit code, what it said, Amazon's exit code, what it said)."""
        said, log = self.dir / 'amazon.log', self.fake / 'calls'
        before = len(self.calls()) if log.exists() else 0
        with open(said, 'w') as out:
            amazon = subprocess.Popen(['bash', os.path.join(AWS_DIR, 'saptha'), 'move-in'], stdin=subprocess.PIPE,
                                      stdout=out, stderr=subprocess.STDOUT, text=True, env={**self.env, **env},
                                      start_new_session=True)
            try:
                amazon.stdin.write(typed_here)
                amazon.stdin.flush()
                end = time.monotonic() + 120
                while not (shown := re.search(r'Address:\s+(\S+)\s+Code:\s+(\S+)', said.read_text())):
                    assert amazon.poll() is None and time.monotonic() < end, said.read_text()
                    time.sleep(0.05)
                self.code = shown.group(2)
                done = self.google(what, f'https://{shown.group(1)}/\n{(wrong_code or self.code).lower()}\n{answer}', **env)
                if '/move-in/package' not in self.calls()[before:]:
                    with contextlib.suppress(ProcessLookupError, PermissionError):      # it may have stopped already
                        os.killpg(amazon.pid, signal.SIGTERM)      # nothing was sent: the person closes the window
                code = amazon.wait(timeout=120)
            finally:
                if amazon.poll() is None:
                    os.killpg(amazon.pid, signal.SIGKILL)
                pid = self.fake / 'receiver'
                if pid.exists():
                    os.kill(int(pid.read_text()), signal.SIGTERM)
                    pid.unlink()
        return done.returncode, done.stdout + done.stderr, code, said.read_text()


@pytest.fixture
def world(tmp_path):
    return World(tmp_path)


# ── The two scripts together (every database) ────────────────────────────────

def test_a_practice_copy_leaves_the_real_portal_alone_and_can_reach_nobody(world):
    code, google, amazon_code, amazon = world.move('practice')
    assert (code, amazon_code) == (0, 0), google + amazon
    env, calls = world.settings(), world.calls()
    assert world.serving() == 'saptha-v127'
    assert not re.search(r'gcloud .*(run deploy|update-traffic|services update|jobs pause)', calls)      # nothing changed
    assert env['PRACTICE_COPY'] == 'true' and 'MOVED_IN' not in env
    assert not [k for k in env if k.startswith(('BREVO_', 'MAIL_', 'RAZORPAY_', 'VAPID_', 'TWILIO_', 'META_WA_'))]
    # people sign in as always, and the old data can be read
    assert env['SECRET_KEY'] == SECRETS['secret-key'] and env['MASTER_SECRET_KEY'] == SECRETS['master-key']
    assert f'https://{NEW}' in google and f'https://{NEW}' in amazon and 'not touched' in google
    assert world.leftovers() == []


def test_the_real_move_closes_moves_and_sends_visitors_on_in_that_order(world):
    assert world.move('practice')[0] == 0
    before = len(world.calls())
    code, google, amazon_code, amazon = world.move('move')
    assert (code, amazon_code) == (0, 0), google + amazon
    calls, env = world.calls()[before:], world.settings()
    steps = [calls.index(s) for s in ('--tag closed', '--tag forward', 'jobs pause saptha-reminders', 'saptha-closed-',
                                      'pg_dump', '/move-in/package', 'alembic upgrade head', 'move_data.py',
                                      )]
    traffic = [m.start() for m in re.finditer('update-traffic', calls)]
    copies = [m.start() for m in re.finditer('storage rsync', calls)]      # before it closes, and what is new after
    ahead = calls.index('/move-in/files')
    assert len(copies) == 2 and steps[1] < copies[0] < ahead < traffic[0] and steps[4] < copies[1] < steps[5]
    assert steps[:3] == sorted(steps[:3]) and steps[4:] == sorted(steps[4:])
    assert len(traffic) == 2 and steps[1] < traffic[0] < steps[4] and traffic[1] > steps[-1]
    assert '-forward-' in world.serving() and 'jobs pause other' not in calls and 'jobs resume' not in calls
    assert 'PRACTICE_COPY' not in env and env['MOVED_IN']
    assert env['BREVO_API_KEY'] == SECRETS['brevo-key'] and env['RAZORPAY_KEY_SECRET'] == SECRETS['razorpay-secret']
    assert env['COLLEGE_NAME'] == 'A University & "Friends" $1'      # exactly as it was
    assert world.leftovers() == []


def test_a_picture_saved_while_the_files_were_copied_comes_too(world):
    code, google, amazon_code, amazon = world.move('move', LATE='yes')
    assert (code, amazon_code) == (0, 0), google + amazon
    assert 'while the portal is open' in google and ' 3 files (1 of them new since)' in google
    assert world.arrived() == ['avatars/a b.png', 'avatars/late.png', 'certificates/c1.pdf']


def test_the_files_go_ahead_and_only_the_rest_waits_for_the_portal_to_close(world):
    """UPG-792: sending the files took 27 minutes of the practice, and the portal would have been closed for it."""
    rest = {'kind', 'settings.json', 'about.json', 'database.dump', 'counts.txt', 'files.json'}
    for what in ('practice', 'move'):      # the practice shows what the real move does
        code, google, amazon_code, amazon = world.move(what, LATE='yes')
        assert (code, amazon_code) == (0, 0), google + amazon
        assert world.sent('files') == {'files/avatars/a b.png', 'files/certificates/c1.pdf'}
        assert world.sent('package') == rest | ({'files/avatars/late.png'} if what == 'move' else set())
        assert ('closed for about 1 minutes' in google) == (what == 'practice')
        assert 'All %d pictures and files are here' % (3 if what == 'move' else 2) in amazon


def test_what_the_old_portal_deleted_meanwhile_does_not_come_back(world):
    code, google, amazon_code, amazon = world.move('move', GONE='yes')
    assert (code, amazon_code) == (0, 0), google + amazon
    assert 'files/avatars/a b.png' in world.sent('files') and world.arrived() == ['certificates/c1.pdf']


def test_a_file_that_got_lost_stops_the_move_and_the_old_portal_opens_again(world):
    code, google, amazon_code, amazon = world.move('move', LOSE='yes')
    assert code != 0 and amazon_code != 0 and '1 of the 2 files did not arrive' in amazon
    assert world.serving() == 'saptha-v127' and 'The old portal is open again' in google
    assert 'PRACTICE_COPY' in world.settings() and world.leftovers() == []
    assert 'move_data.py' not in world.calls()


def test_the_new_server_keeps_its_own_address_database_and_storage(world):
    assert world.move('move')[0] == 0
    env = world.settings()
    assert env['BASE_URL'] == f'https://{NEW}' and env['STORAGE_TYPE'] == 's3' and env['AWS_STORAGE_BUCKET_NAME'] == 'new-files'
    assert re.search(r'@db:5432/saptha_\d{14}$', env['DATABASE_URL']) and env['WEB_CONCURRENCY'] == '2'
    assert env['CRON_SECRET'] != SECRETS['cron-secret']
    assert not {'CLOUD_SQL_INSTANCE', 'DB_USER', 'DB_PASS', 'DB_NAME', 'GCS_BUCKET_NAME'} & set(env)
    sys.path.insert(0, ROOT)
    import config
    assert config.production_problems(env) == []


def test_no_secret_is_shown_or_put_on_a_command_line(world):
    code, google, _, amazon = world.move('move')
    assert code == 0
    for secret in [*SECRETS.values(), 'db p@ss', 'db%20p%40ss']:
        assert secret not in google + amazon + world.calls()
    assert world.code in amazon and world.code not in google + world.calls()
    assert 'google-token' not in google + world.calls()


@pytest.mark.parametrize('what', ['dump', 'storage', 'restore', 'files', 'new portal'])
def test_when_a_step_of_the_real_move_fails_both_sides_are_as_before(world, what):
    code, google, amazon_code, amazon = world.move('move', BREAK=what)
    assert code != 0 and amazon_code != 0, google + amazon
    assert world.serving() == 'saptha-v127' and 'The old portal is open again' in google
    calls = world.calls()
    assert 'jobs resume saptha-reminders' in calls
    assert '--image registry/saptha@sha256:1 --command= --args= --no-traffic' in calls      # the next deploy starts from the portal
    env = world.settings()
    assert env['PRACTICE_COPY'] == 'true' and 'MOVED_IN' not in env and env['DATABASE_URL'].endswith('/saptha')
    assert world.leftovers() == []


def test_the_real_move_stops_when_a_table_lost_records(world):
    code, google, _, amazon = world.move('move', COUNTS_HERE='events 3\nusers 11')
    assert code != 0 and world.serving() == 'saptha-v127'
    assert 'users 11' in amazon and 'not hold the same number' in amazon


@pytest.mark.parametrize('case', ['no', 'pages', 'code', 'old database', 'address', 'first copy', 'sending', 'unpacking', 'waiting'])
def test_nothing_closes_unless_everything_is_ready_and_the_person_says_yes(world, case):
    more = {'no': {'answer': 'no\n'}, 'pages': {'BREAK': 'deploy'}, 'code': {'wrong_code': 'AAAA-BBBB-CCCC-DDDD'},
            'old database': {'ENGINE': 'POSTGRES_17'}, 'address': {}, 'first copy': {'BREAK': 'first copy'},
            # the files do not get there, the server can't read them, or it stopped before the person said yes
            'sending': {'BREAK': 'sending'}, 'unpacking': {'BREAK': 'unpacking'}, 'waiting': {'BREAK': 'waiting'}}[case]
    if case == 'address':
        done = world.google('move', f'{NEW}\nAAAA\nyes\n', BREAK='address')
        code, google = done.returncode, done.stdout + done.stderr
    else:
        code, google, _, _ = world.move('move', **more)
    assert code != 0 and world.serving() == 'saptha-v127', google
    assert ('nothing was changed' if case == 'no' else 'Stopped:') in google
    if case not in ('old database',):
        assert 'update-traffic' not in world.calls()


def test_if_forwarding_fails_after_the_move_the_old_portal_stays_closed_and_the_command_is_shown(world):
    code, google, amazon_code, _ = world.move('move', BREAK='forwarding')
    assert code != 0 and amazon_code == 0
    assert '-closed-' in world.serving()                 # two open portals would split the data
    assert 'gcloud run services update-traffic saptha' in google and 'open again' not in google


def test_back_opens_the_old_portal_again_after_a_yes(world):
    assert world.move('move')[0] == 0
    assert world.google('back', 'no\n').returncode != 0 and '-forward-' in world.serving()
    done = world.google('back', 'yes\n')
    assert done.returncode == 0, done.stderr
    assert world.serving() == 'saptha-v127' and 'NOT in it' in done.stdout
    assert 'jobs resume saptha-reminders' in world.calls()


def test_the_closed_page_and_the_forwarding_are_what_visitors_get(world):
    assert world.move('move')[0] == 0
    pages = {}
    for name in ('closed', 'forward'):
        given = (world.fake / f'page.{name}').read_text()
        assert given.startswith('^@^-c@echo ')
        pages[name] = base64.b64decode(re.search(r'echo (\S+) \|', given).group(1)).decode()
    assert f'redir https://{NEW}{{uri}} 307' in pages['forward']      # the same page there, and it can be undone
    assert '503' in pages['closed'] and 'Retry-After' in pages['closed'] and pages['closed'].count('`') == 2
    html = open(os.path.join(AWS_DIR, 'closed.html'), encoding='utf-8').read()
    assert 'come back in a few minutes' in html and 'width=device-width' in html and html.strip() in pages['closed']


def test_the_guide_tells_the_same_commands():
    guide = open(os.path.join(ROOT, 'docs', 'DEPLOY_AWS.md'), encoding='utf-8').read()
    for command in ('leave-google.sh check', 'leave-google.sh practice', 'leave-google.sh move', 'leave-google.sh back', 'sudo saptha move-in'):
        assert command in guide, command


def test_the_move_uses_the_programs_cloud_shell_has_and_downloads_none(world):
    """UPG-789: a download of the database program hung in the real Cloud Shell,
    which has that program already."""
    code, google, amazon_code, amazon = world.move('practice')
    assert (code, amazon_code) == (0, 0), google + amazon
    # the only one left is the Amazon server clearing away its own old copies
    assert re.findall(r'^docker (?!compose).*', world.calls(), re.M) == ['docker image prune -f']
    assert 'cloud-sql-proxy --port 6543 saptha-event-000:asia-south1:saptha-db' in world.calls()
    with pytest.raises(ProcessLookupError):      # the connection is closed again
        os.kill(int((world.fake / 'proxy').read_text()), 0)


@pytest.mark.parametrize('in_parts', [False, True])
def test_the_old_database_is_found_however_the_portal_names_it(world, in_parts):
    """UPG-790: the live portal has DATABASE_URL and no CLOUD_SQL_INSTANCE, so the practice stopped at step 2."""
    (world.fake / 'service.json').write_text(json.dumps(service_json(in_parts)))
    code, google, amazon_code, amazon = world.move('practice')
    assert (code, amazon_code) == (0, 0), google + amazon
    assert f'sql instances describe {OLD_DATABASE.split(":")[-1]}' in world.calls()
    assert f'cloud-sql-proxy --port 6543 {OLD_DATABASE}' in world.calls()
    signed_in = (world.fake / 'signed in').read_text()
    assert signed_in == ('saptha db pass ' if in_parts else 'postgres db p@ss ') + os.environ.get('OLD_DB', 'saptha')


@pytest.mark.parametrize('url, instance, user, password', [
    ('postgresql://postgres:a/b#c?d@/saptha?host=/cloudsql/p:r:db', 'p:r:db', 'postgres', 'a/b#c?d'),
    ('postgresql+psycopg2://me:x@/saptha?sslmode=disable&host=%2Fcloudsql%2Fp:r:db%2F.s.PGSQL.5432', 'p:r:db', 'me', 'x'),
    ('postgres://me@%2Fcloudsql%2Fp:r:db/saptha', 'p:r:db', 'me', ''),
    ('postgresql://me:x@/saptha', 'linked:r:db', 'me', 'x'),
    ('postgresql://me:x@db.example.org:5432/saptha', '', 'me', 'x')])      # not at Google: it says so and stops
def test_the_database_address_is_read_as_the_portal_reads_it(monkeypatch, url, instance, user, password):
    monkeypatch.syspath_prepend(AWS_DIR)
    import old_portal
    from sqlalchemy.engine import make_url
    service = {'spec': {'template': {'metadata': {'annotations': {'run.googleapis.com/cloudsql-instances': 'linked:r:db'}},
                                     'spec': {'containers': [{'env': [{'name': 'DATABASE_URL', 'value': url}]}]}}}}
    found = old_portal.database(service, '')
    assert found == {'instance': instance, 'user': user, 'password': password, 'name': 'saptha'}
    if not url.startswith('postgres:'):
        as_portal = make_url(url)
        assert (as_portal.username, as_portal.password or '', as_portal.database) == (user, password, 'saptha')


@pytest.mark.parametrize('what', ['practice', 'move'])
def test_nobody_is_asked_for_a_code_when_the_settings_can_not_be_read(world, what):
    service = service_json()
    service['spec']['template']['spec']['containers'][0]['env'] = [{'name': 'BASE_URL', 'value': OLD_URL}]
    (world.fake / 'service.json').write_text(json.dumps(service))
    done = world.google(what, f'{NEW}\nAAAA\nyes\n')
    assert done.returncode != 0 and 'which Cloud SQL database' in done.stderr
    assert 'a code' not in done.stdout and '/move-in/' not in world.calls() and 'run deploy' not in world.calls()


def test_check_reads_everything_and_sends_closes_and_keeps_nothing(world):
    done = world.google('check')
    assert done.returncode == 0, done.stdout + done.stderr
    assert '2 files' in done.stdout and 'Nothing was sent' in done.stdout and 'a code' not in done.stdout
    calls = world.calls()
    assert 'pg_dump' in calls and 'storage rsync' in calls and '/move-in/' not in calls
    assert not re.search(r'gcloud .*(run deploy|update-traffic|services update|jobs pause)', calls)
    assert world.leftovers() == [] and world.serving() == 'saptha-v127'
    assert world.google('check', BREAK='storage').returncode != 0 and world.leftovers() == []


def test_the_move_stops_before_anything_closes_when_the_new_server_could_not_read_the_copy(world):
    done = world.google('move', f'{NEW}\nAAAA\nyes\n', DUMP_VERSION='17.2')
    assert done.returncode != 0 and 'version 16' in done.stderr and world.serving() == 'saptha-v127'
    assert 'run deploy' not in world.calls() and '/move-in/' not in world.calls()


def test_every_file_the_move_needs_is_uploaded():
    """UPG-786: both computers get these files from GitHub. One of them had a name
    that .gitignore keeps out, so it was only ever on the computer it was made on."""
    needed = {'deploy/aws/' + n for n in os.listdir(AWS_DIR) if not n.startswith(('.', '__'))}
    for script in ('leave-google.sh', 'saptha', 'create.sh', 'docker-compose.yml'):
        text = open(os.path.join(AWS_DIR, script), encoding='utf-8').read()
        needed |= {'deploy/aws/' + n for n in re.findall(r'\$HERE/([\w./-]+\w)', text)}
        needed |= {n for n in re.findall(r'(?:\$APP/|(?<![\w./-]))((?:deploy|scripts)/[\w./-]+\.\w+)', text)}
    assert {'deploy/aws/closed.html', 'deploy/aws/counts.psql', 'scripts/restore_db.sh'} <= needed
    assert [n for n in sorted(needed) if not os.path.isfile(os.path.join(ROOT, n))] == []
    git = ['git', '-C', ROOT, '-c', 'core.excludesFile=/dev/null']
    if subprocess.run([*git, 'rev-parse', '--git-dir'], capture_output=True).returncode:
        pytest.skip('not running from a git checkout')
    kept_out = subprocess.run([*git, 'check-ignore', '--no-index', *sorted(needed)], capture_output=True, text=True)
    assert kept_out.stdout.split() == []


def test_a_practice_package_never_replaces_the_real_portal(world):
    assert world.move('move')[0] == 0
    before = world.settings()
    code, google, amazon_code, amazon = world.move('practice', typed_here='yes\n')
    assert code != 0 and amazon_code != 0 and world.settings() == before
    assert "can't take its place" in amazon


# ── The receiver ─────────────────────────────────────────────────────────────

@pytest.fixture
def receiver(tmp_path):
    with socket.socket() as s:
        s.bind(('127.0.0.1', 0))
        port = s.getsockname()[1]
    child = subprocess.Popen([sys.executable, os.path.join(AWS_DIR, 'receive.py')], stderr=subprocess.DEVNULL,
                             env={**os.environ, 'MOVE_CODE': 'RIGHT-CODE-0123', 'MOVE_FOLDER': str(tmp_path),
                                  'MOVE_PORT': str(port)})

    def ask(path, method='GET', body=None, code='RIGHT-CODE-0123', **headers):
        import http.client
        conn = http.client.HTTPConnection('127.0.0.1', port, timeout=20)
        try:
            conn.request(method, path, body, {'X-Move-Code': code, **{k.replace('_', '-'): v for k, v in headers.items()}})
            answer = conn.getresponse()
            return answer.status, answer.read().decode().strip()
        finally:
            conn.close()
    for _ in range(100):
        try:
            assert ask('/move-in/ready') == (200, 'ready')
            break
        except OSError:
            time.sleep(0.1)
    yield ask
    child.terminate()
    child.wait()


def _sum(data):
    import hashlib
    return hashlib.sha256(data).hexdigest()


def test_the_receiver_takes_one_whole_package_and_only_with_the_code(receiver, tmp_path):
    body = b'x' * 3_000_000
    assert receiver('/move-in/package', 'PUT', b'small', code='WRONG', X_Package_Sha256=_sum(b'small'))[0] == 403
    assert receiver('/move-in/package', 'PUT', body, X_Package_Sha256=_sum(b'other'))[0] == 400
    assert os.listdir(tmp_path) == []
    assert receiver('/move-in/package', 'PUT', body, X_Package_Sha256=_sum(body)) == (200, 'received')
    assert (tmp_path / 'package.tar').read_bytes() == body
    assert receiver('/move-in/package', 'PUT', b'second', X_Package_Sha256=_sum(b'second'))[0] == 409
    assert receiver('/anything')[0] == 404


def test_the_receiver_takes_the_files_once_then_the_rest_once_and_no_third(receiver, tmp_path):
    def send(name, body):
        return receiver('/move-in/' + name, 'PUT', body, X_Package_Sha256=_sum(body))[0]
    assert receiver('/move-in/files', 'PUT', b'x', code='WRONG', X_Package_Sha256=_sum(b'x'))[0] == 403
    assert send('files', b'pictures') == 200 and send('files', b'others') == 409
    assert receiver('/move-in/ready')[0] == 409      # a code that is half used starts nothing new
    assert send('package', b'the rest') == 200
    assert [send(name, b'a third') for name in ('package', 'files')] == [409, 409]
    assert sorted(os.listdir(tmp_path)) == ['files.tar', 'package.tar']
    assert (tmp_path / 'files.tar').read_bytes() == b'pictures' and (tmp_path / 'package.tar').read_bytes() == b'the rest'
    (tmp_path / 'files.tar').unlink()
    assert send('files', b'too late') == 409


def test_the_receiver_tells_how_it_goes_and_notes_that_it_was_heard(receiver, tmp_path):
    assert receiver('/move-in/status') == (200, 'waiting')
    (tmp_path / 'status').write_text('working Copying the files\n')
    assert receiver('/move-in/status')[1] == 'working Copying the files' and not (tmp_path / 'heard').exists()
    (tmp_path / 'status').write_text('done https://x\n')
    assert receiver('/move-in/status')[1] == 'done https://x' and (tmp_path / 'heard').exists()


def test_the_receiver_stops_listening_to_someone_guessing(receiver):
    for _ in range(20):
        assert receiver('/move-in/ready', code='guess')[0] == 403
    assert receiver('/move-in/ready')[0] == 403      # not even the right code: start again


def test_a_visit_without_a_code_is_not_a_guess(receiver):
    """UPG-788: a check from outside asked every few seconds without a code, and
    after 20 of those the right code was refused too."""
    for _ in range(30):
        assert receiver('/move-in/ready', code='') == (403, 'That code is not right.')
    assert receiver('/move-in/ready') == (200, 'ready')


def test_guessing_after_the_package_came_does_not_hide_how_it_ended(receiver, tmp_path):
    body = b'x' * 1000
    assert receiver('/move-in/package', 'PUT', body, X_Package_Sha256=_sum(body)) == (200, 'received')
    for _ in range(25):
        assert receiver('/move-in/status', code='guess')[0] == 403
    (tmp_path / 'status').write_text('done https://x\n')
    assert receiver('/move-in/status') == (200, 'done https://x') and (tmp_path / 'heard').exists()


# ── With real databases ──────────────────────────────────────────────────────

class FakeS3(BaseHTTPRequestHandler):
    def do_PUT(self):
        body = self.rfile.read(int(self.headers['Content-Length']))
        self.server.files[urlsplit(self.path).path] = (self.headers.get('x-amz-acl', 'private'), body)
        self.send_response(200)
        self.send_header('ETag', '"1"')
        self.send_header('Content-Length', '0')
        self.end_headers()

    def log_message(self, *args):
        pass


@pytest.fixture
def s3():
    server = ThreadingHTTPServer(('127.0.0.1', 0), FakeS3)
    server.files = {}
    server.url = f'http://127.0.0.1:{server.server_port}'
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield server
    server.shutdown()


@pytest.fixture
def old_database():
    """A portal's database at Google Cloud, with a picture's address in it."""
    from sqlalchemy import create_engine, text
    from sqlalchemy.engine import make_url
    name = f'old_portal_{os.getpid()}'
    server = make_url(PG).set(drivername='postgresql+psycopg2')
    maker = create_engine(server, isolation_level='AUTOCOMMIT')
    with maker.connect() as c:
        known = {r[0] for r in c.execute(text('select datname from pg_database'))}
        c.execute(text(f'CREATE DATABASE {name}'))
    url = server.set(database=name)
    env = {**os.environ, 'DATABASE_URL': url.set(drivername='postgresql').render_as_string(hide_password=False)}
    done = subprocess.run([sys.executable, '-m', 'alembic', 'upgrade', 'head'], cwd=ROOT, env=env, capture_output=True, text=True)
    assert done.returncode == 0, done.stderr[-2000:]
    engine = create_engine(url)
    with engine.begin() as c:
        c.execute(text("INSERT INTO audit_log (id, \"actorEmail\", action, detail, \"createdAt\") VALUES "
                       "(gen_random_uuid(), 'a@example.edu', 'upload', :d, now())"), {'d': OLD_FILES + 'avatars/a%20b.png'})
        c.execute(text('CREATE TABLE people_note (id int primary key, about text, card json)'))
        c.execute(text('INSERT INTO people_note VALUES (1, :a, CAST(:j AS json)), (2, :b, NULL), (3, NULL, NULL)'),
                  {'a': OLD_FILES + 'avatars/a%20b.png', 'b': f'See {OTHER_OLD_URL}/verify/9 and {OLD_URL}/events',
                   'j': json.dumps({'photo': OLD_FILES + 'avatars/a%20b.png', 'gone': OLD_FILES + 'avatars/lost.png'})})
    engine.dispose()
    yield name, server, maker
    with maker.connect() as c:
        for (made,) in c.execute(text('select datname from pg_database')).all():
            if made not in known and (made == name or re.fullmatch(r'saptha_\d{14}', made)):
                c.execute(text(f'DROP DATABASE IF EXISTS {made} WITH (FORCE)'))
    maker.dispose()


@on_postgres
def test_the_data_the_files_and_the_stored_addresses_arrive(tmp_path, s3, old_database, monkeypatch):
    from sqlalchemy import create_engine, text
    name, server, _ = old_database
    monkeypatch.setenv('OLD_DB', name)
    port = server.port or 5432
    who = server.username + (f':{server.password}' if server.password else '')
    world = World(tmp_path, s3.url, f'postgresql://{who}@{server.host}:{port}/')
    code, google, amazon_code, amazon = world.move('move')
    assert (code, amazon_code) == (0, 0), google + amazon
    assert 'tables hold the same number of records as before' in amazon
    # only the picture people see is public; the certificate is private; old backups stay behind
    assert s3.files['/new-files/avatars/a%20b.png'] == ('public-read', b'picture')
    assert s3.files['/new-files/certificates/c1.pdf'] == ('private', b'private paper')
    assert len(s3.files) == 2
    new = create_engine(server.set(database=world.settings()['DATABASE_URL'].rsplit('/', 1)[1]))
    with new.connect() as c:
        rows = c.execute(text('SELECT about, card FROM people_note ORDER BY id')).all()
        kept = c.execute(text("SELECT detail FROM audit_log WHERE action = 'upload'")).scalar()
    new.dispose()
    assert rows[0][0] == f'{s3.url}/new-files/avatars/a%20b.png' and rows[0][1]['photo'] == rows[0][0]
    assert rows[1] == (f'See https://{NEW}/verify/9 and https://{NEW}/events', None) and rows[2] == (None, None)
    assert kept == OLD_FILES + 'avatars/a%20b.png'                      # history is left as it was written
    assert '1 picture(s) the portal shows were not in the old storage either' in amazon


# ── A practice copy reaches nobody ───────────────────────────────────────────

@pytest.fixture
def practice(monkeypatch):
    monkeypatch.setenv('PRACTICE_COPY', 'true')


def test_a_practice_copy_says_so_on_every_page(client, practice):
    html = client.get('/').get_data(as_text=True)
    assert 'data-practice-banner' in html and 'no email goes out' in html
    assert 'data-practice-banner' in client.get('/login').get_data(as_text=True)


def test_the_real_portal_shows_no_practice_banner(client):
    assert 'data-practice-banner' not in client.get('/').get_data(as_text=True)


def test_a_practice_copy_sends_no_email_push_or_whatsapp(practice, monkeypatch):
    import services_push
    import services_whatsapp
    import utils_email
    for way in ('_send_via_brevo', '_send_via_brevo_backup', '_send_via_resend', '_send_via_gmail'):
        monkeypatch.setattr(utils_email, way, lambda *a, **k: pytest.fail('it was sent'))
    monkeypatch.setenv('BREVO_API_KEY', 'x')
    monkeypatch.setenv('MAIL_USER', 'a@example.edu')
    monkeypatch.setenv('MAIL_PASS', uuid.uuid4().hex)        # made up when the test runs (UPG-93)
    assert utils_email._send('student@example.edu', 'Hello', '<p>Hi</p>') is True
    monkeypatch.setattr(services_push, 'public_key', lambda: 'x')
    monkeypatch.setenv('VAPID_PRIVATE_KEY', 'x')
    monkeypatch.setattr(services_whatsapp, 'configured', lambda: True)
    assert not services_push.configured() and not services_whatsapp.enabled()


def test_a_practice_copy_runs_no_scheduled_job(client, practice, monkeypatch):
    import routes_cron
    monkeypatch.setenv('CRON_SECRET', 'c' * 24)
    monkeypatch.setitem(routes_cron.JOBS, 'reminders', lambda: pytest.fail('it ran'))
    answer = client.post('/internal/cron/reminders', headers={'X-Cron-Secret': 'c' * 24})
    assert answer.status_code == 200 and 'practice' in answer.get_json()['result']


def test_a_practice_copy_starts_without_mail_settings_and_the_real_one_does_not():
    import config
    env = {'FLASK_ENV': 'production', 'BASE_URL': 'https://x.example.edu', 'CRON_SECRET': 'c' * 24}
    real = [p for p in config.production_problems(env) if 'MAIL' in p.upper()]
    copy = [p for p in config.production_problems({**env, 'PRACTICE_COPY': 'true'}) if 'MAIL' in p.upper()]
    assert real and copy == []
