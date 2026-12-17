"""
scripts/record_demo.py — records a demo video of SapthaEvent from the running app.

It opens a real Chrome window (Playwright's Chromium), walks through the main
flows with a caption on screen, and saves the video to demo/ as
saptha-demo.webm (plus a phone-size clip, saptha-demo-phone.webm).

Run it on a laptop where the app already runs on http://localhost:5001 with the
showcase seed. The script signs everyone in with one password, so seed with the
same value in SEED_STUDENT_PASSWORD, SEED_CLUBSPOC_PASSWORD,
SEED_EVENTCOORDINATOR_PASSWORD, SEED_JUDGE_PASSWORD, SEED_SUPERADMIN_PASSWORD and
SEED_VOLUNTEER_PASSWORD (any role left out gets a random password), and set
MASTER_SECRET_KEY in .env for the admin scene (see the user guide):

    pip install playwright
    playwright install chromium
    python scripts/record_demo.py

Options:
    --base URL          the app's address (default http://localhost:5001)
    --password PW       the seeded password (default: SEED_STUDENT_PASSWORD from .env, else Demo@12345)
    --headed            show the browser window while it records
    --slow MS           pause between actions in milliseconds (default 350)

Every scene runs on its own: if one step fails (a page changed, a button is
missing) the script says which and carries on, so you always get a video.
It changes demo data (a new volleyball team registers, fixtures are drawn and
a match is scored), so run `python seed.py --profile showcase` again after it
for a fresh start.
"""
import argparse
import os
import shutil
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _env(name, default=''):
    path = os.path.join(ROOT, '.env')
    if os.path.isfile(path):
        with open(path, encoding='utf-8') as f:
            for line in f:
                line = line.strip()
                if line.startswith(name + '='):
                    return line.split('=', 1)[1].strip().strip('"').strip("'")
    return os.environ.get(name, default)


CAPTION_JS = """(text) => {
  let el = document.getElementById('__demo_caption');
  if (!el) {
    el = document.createElement('div');
    el.id = '__demo_caption';
    el.style.cssText = 'position:fixed;left:50%;bottom:24px;transform:translateX(-50%);z-index:2147483647;' +
      'background:rgba(15,23,42,.88);color:#fff;font:600 20px/1.35 system-ui,-apple-system,sans-serif;' +
      'padding:12px 22px;border-radius:12px;max-width:86vw;text-align:center;pointer-events:none;' +
      'box-shadow:0 6px 24px rgba(0,0,0,.25)';
    document.body.appendChild(el);
  }
  el.textContent = text;
}"""


class Demo:
    def __init__(self, page, base, password, slow):
        self.p, self.base, self.pw, self.slow = page, base.rstrip('/'), password, slow
        self.failed = []

    # ── helpers ────────────────────────────────────────────────────────────
    def go(self, path, caption=None, wait=1.2):
        self.p.goto(self.base + path, wait_until='domcontentloaded')
        if caption:
            self.say(caption)
        self.pause(wait)

    def say(self, text):
        try:
            self.p.evaluate(CAPTION_JS, text)
        except Exception:
            pass

    def pause(self, seconds):
        self.p.wait_for_timeout(int(seconds * 1000))

    def scroll(self, steps=4, px=350, wait=0.6):
        for _ in range(steps):
            self.p.mouse.wheel(0, px)
            self.pause(wait)

    def login(self, email, role, master=''):
        self.p.goto(self.base + '/logout')
        self.go('/login', f'Sign in as {email}', 0.6)
        self.p.select_option('#roleSelect', role)
        self.p.fill('#emailInput', email)
        self.p.fill('#passwordInput', self.pw)
        if master:
            self.p.fill('#secretKeyInput', master)
        self.pause(0.6)
        self.p.locator('form button[type=submit]').first.click()
        self.p.wait_for_load_state('domcontentloaded')
        self.pause(1)

    def menu(self, href, caption):
        """Open the three-dot menu (UPG-501, UPG-528) if it's closed, then pick the item linking to `href`."""
        p = self.p
        link = p.locator(f'#side-menu a[href="{href}"]').first
        if not link.is_visible():
            p.locator('#side-menu-toggle').click()
            self.pause(0.8)
        self.say(caption)
        self.pause(1.5)
        link.click()
        p.wait_for_load_state('domcontentloaded')
        self.pause(1.5)

    def event_id(self, listing, title):
        """The id of the event titled `title`, from a listing page's links."""
        self.p.goto(self.base + listing, wait_until='domcontentloaded')
        card = self.p.locator('article', has_text=title).first
        href = card.locator('a[href^="/event/"]').first.get_attribute('href')
        return href.rsplit('/', 1)[-1]

    def scene(self, name, fn):
        print(f'▶ {name}')
        try:
            fn()
        except Exception as exc:          # keep recording the rest
            self.failed.append((name, str(exc).splitlines()[0][:200]))
            print(f'  ✗ {name}: {self.failed[-1][1]}')

    # ── scenes ─────────────────────────────────────────────────────────────
    def home(self):
        self.go('/', 'SapthaEvent: every college event in one place, tech, cultural and sports', 2.5)
        self.scroll(6)
        self.go('/events', 'All open events, with filters', 2)
        self.scroll(3)
        self.go('/tech', 'Tech events: hackathons, coding contests, quizzes, with live scoreboards', 2)
        self.go('/cultural', 'Cultural events: dance, music, drama, art, with the running order', 2)
        self.go('/sports', 'Sports events: volleyball, cricket, football, athletics, chess and more', 2)

    def register_team(self):
        vb = self.event_id('/sports', 'Volleyball Championship')
        self.go(f'/event/{vb}', 'The volleyball event page: date, venue, team size, rules', 2)
        self.scroll(3)
        self.go(f'/forms/register/{vb}', 'A captain registers a team, no account needed', 1.2)
        p = self.p
        fills = {'#full_name': 'Arjun Rao', '#email': f'arjun.{int(time.time())}@example.edu',
                 '#phone': '9876500001', '#usn': '1SN25CS101', '#captain_contact': '9876500001',
                 '#squad_size': '6', '#emergency_contact': '9876500009', '#team_name': 'Spikers XI',
                 '#player_roster_names': '1. Arjun (Captain)\n2. Ravi\n3. Kiran\n4. Dev\n5. Sam\n6. Om'}
        for sel, val in fills.items():
            if p.locator(sel).count():
                p.fill(sel, val)
                self.pause(0.15)
        stamp = int(time.time())
        for i in range(1, 6):
            if p.locator(f'#member_{i}_name').count():
                p.fill(f'#member_{i}_name', f'Player {i}')
                p.fill(f'#member_{i}_email', f'player{i}.{stamp}@example.edu')
        self.say('Team members are listed; each gets an email to confirm')
        p.check('#privacy_consent')
        self.pause(1)
        p.locator('#submit-btn').click()
        p.wait_for_load_state('domcontentloaded')
        self.say('Registered: the QR ticket opens in the dashboard on the event day')
        self.pause(3)

    def student(self):
        self.login('meera.reddy@snpsu.test', 'Student')
        self.say("A student's dashboard: registrations, tickets, results")
        self.pause(2)
        self.scroll(4)
        self.go('/certificates/mine', 'Certificates, each with the student\'s own name', 2)

    def side_menu(self):
        self.login('meera.reddy@snpsu.test', 'Student')
        self.menu('/participant/transcript', 'Everything is in the three-dot menu: the transcript, one verified PDF')
        self.menu('/volunteer', 'Volunteer shifts: apply, get approved, hours go to the record')
        self.menu('/clubs', 'Clubs: join, see members and the club\'s events')
        self.login('sports.spoc@snpsu.test', 'ClubSPOC')
        self.menu('/spoc/budgets', 'The SPOC\'s menu: budgets, with expenses, bill files and sponsor money')

    def spoc_wizard(self):
        self.login('tech.spoc@snpsu.test', 'ClubSPOC')
        self.say('The SPOC dashboard: every event they run')
        self.pause(2)
        self.go('/spoc/create_event', 'Create an event in 7 steps: first, pick the kind', 2)
        self.scroll(3)
        self.say('Hackathon, quiz, dance, volleyball, workshop, placement drive and many more')
        self.pause(2)

    def volleyball(self):
        self.login('sports.spoc@snpsu.test', 'ClubSPOC')
        vb = self.event_id('/sports', 'Volleyball Championship')
        self.go(f'/tournament/{vb}', 'Volleyball: choose the format and draw the fixtures', 1.5)
        p = self.p
        gen = p.locator(f'form[action="/tournament/{vb}/generate"]')
        if gen.count():
            gen.locator('#sport').select_option('volleyball')
            gen.locator('#format').select_option('league')
            if gen.locator('#confirm_replace').count():
                gen.locator('#confirm_replace').check()   # drawn before: replace the old draw
            self.say('League, best of 3 sets, sets to 25, deciding set to 15, FIVB table points')
            self.pause(1.5)
            p.once('dialog', lambda d: d.accept())
            gen.locator('button[type=submit]').last.click()
            p.wait_for_load_state('domcontentloaded')
        self.say('Every match is drawn')
        self.pause(2)
        sched = p.locator(f'form[action="/tournament/{vb}/auto-schedule"]')
        if sched.count():
            sched.scroll_into_view_if_needed()
            self.say('One step gives every match a time and a court')
            sched.locator('#as-courts').fill('Court 1\nCourt 2')
            self.pause(1)
            sched.locator('button[type=submit]').click()
            p.wait_for_load_state('domcontentloaded')
            self.pause(1.5)
        p.locator(f'a[href^="/tournament/{vb}/match/"][href$="/score"]').first.click()
        p.wait_for_load_state('domcontentloaded')
        self.say('Live scoring from the court: one tap a point')
        self.pause(1.5)
        for n in range(90):
            side = 0 if n % 5 else 1          # mostly the home side, now and then the other
            p.locator('button.scorer__add').nth(side).click()
            p.wait_for_load_state('domcontentloaded')
            if n == 30:
                self.say('Sets close by themselves at 25 with a 2-point lead')
            if p.locator('button.scorer__add').count() < 2:
                break
        self.say('Match over: the result goes straight into the table')
        self.pause(2.5)
        self.go(f'/tournament/fixtures/{vb}', 'The public page: points table, set scores, no login needed', 3)
        self.scroll(4)

    def judge(self):
        self.login('judge.arun@snpsu.test', 'Judge')
        self.say('A judge sees only the events they judge, and scores each team on the criteria')
        self.pause(3)
        self.scroll(3)

    def coordinator(self):
        self.login('coord.sports@snpsu.test', 'EventCoordinator')
        self.say("At the door: the coordinator scans each ticket's QR with the phone camera")
        self.pause(3)

    def cultural(self):
        self.login('cultural.spoc@snpsu.test', 'ClubSPOC')
        self.say('Cultural SPOC: running order, time on stage, judges\' score sheets, awards')
        self.pause(3)
        self.scroll(3)

    def admin(self, master):
        if not master:
            raise RuntimeError('MASTER_SECRET_KEY is not in .env, so the admin scene is skipped')
        self.login('admin@snpsu.test', 'SuperAdmin', master)
        self.say('The admin: users and roles, every event, rooms, analytics')
        self.pause(3)
        self.scroll(4)
        self.menu('/approvals', 'Approvals: each step in order, HOD, Dean, Principal')
        self.menu('/admin/budgets', 'Budget against actual for every event')


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('--base', default='http://localhost:5001')
    ap.add_argument('--password', default=_env('SEED_STUDENT_PASSWORD', 'Demo@12345') or 'Demo@12345')
    ap.add_argument('--headed', action='store_true')
    ap.add_argument('--slow', type=int, default=350)
    args = ap.parse_args()
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        sys.exit('Playwright is missing: run  pip install playwright  and  playwright install chromium')

    out = os.path.join(ROOT, 'demo')
    tmp = os.path.join(out, '_raw')
    shutil.rmtree(tmp, ignore_errors=True)
    os.makedirs(tmp, exist_ok=True)
    master = _env('MASTER_SECRET_KEY')
    size = {'width': 1366, 'height': 768}

    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=not args.headed, slow_mo=args.slow)
        ctx = browser.new_context(viewport=size, record_video_dir=tmp, record_video_size=size)
        page = ctx.new_page()
        page.set_default_timeout(15000)
        d = Demo(page, args.base, args.password, args.slow)
        try:
            page.goto(args.base, wait_until='domcontentloaded')
        except Exception:
            sys.exit(f'The app is not answering at {args.base}. Start it with  python app.py  first.')
        d.scene('Home and the event pages', d.home)
        d.scene('A team registers for volleyball', d.register_team)
        d.scene('Student dashboard', d.student)
        d.scene('The three-dot menu', d.side_menu)
        d.scene('SPOC creates an event', d.spoc_wizard)
        d.scene('Volleyball tournament', d.volleyball)
        d.scene('Cultural SPOC', d.cultural)
        d.scene('Judge', d.judge)
        d.scene('Coordinator at the door', d.coordinator)
        d.scene('Admin', lambda: d.admin(master))
        d.say('SapthaEvent · Sapthagiri NPS University')
        d.pause(2)
        video = page.video
        ctx.close()
        shutil.move(video.path(), os.path.join(out, 'saptha-demo.webm'))

        # Phone size: the home page and the live volleyball table
        phone = {k: v for k, v in pw.devices['iPhone 13'].items() if k != 'default_browser_type'}
        ctx = browser.new_context(**phone, record_video_dir=tmp, record_video_size={'width': 390, 'height': 844})
        page = ctx.new_page()
        m = Demo(page, args.base, args.password, args.slow)
        m.scene('Phone: home', lambda: (m.go('/', 'On a phone', 2), m.scroll(6)))
        m.scene('Phone: volleyball table', lambda: m.go(
            '/tournament/fixtures/' + m.event_id('/sports', 'Volleyball Championship'), 'Live table on a phone', 3))
        video = page.video
        ctx.close()
        shutil.move(video.path(), os.path.join(out, 'saptha-demo-phone.webm'))
        browser.close()
    shutil.rmtree(tmp, ignore_errors=True)

    print('\nSaved demo/saptha-demo.webm and demo/saptha-demo-phone.webm')
    print('To get an .mp4:  ffmpeg -i demo/saptha-demo.webm -c:v libx264 -crf 22 demo/saptha-demo.mp4')
    if d.failed or m.failed:
        print('\nThese scenes stopped early (the rest recorded fine):')
        for name, why in d.failed + m.failed:
            print(f'  - {name}: {why}')
        sys.exit(1)


if __name__ == '__main__':
    main()
