"""UPG-527: published results keep their places after the AI summaries run.

Publishing results starts the AI summaries in the background. They wrote their
own rank and average back to each team (a missing judge total counted as 0,
and ties got separate places), so a moment after publishing the boards changed.
"""
from tests.test_analytics_and_leaderboards import s  # noqa: F401  (the scored event)


def test_summaries_after_publishing_keep_the_shared_places(s):  # noqa: F811
    eid = s['mine']
    s['admin'].post(f'/coordinator/publish_results/{eid}')
    # What the background job does, run here so its result is checked every time
    r = s['admin'].post(f'/ai/generate_summaries/{eid}')
    assert r.status_code == 200, r.get_data(as_text=True)[:300]
    for team in ('Alpha', 'Bravo', 'Charlie'):
        reg = s['db'].collection('registrations').document(s['regs'][team]).get().to_dict()
        assert (reg['final_score'], reg['final_rank']) == (89.75, 1), team
        assert reg['ai_summary']                  # the summary itself is still written
