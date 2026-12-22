"""UPG-581: the README's test count and the feature list's rows keep up with
what is built."""
import re

ROWS = {
    '| Google / Microsoft login |': ('UPG-55',),
    '| 2FA (TOTP) |': ('UPG-55',),
    '| Coupons |': ('UPG-56', 'UPG-505'),
    '| Judge dashboard |': ('UPG-04',),
    '| Judge scoring |': ('UPG-04',),
}


def _read(path):
    with open(path, encoding='utf-8') as fh:
        return fh.read()


def _last_full_run():
    """The count in the latest changelog line that gives one: "Full pytest on SQLite: 3,075 passed"."""
    recent = _read('docs/FEATURE_REVIEW.md').split('## Changelog (last 20)')[1]
    for text in (recent, _read('docs/archive/CHANGELOG.md')):
        counts = re.findall(r'[Ff]ull pytest[^:|]{0,60}: ([\d,]+) passed', text)
        if counts:
            return int(counts[-1].replace(',', ''))
    raise AssertionError('no changelog line gives a full run')


def test_the_readme_badge_is_not_behind_the_last_full_run():
    badge = int(re.search(r'badge/tests-(\d+)_passing', _read('README.md')).group(1))
    assert badge >= _last_full_run() > 2000


def test_the_feature_list_names_what_was_finished():
    lines = _read('docs/archive/FEATURE_REVIEW_DONE.md').splitlines()
    for start, items in ROWS.items():
        rows = [x for x in lines if x.startswith(start)]
        assert len(rows) == 1, start
        assert 'WORKING' in rows[0] and 'NOT CONNECTED' not in rows[0] and 'PARTLY BUILT' not in rows[0], rows[0]
        assert all(i in rows[0] for i in items), rows[0]
