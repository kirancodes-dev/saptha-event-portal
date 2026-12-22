"""services_page_help.py — a short "How this page works" on every organiser page (UPG-561).

Kinnu asked that whenever a SPOC finds a page hard, the page itself should say
how to use it. Each entry matches a path and gives one line on what the page is
for and two or three short steps. The layout shows it folded under the page
title; it opens by itself the first time someone sees that page
(static/js/page-help.js remembers it in the browser).

`help_for(path, role)` returns {'key', 'purpose', 'steps'} or None. Students and
signed-out visitors get none: these are organiser pages.
"""
import re

_EID = r'[^/]+'

# (key, path pattern, what the page is for, steps). First match wins, so the
# longer paths come before the shorter ones they start with.
PAGES = [
    ('console', r'/spoc/dashboard',
     'Your events, soonest first, with the next step for each.',
     ['Tap an event to open it. Its top row says where it stands, and the blue button moves it to the next stage.',
      'Coming up, Ended and All change which events you see. Search narrows the list as you type.',
      'Create an event, or jump straight to one, from the ⋮ menu.']),
    ('create', r'/spoc/create_event',
     'Start a new event in a few short steps.',
     ['Fill in each step and press Next. Fields marked * are needed; the rest can wait.',
      'The event is saved as a draft that only you and your admins can see.',
      'You can change anything later from the event\'s Edit page.']),
    ('review', rf'/spoc/event/{_EID}/review',
     'Check the event the way people will see it, before it goes live.',
     ['Read each section. If something is wrong, press Edit and fix it.',
      'When it looks right, use the button at the top to send it for approval or publish it.']),
    ('setup', rf'/spoc/event/{_EID}/setup',
     'Set up the parts this kind of event needs.',
     ['Work down the list. Each part says what it is for.',
      'Save each part as you go. Nothing is shown to participants until the event is published.']),
    ('share', rf'/spoc/event/{_EID}/share',
     'The links and QR codes people use to find and register for the event.',
     ['Copy a link for WhatsApp or email, or download a QR code for posters.',
      'Use the same link everywhere, so everyone lands on the same page.']),
    ('volunteers', rf'/spoc/event/{_EID}/volunteers',
     'Volunteer shifts for this event.',
     ['Add the shifts you need, then share the volunteer sign-up.',
      'Check who signed up before the event day.']),
    ('od', rf'/spoc/event/{_EID}/od',
     'On-duty letters for participants who miss class for the event.',
     ['Check the list of names, then issue the letters.']),
    ('stay', rf'/spoc/event/{_EID}/stay',
     'Rooms for guests who stay overnight.',
     ['Add the rooms you have, then give each guest a room.']),
    ('edit', rf'/spoc/edit_event/{_EID}',
     'Change the event\'s details.',
     ['Change what you need, then press Save at the bottom.',
      'Leaving the page without saving keeps the event as it was.']),
    ('registrations', rf'/coordinator/registrations/{_EID}(/edit/.*)?',
     'Everyone who registered for the event, and the waitlist.',
     ['Search or use the filters to find a person or a team.',
      'Use the buttons on a row to approve, move off the waitlist or edit that entry.',
      'Download the list from the top of the page when you need it offline.']),
    ('results', rf'/spoc/results/{_EID}',
     'Enter the winners and publish the results.',
     ['Pick the winner for each place, then save.',
      'Publishing shows the results to participants and on the Results page.']),
    ('cert-designer', rf'/certificates/events/{_EID}/designer',
     'Design the certificate for this event.',
     ['Drag text, logos and signatures where you want them. Each person\'s name fills in by itself.',
      'Use Preview to see one with a real name before you save.',
      'Save, then go back to Certificates to make them for everyone.']),
    ('cert-list', rf'/certificates/events/{_EID}/list',
     'Every certificate made for this event.',
     ['Search for a name to check or download one certificate.']),
    ('cert-run', rf'/certificates/events/{_EID}/runs/{_EID}',
     'Certificates being made right now.',
     ['You can leave this page. The certificates keep being made.']),
    ('certificates', rf'/certificates/events/{_EID}',
     'Make and send certificates for this event.',
     ['Check the design first. Open the designer if it needs a change.',
      'Choose who gets one, then make them.']),
    ('form-builder', rf'/forms/builder/{_EID}',
     'The questions people answer when they register.',
     ['Add a question, say if it is required, and drag questions to reorder them.',
      'Save, then open the registration page to try the form yourself.']),
    ('form-answers', rf'/forms/responses/{_EID}',
     'The answers people gave on the registration form.',
     ['Search or sort the table. Download it from the top of the page.']),
    ('analytics', r'/(spoc/)?analytics',
     'Registrations, attendance and feedback across your events.',
     ['The totals come first; the charts under them split the numbers by event.',
      'Point at a bar or a slice to see its exact number.']),
    ('budgets-one', rf'/budgets/{_EID}',
     'Money in and money out for this event.',
     ['Set the budget, then add each expense with its bill.',
      'Sponsor money goes under income.']),
    ('budgets', r'/spoc/budgets',
     'The budget of each of your events in one place.',
     ['Open an event to add its budget, expenses and sponsor money.']),
    ('profile', r'/spoc/profile',
     'Your club or unit details, shown on your event pages.',
     ['Keep the name, logo and contact up to date, then save.']),
    ('agenda', rf'/spoc/agenda/{_EID}',
     'The event\'s schedule of sessions.',
     ['Add each session with its time and place, then save.',
      'Participants see this schedule on the event page.']),
    ('rooms', rf'/spoc/room_allocation/{_EID}',
     'Which room each group or round uses.',
     ['Pick a room for each group, then save.']),
    ('round-panel', rf'/spoc/round_panel/{_EID}',
     'Run the event round by round.',
     ['Open a round, check who qualified, then move the qualifiers on.']),
    ('judging-audit', rf'/spoc/judging/audit/{_EID}',
     'Check the judges\' scores before you publish results.',
     ['Look for missing scores and scores far from the others, and ask that judge to check them.']),
    ('judge-match', rf'/spoc/judging/matchmaker/{_EID}',
     'Match judges to entries.',
     ['Check the suggested matches, change any that should not be paired, then save.']),
    ('schedule', rf'/spoc/schedule/optimize/{_EID}',
     'Find a timetable with no clashes.',
     ['Check the timetable it suggests and change anything that does not suit, then save.']),
    ('event-report', rf'/spoc/event_report/{_EID}',
     'A report of the event for your records and NAAC.',
     ['Check the numbers and text, then download or print it.']),
    ('ai-report', rf'/spoc/ai_report/{_EID}',
     'A written summary of how the event went.',
     ['Read it and correct anything that is wrong before you share it.']),
    ('feedback', rf'/feedback/(analytics|summary|view)/{_EID}',
     'What participants said about the event.',
     ['Read the comments and the ratings. Use them when you plan the next one.']),
    ('tournament-match', rf'/tournament/{_EID}/match/{_EID}/(score|live)',
     'Score this match as it is played.',
     ['Add points as they are scored.',
      'End the match when it is over, so the next round can use the result.']),
    ('tournament', rf'/(tournament|sports)/(fixtures/)?{_EID}',
     'Teams, fixtures and scores for this sports event.',
     ['Check the team rosters first, then put the fixtures live.',
      'Open a match to score it.']),
    ('cultural', rf'/cultural/(lineup/)?{_EID}(/.*)?',
     'Entries, the running order and scores for this cultural event.',
     ['Check the entries, set the running order, then open the score sheet on the day.']),
    ('tech', rf'/tech/{_EID}/(challenges/manage|test/manage|stage|tools)',
     'Run this part of the tech event.',
     ['Set it up before the event day, and try it once yourself.']),
    ('hackathon', rf'/spoc/hackathon/{_EID}',
     'Teams, submissions and judging for the hackathon.',
     ['Check the teams, open submissions when it starts, and close them at the deadline.']),
    ('proctor', rf'/spoc/proctor/{_EID}',
     'Watch an online test while it runs.',
     ['Keep this page open during the test to see how each person is doing.']),
]

_COMPILED = [(k, re.compile(rf'^{pat}/?$'), purpose, steps) for k, pat, purpose, steps in PAGES]

STAFF_ROLES = ('ClubSPOC', 'SPOC', 'UnitAdmin', 'EventOrganizer', 'EventCoordinator', 'Coordinator',
               'SuperAdmin', 'Super Admin', 'Admin', 'UniversityAdmin', 'IQACCoordinator', 'DepartmentAdmin')


def help_for(path, role):
    """The help for the page at `path`, or None."""
    if role not in STAFF_ROLES or not path:
        return None
    for key, rx, purpose, steps in _COMPILED:
        if rx.match(path):
            return {'key': key, 'purpose': purpose, 'steps': list(steps)}
    return None
