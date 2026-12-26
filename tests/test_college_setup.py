"""
tests/test_college_setup.py — UPG-767: the portal's files for the college's own
server (deploy/college). There is no Docker here, so compose.portal.yml is read
the way Compose reads it, and the commands inside it run with stand-ins.
"""
import os
import re
import subprocess

import pytest
import yaml

import config

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
COLLEGE = os.path.join(ROOT, 'deploy', 'college')
TEXT = open(os.path.join(COLLEGE, 'compose.portal.yml'), encoding='utf-8').read()
EXAMPLE = open(os.path.join(COLLEGE, 'settings.example'), encoding='utf-8').read()
GUIDE = open(os.path.join(ROOT, 'docs', 'DEPLOY_COLLEGE.md'), encoding='utf-8').read()
PORTAL = ('web', 'worker', 'beat')

SETTINGS = {
    'PORTAL_SETTINGS': '/etc/saptha/stage.env', 'PORTAL_VERSION': 'abc1234', 'PORTAL_PORT': '8081',
    'BASE_URL': 'https://portal.example.edu', 'POSTGRES_PASSWORD': 'a1' * 32, 'REDIS_PASSWORD': 'b2' * 32,
    'SECRET_KEY': 'c3' * 32, 'JWT_SECRET_KEY': 'd4' * 32, 'MASTER_SECRET_KEY': 'e5' * 32,
    'MAIL_FROM': 'portal@example.edu', 'BREVO_API_KEY': 'made-up', 'AWS_STORAGE_BUCKET_NAME': 'a-bucket',
    'AWS_DEFAULT_REGION': 'ap-south-1', 'AWS_ACCESS_KEY_ID': 'made-up', 'AWS_SECRET_ACCESS_KEY': 'made-up',
}


class Missing(Exception):
    pass


def _filled(text, settings):
    """${NAME}, ${NAME:-default} and ${NAME:?why} as Compose fills them in; $$ is a $."""
    def one(m):
        if m.group(0) == '$$':
            return '$'
        name, rule, rest = m.group(1), m.group(2), m.group(3)
        if settings.get(name):
            return settings[name]
        if rule == ':?':
            raise Missing(name)
        return rest if rule == ':-' else ''
    return re.sub(r'\$\$|\$\{(\w+)(?:(:[-?])([^}]*))?\}', one, text)


def _compose(**changed):
    without_comments = re.sub(r'(?m)^\s*#.*$', '', TEXT)
    return yaml.safe_load(_filled(without_comments, {**SETTINGS, **changed}))


# ── What can be reached ───────────────────────────────────

def test_only_the_website_can_be_reached_and_only_from_the_server_itself():
    c = _compose()
    assert set(c['services']) == {'web', 'worker', 'beat', 'db', 'redis'}
    assert {n: s['ports'] for n, s in c['services'].items() if 'ports' in s} == {'web': ['127.0.0.1:8081:8080']}
    assert _compose(PORTAL_PORT='')['services']['web']['ports'] == ['127.0.0.1:8080:8080']
    assert not any('network_mode' in s or 'privileged' in s for s in c['services'].values())
    assert c['networks']['private'] == {'internal': True}
    for store in ('db', 'redis'):                               # no way out of, or into, the two stores
        assert c['services'][store]['networks'] == ['private']


def test_a_test_copy_and_the_real_one_share_nothing():
    """Compose puts the -p name before every network, volume and container, unless one is given a name of its own."""
    c = _compose()
    assert not any('container_name' in s for s in c['services'].values())
    assert set(c['volumes']) == {'pgdata', 'redisdata'} and not any(c['volumes'].values())
    assert not any((n or {}).get('name') or (n or {}).get('external') for n in c['networks'].values())


# ── One version, the same work as the developer's setup ───

def test_the_website_the_worker_and_the_scheduler_run_one_version_made_here_once():
    services = _compose()['services']
    assert {services[n]['image'] for n in PORTAL} == {'saptha-portal:abc1234'}
    assert {services[n]['pull_policy'] for n in PORTAL} == {'never'}
    assert [n for n in services if 'build' in services[n]] == ['web']
    context = os.path.normpath(os.path.join(COLLEGE, services['web']['build']))
    assert context == ROOT and os.path.isfile(os.path.join(context, 'Dockerfile'))
    assert services['db']['image'] == 'postgres:16-alpine' and services['redis']['image'] == 'redis:7-alpine'


def test_the_queues_and_commands_are_the_developers_ones():
    with open(os.path.join(ROOT, 'docker-compose.yml'), encoding='utf-8') as f:
        theirs = yaml.safe_load(f)['services']
    ours = _compose()['services']
    for name in ('worker', 'beat'):
        assert ours[name]['command'] == theirs[name]['command']
    queues = ours['worker']['command'].rsplit('-Q ', 1)[1].split(',')
    import celery_app
    celery_app.celery.loader.import_default_modules()
    used = {getattr(t, 'queue', None) or 'default' for n, t in celery_app.celery.tasks.items() if n.startswith('tasks.')}
    assert used <= set(queues)                                 # no job waits in a queue nobody reads
    assert sum(' beat ' in str(s.get('command')) for s in ours.values()) == 1
    assert not any('deploy' in s or 'scale' in s for s in ours.values())


# ── Secrets ───────────────────────────────────────────────

NEEDED = ('PORTAL_SETTINGS', 'PORTAL_VERSION', 'POSTGRES_PASSWORD', 'REDIS_PASSWORD', 'AWS_STORAGE_BUCKET_NAME',
          'AWS_ACCESS_KEY_ID', 'AWS_SECRET_ACCESS_KEY')


@pytest.mark.parametrize('name', NEEDED)
def test_it_does_not_start_without(name):
    with pytest.raises(Missing, match=name):
        _compose(**{name: ''})


def test_the_portal_accepts_these_settings_and_the_file_cannot_undo_the_safe_ones():
    given = {**SETTINGS, 'FLASK_ENV': 'development', 'FORCE_HTTPS': 'false', 'STORAGE_TYPE': 'local',
             'DATABASE_URL': 'sqlite:///x.db'}
    for name in PORTAL:
        service = _compose()['services'][name]
        assert service['env_file'] == '/etc/saptha/stage.env'
        env = {**given, **service['environment']}              # `environment` wins over `env_file`
        assert config.production_problems(env) == []
        assert (env['FLASK_ENV'], env['FORCE_HTTPS'], env['STORAGE_TYPE']) == ('production', 'true', 's3')
        assert env['DATABASE_URL'] == f"postgresql://saptha:{SETTINGS['POSTGRES_PASSWORD']}@db:5432/saptha"
        assert env['CELERY_BROKER_URL'].startswith('redis://:' + SETTINGS['REDIS_PASSWORD'])
    # A setting only the portal needs is refused by the portal itself, by name
    problems = ' '.join(config.production_problems({**env, 'SECRET_KEY': '', 'BASE_URL': '', 'BREVO_API_KEY': '',
                                                    'PAYMENT_SIMULATION': 'true'}))
    assert all(n in problems for n in ('SECRET_KEY', 'BASE_URL', 'mail provider', 'PAYMENT_SIMULATION'))


def test_no_secret_is_written_in_the_files():
    for name in re.findall(r'(?m)^[ #]*(\w*(?:PASSWORD|SECRET|KEY|PASS)\w*)[ ]*[:=][ ]*(.*)$', TEXT + EXAMPLE):
        assert name[1] == '' or name[1].startswith('${' + name[0] + ':?'), name
    assert not re.search(r'://\w*:(?!\$\{)[^@\s]+@', TEXT)
    ignored = subprocess.run(['git', 'check-ignore', '--no-index', 'deploy/college/stage.env'], cwd=ROOT,
                             capture_output=True, text=True)
    if os.path.isdir(os.path.join(ROOT, '.git')):
        assert ignored.returncode == 0                         # a copy filled in here by mistake
    assert '**/*.env' in open(os.path.join(ROOT, '.dockerignore'), encoding='utf-8').read().split()


def test_the_example_names_every_setting_that_is_needed():
    names = set(re.findall(r'(?m)^(?:# )?([A-Z][A-Z0-9_]+)=', EXAMPLE))
    asked = set(re.findall(r'\$\{(\w+)', TEXT))
    assert asked <= names
    known = set(re.findall(r'(?m)^#? ?([A-Z][A-Z0-9_]+)=',
                           open(os.path.join(ROOT, '.env.example'), encoding='utf-8').read()))
    assert names - known <= {'PORTAL_SETTINGS', 'PORTAL_VERSION', 'PORTAL_PORT', 'POSTGRES_PASSWORD', 'REDIS_PASSWORD'}


# ── The commands inside ───────────────────────────────────

def _run(tmp_path, command, stubs, **env):
    for name, body in stubs.items():
        path = tmp_path / name
        path.write_text('#!/bin/sh\n' + body + '\n')
        path.chmod(0o755)
    return subprocess.run(command, env={'PATH': f'{tmp_path}:/usr/bin:/bin', **env}, capture_output=True, text=True, timeout=20)


def test_redis_gets_its_password_without_it_being_on_a_command_line(tmp_path):
    redis = _compose()['services']['redis']
    done = _run(tmp_path, redis['command'], {'redis-server': 'echo "args: $*"; cat'}, REDIS_PASSWORD='only-made-up')
    lines = done.stdout.splitlines()
    assert done.returncode == 0 and lines[0] == 'args: -', done.stderr
    assert set(lines[1:]) == {'requirepass only-made-up', 'appendonly yes', 'dir /data', 'maxmemory-policy noeviction'}
    assert 'redisdata:/data' in redis['volumes']
    assert '$REDIS_PASSWORD' in ' '.join(redis['command'])     # filled in inside the container

    kind, check = redis['healthcheck']['test']
    assert kind == 'CMD-SHELL'
    answers = 'if [ "$REDISCLI_AUTH" = right ]; then echo PONG; else echo "NOAUTH Authentication required."; fi'
    for password, code in (('right', 0), ('wrong', 1)):
        assert _run(tmp_path, ['sh', '-c', check], {'redis-cli': answers}, REDIS_PASSWORD=password).returncode == code


@pytest.mark.parametrize('answer, code', [
    ('echo \'{"ready":true}\'', 0), ('echo \'{"ready": true}\'', 0),
    ('echo \'{"ready":false}\'', 1),
    ('echo "<title>Redirecting...</title>"', 1),               # an answer, but not from the portal's check
    ('exit 22', 1),
])
def test_the_website_is_healthy_only_when_it_says_the_database_is_ready(tmp_path, answer, code):
    kind, check = _compose()['services']['web']['healthcheck']['test']
    assert kind == 'CMD-SHELL' and '/health/ready' in check and 'X-Forwarded-Proto: https' in check
    assert _run(tmp_path, ['sh', '-c', check], {'curl': answer}).returncode == code


def test_the_health_answer_is_the_one_the_portal_gives(real_app, tmp_path):
    flask_app, _ = real_app
    page = flask_app.test_client().get('/health/ready').get_data(as_text=True)
    (tmp_path / 'page').write_text(page)
    _, check = _compose()['services']['web']['healthcheck']['test']
    assert _run(tmp_path, ['sh', '-c', check], {'curl': f"cat '{tmp_path / 'page'}'"}).returncode == 0


# ── The guide ─────────────────────────────────────────────

def test_the_guide_uses_these_files_and_never_shows_or_deletes_by_accident():
    commands = [c.strip() for c in re.findall(r'```bash\n(.*?)```', GUIDE, re.S)]
    for alias, name in (('stage', 'saptha-stage'), ('portal', 'saptha-portal')):
        [line] = [c for c in commands if c.startswith(f'alias {alias}=')]
        assert f'-p {name} -f deploy/college/compose.portal.yml' in line and '--env-file /etc/saptha/' in line
    services = set(_compose()['services'])
    for c in commands:
        for used in re.findall(r'(?m)^(?:stage|portal) (?:exec(?: -T)?|run --rm(?: -e \w+)*|build|logs(?: --\w+ \w+)*) (\w+)', c):
            assert used in services, c
        if re.search(r'\bconfig\b', c):
            assert c.endswith('config --quiet')
        assert ' down' not in c and 'rm -v' not in c
    order = [commands.index(c) for c in ('stage config --quiet', 'stage build web', 'stage up -d db redis',
                                         'stage run --rm web alembic upgrade head', 'stage up -d web worker beat')]
    assert order == sorted(order)
    for link in re.findall(r'\]\((?!http)([\w./-]+)\)', GUIDE):
        assert os.path.exists(os.path.join(ROOT, 'docs', link)), link
