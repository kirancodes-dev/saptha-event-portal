"""
tests/test_aws_setup.py — UPG-764: the portal's Amazon setup (deploy/aws).

Both scripts run for real, with stand-ins for `aws`, `docker`, `curl`,
`pg_dump` and the rest first on PATH, so nothing is made and nothing is sent.
"""
import os
import re
import stat
import subprocess
import sys

import pytest

import config
import routes_cron

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
AWS_DIR = os.path.join(ROOT, 'deploy', 'aws')

# Every stand-in writes its arguments down, then answers from the case below.
STUB = '''#!/bin/bash
printf '%s' "$(basename "$0")" >> "$CALLS"; for a in "$@"; do printf ' %s' "${a//$'\\n'/;}" >> "$CALLS"; done; echo >> "$CALLS"
args=" $* "
'''
ANSWERS = {
    'aws': r'''
case "$args" in
  *" configure get region "*) echo ap-south-1 ;;
  *" sts get-caller-identity "*) [ -z "${SIGNED_OUT:-}" ] || exit 255 ;;
  *" get-account-plan-state "*) echo "FREE 100.0 2027-06-21" ;;
  *" get-bundles "*) echo 12.0 ;;
  *" get-bucket-bundles "*) echo 1.0 ;;
  *" get-instances "*) echo "${HAVE_SERVER:-None}" ;;
  *" get-buckets "*) echo "${HAVE_BUCKET:-None}" ;;
  *" get-instance-state "*) echo running ;;
  *" get-static-ips "*) echo "${HAVE_IP:-None}" ;;
  *staticIp.attachedTo*) echo "${ATTACHED:-None}" ;;
  *staticIp.ipAddress*) echo 203.0.113.7 ;;
  *" s3 ls "*) printf '2026-12-22 20:30:00 9 saptha-20261222T203000Z.dump\n2026-12-23 20:30:00 9 saptha-20261223T203000Z.dump\n' ;;
esac''',
    'docker': r'''
[ "$1" = compose ] && { [ -z "${SUPER_ADMIN_PASS:-}" ] || echo "pass-in-environment" >> "$CALLS"; }
case "$args" in *" init_superadmin.py "*) [ "${SUPER_ADMIN_PASS:-}" != "refused-by-app" ] || exit 1 ;; esac
case "$args" in *" init_superadmin.py "*" --list "*) echo "a line the portal logs"; for a in ${ADMINS-admin@example.edu}; do echo "Super Admin account: $a"; done ;; esac
[ -z "${REAL_PORTAL:-}" ] || case "$args" in *" init_superadmin.py "*)
  while [ "$1" != init_superadmin.py ]; do shift; done; cd "$REAL_PORTAL"; exec "$PORTAL_PYTHON" "$@" ;; esac
case "$args" in *" caddy validate "*) [ -z "${BAD_CADDYFILE:-}" ] || { echo "Error: unrecognized directive: revese_proxy"; exit 1; } ;; esac''',
    'curl': r'''
for a in "$@"; do case "$a" in @/dev/fd/*) echo "header $(cat "${a#@}")" >> "$CALLS" ;; esac; done
case "$args" in
  *raw.githubusercontent.com*) [ -z "${NOT_PUSHED:-}" ] || exit 22 ;;
  *api/token*) [ -z "${NO_ADDRESS:-}" ] || exit 28; echo a-token ;;
  *public-ipv4*) [ -z "${NO_ADDRESS:-}" ] || exit 7; echo 203.0.113.7 ;;
esac''',
    'pg_dump': 'for a in "$@"; do case "$a" in --file=*) echo dump > "${a#--file=}" ;; esac; done',
    'pg_restore': '', 'psql': 'echo 0', 'git': r'case "$args" in *rev-parse*) echo abc1234 ;; esac', 'sleep': '',
}


@pytest.fixture
def box(tmp_path):
    """run(script, *args, typed='', **env) → (exit code, everything printed, the calls made)."""
    bin_dir, home = tmp_path / 'bin', tmp_path / 'home'
    bin_dir.mkdir()
    (home / 'app').mkdir(parents=True)
    for part in ('deploy', 'scripts'):
        os.symlink(os.path.join(ROOT, part), home / 'app' / part)
    (home / 'server.conf').write_text('BUCKET=saptha-portal-files-0a1b\nREGION=ap-south-1\nREF=a-branch\n')
    (home / 'installed').write_text('')
    calls = tmp_path / 'calls'
    for name, body in ANSWERS.items():
        path = bin_dir / name
        path.write_text(STUB + body + '\n')
        path.chmod(0o755)

    def run(script, *args, typed='', **env):
        calls.write_text('')
        done = subprocess.run(
            ['bash', os.path.join(AWS_DIR, script), *args], input=typed, capture_output=True, text=True, timeout=60,
            env={'PATH': f'{bin_dir}:/usr/bin:/bin', 'CALLS': str(calls), 'HOME': str(tmp_path),
                 'SAPTHA_HOME': str(home), 'SAPTHA_CRON_FILE': str(tmp_path / 'cron'), 'SAPTHA_WAIT_TRIES': '1',
                 'TMPDIR': str(tmp_path), **env})
        return done.returncode, done.stdout + done.stderr, calls.read_text()
    run.home, run.cron = home, tmp_path / 'cron'
    return run


def _settings(home):
    lines = (home / 'env').read_text().splitlines()
    pairs = [re.fullmatch(r"([A-Z][A-Z0-9_]*)='([^']*)'", line) for line in lines]
    assert all(pairs), lines
    names = [m.group(1) for m in pairs]
    assert len(names) == len(set(names))
    return {m.group(1): m.group(2) for m in pairs}


PASSWORD = 'Long-enough-Pa55'
# address, email, Brevo key, sender, then the password twice
FIRST = f'\nadmin@example.edu\nbrevo-$key"1\nevents@example.edu\n{PASSWORD}\n{PASSWORD}\n'


# ── The server's own command ─────────────────────────────────────────────────

def test_setup_writes_settings_the_portal_accepts_and_starts_it(box):
    code, out, calls = box('saptha', 'setup', typed=FIRST)
    assert code == 0, out
    env = _settings(box.home)
    assert config.production_problems(env) == []
    assert env['BASE_URL'] == 'https://203-0-113-7.sslip.io' and env['FORCE_HTTPS'] == 'true'
    assert env['BREVO_API_KEY'] == 'brevo-$key"1'        # kept exactly as typed
    assert (env['STORAGE_TYPE'], env['AWS_STORAGE_BUCKET_NAME'], env['AWS_DEFAULT_REGION']) == (
        's3', 'saptha-portal-files-0a1b', 'ap-south-1')
    assert 'AWS_ACCESS_KEY_ID' not in env                # the server's own access, no keys to keep
    assert stat.S_IMODE(os.stat(box.home / 'env').st_mode) == 0o600
    # build, then the database, its changes, and only then the new version
    steps = [calls.index(s) for s in ('build web', 'up -d --wait db', 'alembic upgrade head',
                                      'up -d --remove-orphans', 'health/ready', 'init_superadmin.py')]
    assert steps == sorted(steps)
    # both keys are shown to be saved: a backup can't be read in full without SECRET_KEY
    assert env['MASTER_SECRET_KEY'] in out and env['SECRET_KEY'] in out and env['BASE_URL'] in out
    assert box('saptha', 'keys')[1].count(env['SECRET_KEY']) == 1


def test_no_typed_secret_reaches_a_command_line_or_the_password_a_file(box):
    _, out, calls = box('saptha', 'setup', typed=FIRST)
    assert 'pass-in-environment' in calls                # it was handed over, but not as an argument
    assert PASSWORD not in calls and PASSWORD not in out and 'brevo-$key' not in calls + out
    assert PASSWORD not in (box.home / 'env').read_text()


def test_a_new_super_admin_password_is_asked_for_until_it_can_be_used_and_never_shown(box):
    """UPG-797: `saptha admin`."""
    box('saptha', 'setup', typed=FIRST)
    before = (box.home / 'env').read_text()
    new = 'A-brand-new-Pa55'
    code, out, calls = box('saptha', 'admin', typed=(
        f'short\nrefused-by-app\nrefused-by-app\n{new}\nnot-the-same-one\n{new}\n{new}\n'))
    assert code == 0, out
    assert out.index('  admin@example.edu') < out.index('Too short') < out.index('not accepted') < out.index('not the same')
    assert 'DONE. admin@example.edu' in out and f"{_settings(box.home)['BASE_URL']}/login" in out
    assert 'sudo saptha keys' in out and 'a line the portal logs' not in out
    assert 'pass-in-environment' in calls and calls.count('--reset') == 2      # the refused one, then the good one
    for typed in (new, 'refused-by-app', 'not-the-same-one'):
        assert typed not in out + calls
        assert not [p for p in box.home.parent.rglob('*') if p.is_file() and typed in p.read_text(errors='ignore')
                    and p.parent.name != 'bin']
    assert (box.home / 'env').read_text() == before


def test_the_super_admin_command_can_be_left_and_asks_which_account(box):
    box('saptha', 'setup', typed=FIRST)
    code, out, calls = box('saptha', 'admin', typed='\n')
    assert code == 0 and 'Nothing was changed' in out and '--reset' not in calls and 'DONE' not in out
    two = {'ADMINS': 'admin@example.edu second@example.edu'}
    code, out, calls = box('saptha', 'admin', typed=f'Second@example.edu\n{PASSWORD}\n{PASSWORD}\n', **two)
    assert code == 0 and 'DONE. second@example.edu' in out and calls.count('--reset') == 1, out
    code, out, calls = box('saptha', 'admin', typed='someone@example.edu\n', **two)
    assert code == 1 and "isn't one of them" in out and '--reset' not in calls
    code, out, calls = box('saptha', 'admin', ADMINS='')
    assert code == 1 and 'no Super Admin account' in out and '--reset' not in calls


def test_the_new_password_signs_in_the_old_one_does_not_and_nothing_else_changes(box, app):
    """The command, the real init_superadmin.py and the real sign-in, on one database."""
    from werkzeug.security import generate_password_hash
    from models import db
    email, new = 'lost.password@example.edu', 'A-brand-new-Pa55'
    box('saptha', 'setup', typed=FIRST)
    ref = db.collection('users').document(email)
    ref.set({'email': email, 'name': 'Prof. A. Name', 'role': 'SuperAdmin', 'category': 'All', 'phone': '9000000000',
             'password': generate_password_hash(PASSWORD, method='pbkdf2:sha256'), 'is_active': True,
             'created_at': '2026-01-02 03:04:05', 'needs_password_reset': False})
    before = ref.get().to_dict()

    def signs_in(password):
        with app.test_client() as browser:
            browser.post('/login', data={'email': email, 'password': password, 'role': 'SuperAdmin',
                                         'master_key': os.environ.get('MASTER_SECRET_KEY', '')})
            with browser.session_transaction() as kept:
                return kept.get('user_id') == email
    # the test database, and none of a developer's own settings from .env
    real = {**{k: v for k, v in os.environ.items() if k not in ('PATH', 'HOME', 'TMPDIR')},
            'REAL_PORTAL': ROOT, 'PORTAL_PYTHON': sys.executable, 'ADMINS': ''}
    others = [d.id for role in ('SuperAdmin', 'Super Admin') for d in db.collection('users').where('role', '==', role).stream()
              if d.id != email]
    which = f'{email}\n' if others else ''              # asked only when there are more
    try:
        assert signs_in(PASSWORD)
        code, out, _ = box('saptha', 'admin', typed=f'{which}{new}\n{new}\n', **real)
        assert code == 0 and f'  {email}\n' in out and 'DONE' in out, out
        assert signs_in(new) and not signs_in(PASSWORD)
        after = ref.get().to_dict()
        # the password (kept under both its names) and the database's own "last changed"
        changed = {k for k in before.keys() | after.keys() if before.get(k) != after.get(k)}
        assert changed - {'password_hash', 'updatedAt'} == {'password'}
        # an account that isn't a Super Admin's is left alone
        ref.update({'role': 'SPOC'})
        done = subprocess.run([sys.executable, 'init_superadmin.py', '--reset'], cwd=ROOT, capture_output=True, text=True,
                              timeout=60, env={**os.environ, 'SUPER_ADMIN_EMAIL': email, 'SUPER_ADMIN_PASS': PASSWORD})
        assert done.returncode == 1 and 'not a Super Admin' in done.stdout, done.stdout + done.stderr
        assert ref.get().to_dict()['password'] == after['password']
    finally:
        ref.delete()


def test_the_key_of_the_digital_badges_is_made_once_also_for_a_portal_that_runs_already(box, monkeypatch):
    """UPG-823: an update brings it by itself, and it never changes after that."""
    import services_certificate_badge as badge
    box('saptha', 'setup', typed=FIRST)
    env = box.home / 'env'
    first = _settings(box.home)['BADGE_SIGNING_KEY']
    monkeypatch.setenv(badge.SETTING, first)
    assert badge.problem() == ''
    code, out, calls = box('saptha', 'start')
    assert code == 0 and _settings(box.home)['BADGE_SIGNING_KEY'] == first

    # set up before badges existed
    env.write_text(''.join(line for line in env.read_text().splitlines(True) if not line.startswith('BADGE_SIGNING_KEY=')))
    code, out, calls = box('saptha', 'start')
    new = _settings(box.home)['BADGE_SIGNING_KEY']
    monkeypatch.setenv(badge.SETTING, new)
    assert code == 0 and badge.problem() == '' and new != first
    assert new[:60] not in out + calls and first[:60] not in out + calls       # never shown, never an argument
    assert stat.S_IMODE(os.stat(env).st_mode) == 0o600


def test_setup_again_keeps_the_secrets_and_the_database(box):
    box('saptha', 'setup', typed=FIRST)
    before = _settings(box.home)
    # own domain, same email, mail unchanged, no new password
    code, out, _ = box('saptha', 'setup', typed='https://events.example.edu/\n\n\n\n')
    assert code == 0, out
    after = _settings(box.home)
    changed = {k for k in before.keys() | after.keys() if before.get(k) != after.get(k)}
    assert changed == {'SITE_DOMAIN', 'BASE_URL'} and after['BASE_URL'] == 'https://events.example.edu'


def test_setup_with_gmail_and_a_password_the_portal_refuses(box):
    code, out, _ = box('saptha', 'setup', typed=(
        '\nadmin@example.edu\n\nevents@gmail.com\nabcd efgh ijkl mnop\n'
        f'short\nrefused-by-app\nrefused-by-app\n{PASSWORD}\nnot-the-same-one\n{PASSWORD}\n{PASSWORD}\n'))
    assert code == 0, out
    env = _settings(box.home)
    assert (env['MAIL_USER'], env['MAIL_FROM'], env['MAIL_PASS']) == (
        'events@gmail.com', 'events@gmail.com', 'abcdefghijklmnop')
    assert config.production_problems(env) == []
    assert 'Too short' in out and 'not accepted' in out and 'not the same' in out


def test_setup_asks_for_the_address_when_the_server_cannot_read_its_own(box):
    code, out, _ = box('saptha', 'setup', typed='events.example.edu\n' + FIRST[1:], NO_ADDRESS='1')
    assert code == 0 and _settings(box.home)['BASE_URL'] == 'https://events.example.edu', out
    (box.home / 'env').unlink()
    code, out, calls = box('saptha', 'setup', typed=FIRST, NO_ADDRESS='1')
    assert code == 1 and "isn't a web address" in out and 'docker' not in calls


def test_setup_stops_without_email_and_nothing_starts(box):
    code, out, calls = box('saptha', 'setup', typed='\nadmin@example.edu\n\n\n')
    assert code == 1 and "can't run without a way to send email" in out
    assert 'docker' not in calls


def test_every_scheduled_job_is_called_with_the_secret_out_of_sight(box):
    box('saptha', 'setup', typed=FIRST)
    lines = [l for l in box.cron.read_text().splitlines() if ' root ' in l]
    jobs = re.findall(r'saptha cron (\w+)', '\n'.join(lines))
    assert sorted(jobs) == sorted(routes_cron.JOBS)
    assert sum('saptha backup' in l for l in lines) == 1
    assert all(re.match(r'(\S+\s+){5}root  saptha ', l) and l.endswith('| logger -t saptha') for l in lines)
    code, out, calls = box('saptha', 'cron', 'reminders')
    assert code == 0, out
    secret = _settings(box.home)['CRON_SECRET']
    curl = next(l for l in calls.splitlines() if l.startswith('curl'))
    assert curl.endswith('http://127.0.0.1:8080/internal/cron/reminders') and secret not in curl
    assert f'header X-Cron-Secret: {secret}' in calls


def test_the_backup_goes_to_the_private_part_of_the_bucket(box):
    box('saptha', 'setup', typed=FIRST)
    code, out, calls = box('saptha', 'backup')
    assert code == 0, out
    assert re.search(r'^pg_dump .*@127\.0\.0\.1:5432/saptha$', calls, re.M)
    upload = next(l for l in calls.splitlines() if l.startswith('aws s3 cp'))
    assert 's3://saptha-portal-files-0a1b/backups/saptha-' in upload and 'public' not in upload
    code, out, _ = box('saptha', 'backups')
    assert out.split() == ['saptha-20261222T203000Z.dump', 'saptha-20261223T203000Z.dump']


def test_a_restore_keeps_the_database_it_replaces(box):
    box('saptha', 'setup', typed=FIRST)
    before = _settings(box.home)['DATABASE_URL']
    code, out, calls = box('saptha', 'restore', 'latest', typed='no\n')
    assert code == 1 and 'nothing was changed' in out and 'docker' not in calls
    assert _settings(box.home)['DATABASE_URL'] == before
    code, out, calls = box('saptha', 'restore', 'latest', typed='yes\n')
    assert code == 0, out
    after = _settings(box.home)['DATABASE_URL']
    assert after != before and re.fullmatch(r'saptha_\d{14}', after.rsplit('/', 1)[1])
    assert 'backups/saptha-20261223T203000Z.dump' in calls and 'dropdb' not in calls
    assert calls.index('createdb') < calls.index('alembic upgrade head') < calls.index('up -d')


def test_an_update_saves_the_database_first(box):
    box('saptha', 'setup', typed=FIRST)
    code, out, calls = box('saptha', 'update')
    assert code == 0, out
    assert calls.index('pg_dump') < calls.index('fetch --depth 1 origin a-branch') < calls.index('build web')
    assert 'to go back' in out


def test_changing_one_setting(box):
    box('saptha', 'setup', typed=FIRST)
    code, out, calls = box('saptha', 'set', 'GEMINI_API_KEY', typed='a-new-key\n')
    assert code == 0 and _settings(box.home)['GEMINI_API_KEY'] == 'a-new-key'
    assert 'up -d' in calls and 'a-new-key' not in calls + out
    for name, why in (('DATABASE_URL', 'already running'), ('bad name', 'say which'), ('', 'say which')):
        code, out, _ = box('saptha', 'set', name, typed='x\n')
        assert code == 1 and why in out
    code, out, _ = box('saptha', 'set', 'GEMINI_API_KEY', typed="has'quote\n")
    assert code == 1 and _settings(box.home)['GEMINI_API_KEY'] == 'a-new-key'


# ── Every page at the public website's address (UPG-795) ─────────────────────

def test_the_website_becomes_the_portals_address_and_back(box):
    box('saptha', 'setup', typed=FIRST)
    before = _settings(box.home)
    code, out, calls = box('saptha', 'website', 'https://saptha.pages.example/')
    assert code == 0 and "The portal's address is now https://saptha.pages.example" in out, out
    now = _settings(box.home)
    assert (now['WEBSITE_DOMAIN'], now['BASE_URL'], now['DIRECT_ADDRESS']) == (
        'saptha.pages.example', 'https://saptha.pages.example', 'https://203-0-113-7.sslip.io')
    assert now['SITE_DOMAIN'] == before['SITE_DOMAIN'] and config.production_problems(now) == []
    assert calls.index('up -d') < calls.index('health/ready')
    out = box('saptha', 'status')[1]
    assert 'answers: https://saptha.pages.example' in out and 'its own address: https://203-0-113-7.sslip.io' in out
    # Setup again, with another address for the server: people keep using the website
    code, out, _ = box('saptha', 'setup', typed='events.example.edu\n\n\n\n')
    again = _settings(box.home)
    assert code == 0 and (again['BASE_URL'], again['DIRECT_ADDRESS']) == ('https://saptha.pages.example', 'https://events.example.edu'), out
    code, out, _ = box('saptha', 'website', 'off')
    after = _settings(box.home)
    assert code == 0 and after['BASE_URL'] == 'https://events.example.edu', out
    assert not after.get('WEBSITE_DOMAIN') and not after.get('DIRECT_ADDRESS')
    assert 'its own address' not in box('saptha', 'status')[1]


@pytest.mark.parametrize('typed', ['', 'portal', '203-0-113-7.sslip.io', 'a b.example', '.example.edu', 'a..example', 'x.example$(id)', '*.pages.dev'])
def test_a_website_that_is_no_address_changes_nothing(box, typed):
    box('saptha', 'setup', typed=FIRST)
    before = _settings(box.home)
    code, out, calls = box('saptha', 'website', typed)
    assert code == 1 and _settings(box.home) == before and 'up -d' not in calls, out


def test_a_mistake_in_the_front_doors_file_never_closes_the_portal(box):
    box('saptha', 'setup', typed=FIRST)
    code, out, calls = box('saptha', 'start', BAD_CADDYFILE='1')
    assert code == 1 and 'unrecognized directive' in out and 'still runs as it was' in out
    assert 'up -d --remove-orphans' not in calls and 'restart caddy' not in calls
    code, out, calls = box('saptha', 'start')
    assert code == 0 and calls.index('caddy validate') < calls.index('up -d --remove-orphans') < calls.index('restart caddy'), out


def test_commands_say_what_to_do_first(box):
    code, out, _ = box('saptha', 'status')
    assert code == 1 and 'sudo saptha setup' in out
    code, out, _ = box('saptha', 'help')
    assert code == 0 and all(f'saptha {c}' in out for c in ('setup', 'update', 'backup', 'restore', 'keys'))


# ── Making the server ────────────────────────────────────────────────────────

MAKES = ('create-', 'update-', 'put-', 'set-', 'allocate-', 'attach-', 'delete-')


def _made(calls):
    return [l for l in calls.splitlines() if l.startswith('aws lightsail ') and l.split()[2].startswith(MAKES)]


def test_nothing_is_made_before_a_yes(box):
    for typed, args in (('', ['--plan']), ('no\n', []), ('', [])):
        code, out, calls = box('create.sh', '--ref', 'a-branch', *args, typed=typed)
        assert _made(calls) == []
        assert 'USD 12.0 a month' in out and 'USD 1.0 a month' in out and 'FREE 100.0 2027-06-21' in out
        assert code == (0 if args else 1)


def test_it_stops_when_signed_out_or_not_pushed(box):
    code, out, calls = box('create.sh', '--ref', 'a-branch', '--yes', SIGNED_OUT='1')
    assert code == 1 and 'aws login --profile saptha' in out and _made(calls) == []
    code, out, calls = box('create.sh', '--ref', 'a-branch', '--yes', NOT_PUSHED='1')
    assert code == 1 and 'Push it first' in out and _made(calls) == []


def test_the_server_is_made_in_the_projects_region_and_closed_to_strangers(box):
    code, out, calls = box('create.sh', '--ref', 'a-branch', typed='yes\n')
    assert code == 0, out
    made = _made(calls)
    assert [m.split()[2] for m in made] == [
        'create-bucket', 'update-bucket', 'create-instances', 'put-instance-public-ports',
        'set-resource-access-for-bucket', 'update-instance-metadata-options', 'allocate-static-ip', 'attach-static-ip']
    assert all('--region ap-south-1 --profile saptha' in m for m in made)
    assert 'getObject=private' in made[1]
    server = made[2]
    assert '--availability-zone ap-south-1a' in server and '--bundle-id small_3_1' in server
    assert 'git clone --depth 1 --branch a-branch https://github.com/kirancodes-dev/saptha-event-portal' in server
    # the terminal only through the Lightsail page; the database and the portal's own port not at all
    ports = [p for p in made[3].split() if p.startswith('fromPort=')]
    assert [p.split(',')[0] for p in ports] == ['fromPort=80', 'fromPort=443', 'fromPort=443', 'fromPort=22']
    assert ports[-1].endswith('cidrListAliases=lightsail-connect')
    assert '--http-tokens required --http-put-response-hop-limit 2' in made[5]
    assert '203.0.113.7' in out and 'sudo saptha setup' in out


def test_the_first_start_tries_again_when_a_download_is_cut(box, tmp_path):
    """The fixed address is attached while the server downloads, which can cut a download."""
    asked = tmp_path / 'launch'
    aws = tmp_path / 'bin' / 'aws'
    aws.write_text(aws.read_text() + f'''
while [ $# -gt 0 ]; do [ "$1" != --user-data ] || printf '%s' "$2" > {asked}; shift; done\n''')
    assert box('create.sh', '--ref', 'a-branch', '--yes')[0] == 0
    server = tmp_path / 'server'
    launch = asked.read_text().replace('/opt/saptha', str(server))
    git = tmp_path / 'bin' / 'git'
    git.write_text(git.read_text() + f'''
[ -e {tmp_path}/cut ] || {{ touch {tmp_path}/cut; exit 128; }}
mkdir -p {server}/app/deploy/aws; echo 'touch {server}/installed' > {server}/app/deploy/aws/saptha\n''')
    apt = tmp_path / 'bin' / 'apt-get'
    apt.write_text('#!/bin/bash\n')
    apt.chmod(0o755)
    done = subprocess.run(['sh', '-c', launch], timeout=60, capture_output=True, text=True,
                          env={'PATH': f"{tmp_path / 'bin'}:/usr/bin:/bin", 'CALLS': str(tmp_path / 'calls')})
    assert done.returncode == 0, done.stderr
    assert (tmp_path / 'cut').exists() and (server / 'installed').exists()
    assert (server / 'server.conf').read_text().splitlines()[1:] == ['REGION=ap-south-1', 'REF=a-branch']


def test_a_new_bucket_that_is_not_ready_is_asked_again(box, tmp_path):
    """Amazon refuses a change to a bucket for some seconds after making it (2026-12-23)."""
    aws = tmp_path / 'bin' / 'aws'
    aws.write_text(aws.read_text() + f'''
case "$args" in *" update-bucket "*) echo x >> {tmp_path}/tries
  [ "$(wc -l < {tmp_path}/tries)" -gt "$READY_AFTER" ] || {{ echo "The bucket is being updated" >&2; exit 254; }} ;; esac\n''')
    code, out, calls = box('create.sh', '--ref', 'a-branch', '--yes', READY_AFTER='2')
    assert code == 0, out
    assert calls.count('update-bucket') == 3 and calls.count('sleep 5') == 2 and 'create-instances' in calls
    (tmp_path / 'tries').unlink()
    code, out, calls = box('create.sh', '--ref', 'a-branch', '--yes', READY_AFTER='99')
    assert code == 1 and 'The bucket is being updated' in out and 'create-instances' not in calls
    assert calls.count('update-bucket') == 12


def test_running_it_again_makes_no_second_server(box):
    code, out, calls = box('create.sh', '--ref', 'a-branch', '--yes', HAVE_SERVER='saptha-portal',
                           HAVE_BUCKET='saptha-portal-files-0a1b', HAVE_IP='saptha-portal-ip', ATTACHED='saptha-portal')
    assert code == 0 and out.count('already there') == 2
    assert not any(m.split()[2].startswith(('create-', 'allocate-', 'attach-')) for m in _made(calls))


# ── The files the server uses ────────────────────────────────────────────────

def _read(name):
    with open(os.path.join(AWS_DIR, name), encoding='utf-8') as fh:
        return fh.read()


def test_only_the_web_ports_are_open_and_addresses_stay_out_of_the_logs():
    published = re.findall(r'^\s+- "([\d.:]+(?:/udp)?)"', _read('docker-compose.yml'), re.M)
    assert sorted(published) == ['127.0.0.1:5432:5432', '127.0.0.1:8080:8080', '443:443', '443:443/udp', '80:80']
    caddy = _read('Caddyfile')
    assert 'reverse_proxy web:8080' in caddy and 'request>uri delete' in caddy
    assert 'event-stream' not in re.sub(r'#.*', '', caddy)   # live scores are never held back to be compressed
    assert caddy.count('{') == caddy.count('}')


def test_no_secret_is_in_the_setup_files_and_the_guide_names_every_command():
    for name in os.listdir(AWS_DIR):
        assert not re.search(r'AKIA[0-9A-Z]{16}|xkeysib-|\b[0-9]{12}\b', _read(name)), name
    with open(os.path.join(ROOT, 'docs', 'DEPLOY_AWS.md'), encoding='utf-8') as fh:
        guide = fh.read()
    for command in re.findall(r'^#   (sudo saptha [\w-]+)', _read('saptha'), re.M):
        assert command in guide, command
