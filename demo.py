"""
demo.py — the whole portal on your own computer, filled with sample events, ready to present (UPG-844).

    python demo.py                 start it (the first time it makes the sample events: about a minute)
    python demo.py --fresh         throw the demo's data away and make it again, dated from today
    python demo.py --port 5002     when another program already uses 5001

It opens a start page with a sign-in for every role. Everything it writes is in instance/demo/:
your .env, your database and the live portal are never read or changed, no email or message is
sent, and only this computer can open it. It needs no internet once the packages are installed.
"""
import argparse
import datetime
import html
import json
import os
import secrets
import shutil
import socket
import subprocess  # nosec B404 - it starts this same file
import sys
import threading
import webbrowser

HERE = os.path.dirname(os.path.abspath(__file__))
FOLDER = os.path.join(HERE, 'instance', 'demo')
# Of the computer's own settings only these reach the demo, so nothing meant for the real portal does
KEEP = ('PATH', 'HOME', 'USER', 'LANG', 'LC_ALL', 'TZ', 'TEMP', 'TMP', 'TMPDIR', 'SYSTEMROOT', 'SYSTEMDRIVE', 'WINDIR',
        'USERPROFILE', 'APPDATA', 'LOCALAPPDATA', 'PATHEXT', 'COMSPEC', 'VIRTUAL_ENV', 'PYTHONPATH', 'PYTHONUTF8',
        'DYLD_LIBRARY_PATH', 'DYLD_FALLBACK_LIBRARY_PATH', 'LD_LIBRARY_PATH', 'DISPLAY', 'WAYLAND_DISPLAY',
        'XDG_RUNTIME_DIR', 'BROWSER')
SEEDED = ('SUPERADMIN', 'CLUBSPOC', 'EVENTCOORDINATOR', 'JUDGE', 'VOLUNTEER', 'STUDENT')
# Role, its own address (each keeps its own sign-in), and what to show there
ROLES = (
    ('Student', 'student', 'student', 'Find an event, register, open the ticket, see results and certificates.'),
    ('ClubSPOC', 'spoc', 'club SPOC', 'Create an event step by step, publish it, see who registered, issue certificates.'),
    ('SuperAdmin', 'admin', 'super admin', 'The whole university: people, venues, every event, reports.'),
    ('EventCoordinator', 'coordinator', 'event coordinator', 'The event day: scan tickets at the door, attendance, results.'),
    ('Judge', 'judge', 'judge', 'Score the teams or performers of today’s event.'),
    ('Volunteer', 'volunteer', 'volunteer', 'The jobs given for an event.'),
)


def settings(folder, port, password=None):
    """Every setting the demo runs with. Nothing here is a real key."""
    env = {k: v for k, v in os.environ.items() if k.upper() in KEEP}
    database = os.path.join(folder, 'demo.db').replace(os.sep, '/')
    env.update(DATABASE_TYPE='postgres', DATABASE_URL='sqlite:///' + database, FLASK_ENV='development',
               FORCE_HTTPS='false', CELERY_BROKER_URL='memory://', CELERY_RESULT_BACKEND='cache+memory://',
               RATELIMIT_STORAGE_URL='memory://', BASE_URL=f'http://localhost:{port}', PORT=str(port),
               SECRET_KEY=secrets.token_hex(32), PYTHONIOENCODING='utf-8',
               PAYMENT_SIMULATION='true')   # a fee can be paid here without money (UPG-852)
    if password:
        env.update({f'SEED_{role}_PASSWORD': password for role in SEEDED})
    return env


def make(folder, port):
    """Fill a new database with the sample events; the old one goes only once the new one is ready."""
    new = folder + '.new'
    shutil.rmtree(new, ignore_errors=True)
    os.makedirs(new)
    password = f'demo-{secrets.randbelow(9000) + 1000}'       # one for every sample account: easy to type on stage
    print('Making the sample events. This takes about a minute…', flush=True)
    log = os.path.join(new, 'making.log')
    with open(log, 'w', encoding='utf-8') as out:
        done = subprocess.run([sys.executable, os.path.abspath(__file__), '--make', os.path.join(new, 'accounts.json')],  # nosec B603
                              env=settings(new, port, password), cwd=HERE, stdout=out, stderr=subprocess.STDOUT)
    if done.returncode or not os.path.exists(os.path.join(new, 'accounts.json')):
        with open(log, encoding='utf-8') as fh:
            print(fh.read()[-1500:])
        sys.exit(f'The sample events could not be made. The whole report: {log}')
    shutil.rmtree(folder, ignore_errors=True)
    os.replace(new, folder)


# The presentation, in order: who, what they do, and the page where they do it
STORY = [
    ('student', 'Student', 'Register for today’s event.', '/event/{id}'),
    ('student', 'Student', 'Open the ticket and take a photo of its QR code with your phone.', '/participant/dashboard'),
    ('coordinator', 'Coordinator', 'Hold the phone up to this computer’s camera. No camera? Press “Find them by name”.',
     '/coordinator/scan/{id}'),
    ('judge', 'Judge', 'Mark everyone who came. The board beside it changes at once.', '/judge/event/{id}'),
    ('spoc', 'Club SPOC', 'Press “Publish the results”, then “Go to certificates” and send them.', '/spoc/dashboard?event={id}#event-{id}'),
    ('student', 'Student', 'Show the place, the points and the certificate.', '/participant/dashboard'),
    ('admin', 'Super admin', 'Show every event, person and approval in one place.', '/admin/dashboard'),
]


def story(event, port):
    """The steps to show, each a link to the right page for the right person (UPG-844)."""
    steps = ''.join(f'<li><a target="_blank" href="http://{name}.localhost:{port}{html.escape(page.format(id=event["id"]))}">{who}</a>: {what}</li>'
                    for name, who, what, page in STORY)
    return ('<h2>What to show, in this order</h2><p>First sign in as each person above, before anybody is watching. '
            f'Then each link opens the right page.</p><ol class="story">{steps}</ol>'
            '<p>To practise and then start again: stop the demo and run <code>python demo.py --fresh</code>.</p>')


def start_page(folder, port):
    """The page to present from: a card with the address, email and password of every role."""
    with open(os.path.join(folder, 'accounts.json'), encoding='utf-8') as fh:
        made = json.load(fh)
    today = next((e for e in made['events'] if e['date'] == made['today']), None)
    # The people of today's event, so the coordinator and the judge have something to do
    team = (today or {}).get('staff') or []
    cards = []
    for role, name, label, show in ROLES:
        people = [a for a in made['accounts'] if a['role'] == role]
        who = next((a for a in people if a['email'] in team), people[0])
        if role == 'ClubSPOC' and today:
            who = next((a for a in people if a['name'] == today['owner']), who)
        cards.append(f'''<section><h2>{html.escape(label[0].upper() + label[1:])}</h2><p>{html.escape(show)}</p>
<dl><dt>Name</dt><dd>{html.escape(who['name'])}</dd><dt>Email</dt><dd><code>{html.escape(who['email'])}</code>
<button data-copy="{html.escape(who['email'])}">Copy</button></dd><dt>Password</dt><dd><code>{html.escape(who['password'])}</code>
<button data-copy="{html.escape(who['password'])}">Copy</button></dd></dl>
<a class="go" target="_blank" href="http://{name}.localhost:{port}/login">Sign in as {html.escape(label)}</a></section>''')
    event = (f'<p class="today"><b>Today’s event: {html.escape(today["title"])}</b>, {html.escape(today["venue"] or "")}. '
             'Register the student for it, then let the coordinator scan the ticket and the judge score.</p>') if today else (
             '<p class="today"><b>The sample events are not from today.</b> Stop the demo and start it with '
             '<code>python demo.py --fresh</code>, so that there is an event to scan and score.</p>')
    page = f'''<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<title>SapthaEvent demo</title><style>
body{{font:16px/1.5 system-ui,sans-serif;margin:0;background:#f4f6fb;color:#0b1530}}main{{max-width:1080px;margin:auto;padding:28px 20px}}
h1{{margin:0 0 4px}}h2{{margin:0;font-size:1.15rem}}.today{{background:#fff7e6;border-left:4px solid #c69d67;padding:12px 16px}}
.all{{display:grid;grid-template-columns:repeat(auto-fit,minmax(300px,1fr));gap:16px}}section{{background:#fff;border:1px solid #d9dfec;border-radius:12px;padding:18px;display:flex;flex-direction:column}}
section p{{margin:4px 0 10px;color:#475569}}dl{{display:grid;grid-template-columns:auto 1fr;gap:4px 12px;margin:0 0 14px}}dt{{color:#475569}}dd{{margin:0;overflow-wrap:anywhere}}
.story li{{margin:6px 0}}main>h2{{margin-top:28px}}
button{{min-height:32px;border:1px solid #b9c2d6;background:#fff;border-radius:8px;cursor:pointer}}.go{{margin-top:auto;background:#00185e;color:#fff;text-align:center;padding:12px;border-radius:10px;text-decoration:none;font-weight:600}}
</style><main><h1>SapthaEvent demo</h1>
<p>Running on this computer only, with made-up people. No email or message is sent. <a target="_blank" href="http://localhost:{port}/">Open the home page</a></p>
{event}<div class="all">{''.join(cards)}</div>{story(today, port) if today else ''}
<p>Every role has its own address, so all of them stay signed in side by side. If your browser cannot open one of them,
use <a href="http://localhost:{port}/login">localhost:{port}/login</a> and a private window for each role.</p></main>
<script>document.addEventListener('click',function(e){{var t=e.target.dataset&&e.target.dataset.copy;if(!t)return;
navigator.clipboard.writeText(t).then(function(){{e.target.textContent='Copied';setTimeout(function(){{e.target.textContent='Copy'}},1500)}})}})</script></html>'''
    path = os.path.join(folder, 'start.html')
    with open(path, 'w', encoding='utf-8') as fh:
        fh.write(page)
    return path, made


def free(port):
    with socket.socket() as s:
        return s.connect_ex(('127.0.0.1', port)) != 0


def main(argv=None):
    parser = argparse.ArgumentParser(description='The portal with sample events, on this computer only.')
    parser.add_argument('--fresh', action='store_true', help="make the sample events again, dated from today")
    parser.add_argument('--port', type=int, default=5001)
    parser.add_argument('--no-browser', action='store_true', help="do not open the start page")
    parser.add_argument('--make', metavar='FILE', help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    sys.modules['dotenv'] = None        # nothing can read .env: `import dotenv` now fails, which every file allows for

    if args.make:                       # the child that make() starts, with the demo's settings only
        sys.argv = ['seed.py', '--summary', args.make]
        from seeds import showcase
        return showcase.main()

    try:
        import flask, sqlalchemy  # noqa: E401,F401
    except ImportError:
        sys.exit('Some packages are missing. Install them first:  python -m pip install -r requirements.txt')
    if not free(args.port):
        sys.exit(f'Another program already uses port {args.port}. Try:  python demo.py --port {args.port + 1}')
    if args.fresh or not os.path.exists(os.path.join(FOLDER, 'accounts.json')):
        make(FOLDER, args.port)
    path, made = start_page(FOLDER, args.port)

    env = settings(FOLDER, args.port)
    os.environ.clear()
    os.environ.update(env)
    from app import app
    url = 'file://' + ('' if path.startswith('/') else '/') + path.replace(os.sep, '/')
    print(f'\nThe demo is running:  http://localhost:{args.port}\nSign-ins for every role:  {path}\n'
          'Stop it with Ctrl+C. What you do in it is kept for the next start.')
    if made['today'] != datetime.date.today().isoformat():
        print('The sample events are not from today: use  python demo.py --fresh  before you present.')
    if not args.no_browser:
        threading.Timer(1.5, webbrowser.open, [url]).start()
    app.run(host='127.0.0.1', port=args.port, debug=False, use_reloader=False, threaded=True)


if __name__ == '__main__':
    main()
