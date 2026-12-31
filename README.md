<div align="center">

<img src="docs/assets/banner.png" width="100%" alt="Sapthagiri NPS University" />

<br/>

# SapthaEvent

**The event portal of Sapthagiri NPS University, Bengaluru**

*One portal for every campus event: technical, cultural, sports, talks, placements and fests.*

<br/>

<a href="https://saptha-events.pages.dev"><img src="https://img.shields.io/badge/%E2%96%B6%20Live%20demo-Open%20SapthaEvent-c69d67?style=for-the-badge" alt="Open the live demo" /></a>
&nbsp;
<a href="#run-it-locally"><img src="https://img.shields.io/badge/Run%20it-locally-00185e?style=for-the-badge&logo=python&logoColor=white" alt="Run it locally" /></a>

<sub>Live on Amazon Web Services (Mumbai) · <a href="https://saptha-events.pages.dev">saptha-events.pages.dev</a></sub>

<br/>
<br/>

![Python](https://img.shields.io/badge/Python-3.11-00185e?style=flat-square&logo=python&logoColor=white)
![Flask](https://img.shields.io/badge/Flask-3.1-00185e?style=flat-square&logo=flask&logoColor=white)
![SQLAlchemy](https://img.shields.io/badge/SQLAlchemy-2.1-00185e?style=flat-square&logo=sqlalchemy&logoColor=white)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-ready-00185e?style=flat-square&logo=postgresql&logoColor=white)
![Apache ECharts](https://img.shields.io/badge/Apache_ECharts-5.5-c69d67?style=flat-square&logo=apacheecharts&logoColor=white)
![Tests](https://img.shields.io/badge/tests-5982_passing-c69d67?style=flat-square&logo=pytest&logoColor=white)
![Amazon Web Services](https://img.shields.io/badge/Amazon_Web_Services-live-00185e?style=flat-square)
![Razorpay](https://img.shields.io/badge/Razorpay-test_mode-c69d67?style=flat-square&logo=razorpay&logoColor=white)
![License](https://img.shields.io/badge/license-MIT-c69d67?style=flat-square)

<br/>

[Live demo](#live-demo) · [About](#about) · [How it works](#how-an-event-runs) · [Screenshots](#screenshots) · [Kinds of event](#every-kind-of-event) · [Roles](#five-roles) · [Features](#features) · [Run it locally](#run-it-locally) · [Technology](#technology) · [Quality](#quality) · [Docs](#documentation)

</div>

<br/>

## Live demo

**[https://saptha-events.pages.dev](https://saptha-events.pages.dev)**

| | |
|:--|:--|
| 🌐 **Open it** | Browse events, register, or check a certificate. Registering needs no login; the registration is on your dashboard once you log in. |
| 💳 **Payments** | Razorpay in **Test Mode**: pay with Razorpay's [test cards or test UPI](https://razorpay.com/docs/payments/payments/test-card-upi-details/). No real money moves. |
| ⏱️ **Always on** | The site runs day and night, so the first page needs no time to wake up. |
| 🩺 **Health** | [`/health/ready`](https://saptha-events.pages.dev/health/ready) answers `{"ready": true}` when the app and its database are up. |

> The live site runs version **1.31** (a certificate studio of its own, with 1,192 templates, planned sending and digital badges; every page at one short address, with its own server on Amazon).

Hosted on Amazon: one small Lightsail server in Mumbai runs the app, its PostgreSQL database and the timed jobs, and a
private S3 bucket keeps the uploads and the nightly backups. Cloudflare passes every page on at the short address;
if it ever has a problem, <https://13-200-211-139.sslip.io> is the same portal. Accounts are created by the
university's Super Admin.

<br/>

## About

SapthaEvent runs every event at the university from one place: a hackathon, a dance competition, a Kabaddi
league, a guest lecture, a placement drive, or a fest that holds all of them.

Each **kind of event** brings only the tools it needs. A hackathon has problem statements and submissions; a
tournament has fixtures and live scores; a seminar has neither. A **custom event** starts empty, and the organiser
ticks what it should have.

<br/>

## How an event runs

| | Step | Who | What happens |
|:-:|:--|:--|:--|
| 1 | **Create** | SPOC | Picks a kind, answers its questions, books the room. It stays a draft nobody else sees. |
| 2 | **Approve and publish** | SPOC, and approvers if the university wants them | Checked, then shown on the portal. |
| 3 | **Register** | Students | Alone or as a team, with payment if there is a fee. The QR ticket is on their dashboard. |
| 4 | **Run** | Coordinator, volunteers, judges | Tickets are scanned, matches and performances scored, the board shows it live. |
| 5 | **Finish** | SPOC | Publishes the results, issues the certificates, reads the report. |

<br/>

## Screenshots

<table>
  <tr>
    <td width="50%" valign="top">
      <img src="docs/assets/home.webp" alt="Home page with the next events" />
      <p align="center"><b>Home</b><br/><sub>What is coming up, and a way in for everyone</sub></p>
    </td>
    <td width="50%" valign="top">
      <img src="docs/assets/events.webp" alt="Events page with search and filters" />
      <p align="center"><b>Find an event</b><br/><sub>Search, and filter by category or by any kind of event</sub></p>
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <img src="docs/assets/wizard.webp" alt="Choosing a kind of event" />
      <p align="center"><b>Create an event</b><br/><sub>Pick one of 33 kinds; the wizard asks only what that kind needs</sub></p>
    </td>
    <td width="50%" valign="top">
      <img src="docs/assets/tools.webp" alt="Add or remove tools page" />
      <p align="center"><b>Add or remove tools</b><br/><sub>Tick what the event uses; everything else stays out of the way</sub></p>
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <img src="docs/assets/spoc.webp" alt="SPOC console listing events" />
      <p align="center"><b>SPOC console</b><br/><sub>Every event, its registrations and what to do next</sub></p>
    </td>
    <td width="50%" valign="top">
      <img src="docs/assets/student.webp" alt="Student dashboard with tickets" />
      <p align="center"><b>Student dashboard</b><br/><sub>Tickets with QR codes, next steps, results and certificates</sub></p>
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <img src="docs/assets/live.webp" alt="Live scoreboard" />
      <p align="center"><b>Live scoreboard</b><br/><sub>For the projector on the event day</sub></p>
    </td>
    <td width="50%" valign="top">
      <img src="docs/assets/results.webp" alt="Results page with everyone's place" />
      <p align="center"><b>Results</b><br/><sub>Everyone&rsquo;s place, once the SPOC publishes them</sub></p>
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <img src="docs/assets/certs.webp" alt="Certificate studio" />
      <p align="center"><b>Certificate studio</b><br/><sub>1,192 templates in ten categories, or your own design, to change as you like; check with real names; send to all, now or later</sub></p>
    </td>
    <td width="50%" valign="top">
      <img src="docs/assets/analytics.webp" alt="Analytics with a chart comparing events" />
      <p align="center"><b>Analytics</b><br/><sub>Compare every event, as charts or tables</sub></p>
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <img src="docs/assets/admin.webp" alt="Super admin's dashboard" />
      <p align="center"><b>Super admin</b><br/><sub>The whole portal on one page</sub></p>
    </td>
    <td width="50%" valign="top">
      <img src="docs/assets/roles.webp" alt="Page listing what each role can do" />
      <p align="center"><b>Who can do what</b><br/><sub>Every role and what it opens</sub></p>
    </td>
  </tr>
</table>

**On a phone**

<table>
  <tr>
    <td width="33%" valign="top">
      <img src="docs/assets/phone-events.webp" alt="Events on a phone" />
      <p align="center"><b>Find</b></p>
    </td>
    <td width="33%" valign="top">
      <img src="docs/assets/phone-event.webp" alt="An event on a phone" />
      <p align="center"><b>Register</b></p>
    </td>
    <td width="33%" valign="top">
      <img src="docs/assets/phone-tickets.webp" alt="Tickets on a phone" />
      <p align="center"><b>Walk in</b></p>
    </td>
  </tr>
</table>

<sub>Pictures of the version in this repository, with sample data.</sub>

<br/>

## Every kind of event

33 kinds in 8 groups. Each starts with the tools below, and a SPOC can add or remove any of them later.

| Group | Kinds | Tools they start with |
|:--|:--|:--|
| 🎤 **Talks and learning** | Seminar, guest lecture, workshop, conference, webinar, faculty development programme, orientation | Registration, check-in, feedback and certificates (every kind has these) |
| 🏆 **Competitions** | Hackathon, coding contest, quiz, paper presentation, project expo, debate, case or business plan, robotics, capture the flag, ideathon, design challenge | Problem statements, submissions, online test, challenge board, stage scoring, judges, rounds: whichever fit the kind |
| 🎭 **Cultural** | Competition, show or concert, fun event or treasure hunt | Stage running order, judges and rounds, or stage scoring |
| 🏅 **Sports** | Tournament (21 sports), athletics, e-sports, marathon or walkathon | Fixtures and match scores |
| 🤝 **Community** | NSS and NCC, social drive, club activity, exhibition or open day | Registration and check-in |
| 💼 **Career** | Placement drive, career fair | A company, who can apply, its rounds and offers (placement drive) |
| 🎪 **Fests** | A fest with its own programme | Many events of any kind under one name |
| 🎛️ **Custom** | Anything else | Nothing: you choose |

<br/>

## Five roles

| | Role | What they do |
|:-:|:--|:--|
| 🏛️ | **Super admin** | Runs the whole portal: accounts and roles, venues, approval steps, payments, analytics and the record of who did what |
| 🧭 | **SPOC** | Plans and runs the events of a club or department, from the first draft to the certificates |
| 📋 | **Event coordinator** | Looks after the desk of the events they are added to: registrations, check-in, lists |
| ⚖️ | **Judge** | Gives marks in the events they are added to |
| 🎓 | **Student** | Registers, plays, performs or submits, and gets results and certificates |

Anyone can look around and check a certificate without an account. A **volunteer** isn't a role: a SPOC adds a
student to one event, and that student can scan tickets there during their shift. The portal shows the same list,
with every permission, under **Users &amp; roles**.

<br/>

## Features

<table>
  <tr>
    <td width="50%" valign="top">
      <h4>🎫 Registration and tickets</h4>
      A form for each event, teams whose members confirm by email, waitlists, early-bird prices and coupons, payment by Razorpay or UPI, and a QR ticket. Students can register before they have an account.
    </td>
    <td width="50%" valign="top">
      <h4>✅ The event day</h4>
      QR check-in with a phone, also when the network drops; volunteers with shifts; rooms; attendance as it happens.
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <h4>💻 Technical events</h4>
      Problem statements, file and link submissions with a deadline, timed online tests marked by the portal, a challenge board for puzzles and flags, and marks brought in from HackerRank or a spreadsheet.
    </td>
    <td width="50%" valign="top">
      <h4>🎭 Cultural events</h4>
      A running order with a stage timer, judges scoring on your own criteria, prelims to final, and an audience board.
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <h4>🏅 Sports</h4>
      21 sports, each scored by its own rules: brackets, leagues, groups then knockout, points tables, line-ups, live scores and match sheets.
    </td>
    <td width="50%" valign="top">
      <h4>⚖️ Judging and results</h4>
      One ranking everywhere: the judge&rsquo;s page, the live board and the results. Equal marks share a place. Teams never see which judge gave what.
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <h4>📜 Certificates</h4>
      1,192 designs or your own, in English, Kannada or Hindi. Each has a QR code anyone can check and a digital badge; the organiser sees who has opened theirs, and every student has a verified record of what they took part in.
    </td>
    <td width="50%" valign="top">
      <h4>🏛️ For the university</h4>
      Approval steps, event budgets, a room calendar that refuses double bookings, on-duty letters, timetable clash warnings, club pages and NAAC reports.
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <h4>🔔 Messages</h4>
      Email, WhatsApp and in-app notices, reminders before the day, and announcements to the people you choose.
    </td>
    <td width="50%" valign="top">
      <h4>♿ For everyone</h4>
      Made for phones first, in English, Kannada and Hindi, with dark mode, keyboard and screen-reader support. Installs like an app and shows an outline of the page while it loads.
    </td>
  </tr>
  <tr>
    <td colspan="2" valign="top">
      <h4>🔒 Security</h4>
      Every page checks who is asking and for which event. Two-step sign-in, forged-request (CSRF) protection, a strict
      content policy, limits on repeated logins, hashed passwords; payment numbers, health notes and dates of birth are
      encrypted. A payment counts only when Razorpay confirms it with a valid signature. The app won&rsquo;t start in
      production without real secrets.
    </td>
  </tr>
</table>

<br/>

## Run it locally

You need Python 3.11. Nothing else: the app uses a SQLite file until you give it a database.

```bash
git clone https://github.com/kirancodes-dev/saptha-event-portal.git
cd saptha-event-portal
python3.11 -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
cp .env.example .env          # the defaults are enough to start
python app.py                 # http://localhost:5001
```

**To show it to somebody:** one command starts the whole portal on your computer with 49 sample events, one of them
today, and opens a page with a sign-in for every role. It never reads your `.env` or your database, sends no email,
needs no internet, and nobody else on the network can open it:

```bash
python demo.py                # add --fresh on the day you present, so that the events are dated from today
```

**Your own super admin:** put `SUPER_ADMIN_EMAIL` and `SUPER_ADMIN_PASS` in `.env`, then

```bash
python init_superadmin.py
```

**A portal full of sample events**, to look around in. This **empties the database first**, and refuses to run on
one that looks like production. The sample accounts, one for each role, are written to `../sample-accounts.json`,
outside the project so they are never committed:

```bash
python seed.py --profile showcase --summary ../sample-accounts.json
```

**Tests and checks:**

```bash
python -m playwright install chromium   # once, for the tests that use a browser
python -m pytest -o addopts="" -q
ruff check .
```

| To turn on | Put in `.env` |
|:--|:--|
| Email | `MAIL_USER` and `MAIL_PASS` (Gmail), or `BREVO_API_KEY` |
| Online payment | Razorpay **test** keys: `RAZORPAY_KEY_ID`, `RAZORPAY_KEY_SECRET`, `RAZORPAY_WEBHOOK_SECRET` |
| Sign in with Google | `OAUTH_GOOGLE_CLIENT_ID` and `OAUTH_GOOGLE_CLIENT_SECRET` |
| WhatsApp | the `TWILIO_…` settings |
| AI help | `GEMINI_API_KEY` or `ANTHROPIC_API_KEY` |

Everything in that table is optional; the portal works without it. Never commit `.env`.

To put it on a server for real, follow [`docs/DEPLOY.md`](docs/DEPLOY.md). For another college, start with
[`docs/INSTITUTION_SETUP.md`](docs/INSTITUTION_SETUP.md).

<br/>

## Technology

<table>
  <tr><td><b>Application</b></td><td>Flask 3, Jinja, Bootstrap 5 and a shared design system in the university's navy and gold</td></tr>
  <tr><td><b>Data</b></td><td>SQLAlchemy 2 on PostgreSQL (SQLite for development), Alembic migrations</td></tr>
  <tr><td><b>Background work</b></td><td>Celery, or none: without it, tasks run at once and an outbox retries what failed to send</td></tr>
  <tr><td><b>Charts</b></td><td>Apache ECharts, with colour-blind-safe palettes in light and dark mode</td></tr>
  <tr><td><b>Documents</b></td><td>ReportLab for certificates, tickets and score sheets; openpyxl for Excel</td></tr>
  <tr><td><b>Payments</b></td><td>Razorpay Orders, Checkout and signed webhooks (one merchant account), or a UPI QR code</td></tr>
  <tr><td><b>Messages</b></td><td>Email, WhatsApp (Twilio) and web push</td></tr>
  <tr><td><b>AI (optional)</b></td><td>Google Gemini or Anthropic Claude, for writing event text, making forms, summing up reports and, if a SPOC asks, a first score for hackathon entries</td></tr>
  <tr><td><b>Security</b></td><td>Flask-Talisman, Flask-WTF, Flask-Limiter, server-side sessions</td></tr>
  <tr><td><b>Deployment</b></td><td>One Amazon Lightsail server with Docker Compose (<code>deploy/aws/</code>) and an S3 bucket; Google Cloud Run, a server of your own or any Docker host work too</td></tr>
</table>

<br/>

## Quality

**5957 pass** of the project&rsquo;s automated tests on SQLite, and 5966 on PostgreSQL 17, the live portal&rsquo;s
database (both on 25 December 2026). The 9 skipped on SQLite need PostgreSQL. A check that counts the
dashboard&rsquo;s database reads can fail when other tests have left data behind it; it is open as UPG-675 in the review file.
They drive the real app on a real database, and the page tests use a real browser at phone and computer sizes.

Each kind of event is taken from creation to certificate by
[`tests/test_every_event_type_journey.py`](tests/test_every_event_type_journey.py).
[`docs/TESTING.md`](docs/TESTING.md) explains how to run all of it, or a part.

<br/>

## Documentation

| Document | What it covers |
|:--|:--|
| [`docs/INSTITUTION_SETUP.md`](docs/INSTITUTION_SETUP.md) | Setting the portal up for a college |
| [`docs/DEPLOY.md`](docs/DEPLOY.md) | Putting it on a server: settings, database, scheduled jobs, backups |
| [`docs/DEPLOY_AWS.md`](docs/DEPLOY_AWS.md) | Putting it on one small Amazon server |
| [`docs/DEPLOY_COLLEGE.md`](docs/DEPLOY_COLLEGE.md) | Putting it on the college's own server |
| [`public-site/README.md`](public-site/README.md) | The one-page public website that leads to the portal |
| [`docs/TECH_EVENTS_GUIDE.md`](docs/TECH_EVENTS_GUIDE.md) | Running hackathons, coding contests, quizzes and tests |
| [`docs/guides/CULTURAL_EVENTS.md`](docs/guides/CULTURAL_EVENTS.md) | Running cultural competitions and shows |
| [`docs/guides/KABADDI_PREMIER_LEAGUE_GUIDE.md`](docs/guides/KABADDI_PREMIER_LEAGUE_GUIDE.md) | Running a Kabaddi league, match by match |
| [`docs/TESTING.md`](docs/TESTING.md) | Running the tests |
| [`docs/API.md`](docs/API.md) | The REST API for the mobile app |
| [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) | How the parts fit together |
| [`docs/SECURITY.md`](docs/SECURITY.md) · [`docs/DATA_HANDLING.md`](docs/DATA_HANDLING.md) | The security model, and what is kept about people |
| [`docs/FEATURE_REVIEW.md`](docs/FEATURE_REVIEW.md) | What is done, what is open and why |

<br/>

## License

MIT License

Copyright (c) 2026 Sapthagiri NPS University

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND. The full text is in [LICENSE](LICENSE).

<br/>

<div align="center">

<img src="docs/assets/banner.png" width="360" alt="Sapthagiri NPS University" />

<sub>Sapthagiri NPS University · #14/5, Chikkasandra, Hesarghatta Main Road, Bengaluru 560057 · <a href="https://snpsu.edu.in">snpsu.edu.in</a></sub>

</div>
