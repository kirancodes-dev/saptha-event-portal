# Testing SapthaEvent

The tests drive the real app on a real database: they create events, register students, scan tickets, score and
issue certificates through the same pages people use. How many there are, and the date of the last full run, are in
the [README](../README.md#quality).

## Before the first run

```bash
pip install -r requirements-dev.txt
python -m playwright install chromium   # for the tests that open pages in a browser
```

Nothing else to set up. The tests make their own SQLite file, run on India's time, and blank every mail, payment,
WhatsApp and AI setting first, so a run never sends anything, whatever is in your `.env`.

## Running

| What | Command |
|:--|:--|
| Everything | `python -m pytest -o addopts="" -q` |
| One file | `python -m pytest -o addopts="" -q tests/test_event_tools.py` |
| Tests whose name has a word | `python -m pytest -o addopts="" -q -k certificate` |
| Style checks | `ruff check .` |

Everything in one go takes a while. To finish sooner, give each part of the files its own terminal: every run makes
its own database, so SQLite runs don't disturb each other.

```bash
python -m pytest -o addopts="" -q $(ls tests/test_*.py | awk 'NR%4==0')   # then 1, 2 and 3
```

### On PostgreSQL

Production runs on PostgreSQL, which is stricter than SQLite about types and long text. Give the tests an **empty**
database made for them, never one with data in it:

```bash
createdb saptha_test
TEST_DATABASE_URL=postgresql://localhost/saptha_test python -m pytest -o addopts="" -q
```

Use a new empty database for each run, and one per part when running in parts.

## Where things are

| File | What it checks |
|:--|:--|
| `tests/test_every_event_type_journey.py` | Every kind of event: the wizard, approval, the organiser's tools, a bill, and a student registering |
| `tests/test_results_to_certificates.py` | A tournament and a cultural competition, from the wizard to the winner's certificate (athletics: `tests/test_athletics_chess.py`; a hackathon-style event: `tests/test_event_journey_real_db.py`) |
| `tests/test_universal_acceptance.py` | One long journey each for a hackathon, a conference, a workshop, a tournament and a cultural competition |
| `tests/test_integration_flow.py` | The core journey, and the helpers most tests use (`_login`, `_user`, `_create_event`) |
| `tests/test_refused_pages.py`, `tests/test_public_answers_hold_public_facts.py` | What a person may not open, and what an answer may not give away |
| `tests/test_repo_hygiene.py` | No secrets, databases or private files in the repository |
| `tests/test_releases.py`, `tests/test_one_code_line.py` | The release notes and the feature review agree |
| `tests/headless.py` | Helpers that serve the app and open it in a browser |
| `tests/conftest.py` | The shared set-up: database, clock, blanked settings, the `real_app` fixture |

## Writing a test

- Every acceptance criterion in [`FEATURE_REVIEW.md`](FEATURE_REVIEW.md) needs a test that passes, and a test is never
  deleted, skipped or weakened to get there.
- Use the `real_app` fixture (`flask_app, db = real_app`) and go through the page, not around it.
- All tests of a run share one database. Use `_unique('name')` for emails and titles, and remove an event that other
  tests would count.
- Check that the test fails without the change it is for.

## On GitHub

`.github/workflows/ci.yml` runs on every push to `master`, `main` or `develop` and on every pull request to `master` or
`main`: the style checks, a search of the whole history for secrets, and the tests.
