"""services_page_help.py — a short "How this page works" on every organiser page (UPG-561).

Kinnu asked that whenever a SPOC finds a page hard, the page itself should say
how to use it. Each entry matches a path and gives one line on what the page is
for and two or three short steps. The layout shows it folded under the page
title; it opens by itself the first time someone sees that page
(static/js/page-help.js remembers it in the browser).

`help_for(path, role)` returns {'key', 'purpose', 'steps'} or None. Where one path
serves two different pages, the template sets `page_help_key` to pick its own
text from NAMED (UPG-672). Students and
signed-out visitors get none: these are organiser pages. A page made for the
audience or a performer has its own text, never the organiser's (UPG-668).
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
    ('tools', rf'/spoc/event/{_EID}/tools',
     'The tools this event uses, such as submissions, judging or fixtures.',
     ['Tick what the event needs, untick what it doesn\'t, then press Save the tools.',
      'Unticking hides a tool and keeps what you saved in it.',
      'Use the links at the top to set up each tool.']),
    ('share', rf'/spoc/event/{_EID}/share',
     'The links and QR codes people use to find and register for the event.',
     ['Copy a link for WhatsApp or email, or download a QR code for posters.',
      'Use the same link everywhere, so everyone lands on the same page.']),
    ('volunteers', rf'/spoc/event/{_EID}/volunteers',
     'Volunteer shifts for this event.',
     ['Add the shifts you need, then share the volunteer sign-up.',
      'Check who signed up before the event day.']),
    ('od', rf'/spoc/event/{_EID}/od',
     'The on-duty (OD) list: who misses class for the event.',
     ['It fills in by itself as students register. Each of them can print their own letter from their account.',
      'Press Print to sign it for the office, or CSV for a spreadsheet.']),
    ('stay', rf'/spoc/event/{_EID}/stay',
     'Beds for participants who stay overnight.',
     ['Under Offer a stay, switch it on and list your blocks and their beds, then press Save.',
      'Requests come in as people register. Choose a block and type a room for each, then press Allot.']),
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
     'The ranking from the marks, ready to publish.',
     ['The places come from the marks by themselves. Check that Not scored yet is 0.',
      'Publish results shows them to participants and on the Results page.']),
    ('cert-designer', rf'/certificates/events/{_EID}/designer',
     'Design the certificates for this event.',
     ['Start from a template, then tap any text, colour or picture to change it. Each person\'s name fills in by itself.',
      'Your work is saved as you go. Preview shows it with real names.',
      'Press Use this design when it is ready, then go back to Certificates to make them for everyone.']),
    ('cert-designs', r'/certificates/studio',
     'Your certificate designs and the ready templates, in one place.',
     ['Search for a template by kind of event, colour or look, then tap it to open it.',
      'A design you made for one event can be used for the next: open it and press Use this design.']),
    ('cert-list', rf'/certificates/events/{_EID}/list',
     'Every certificate made for this event.',
     ['Search for a name to look at one certificate, to put a name or an email address right, or to take it back.',
      'Choose Not opened yet under Status to see who has not looked at theirs.',
      'Tick the ones you need, then email them again, or get them as one print file or a ZIP.']),
    ('cert-run', rf'/certificates/events/{_EID}/runs/{_EID}',
     'Certificates being made right now.',
     ['You can leave this page. The certificates keep being made.']),
    ('certificates', rf'/certificates/events/{_EID}',
     'Make and send certificates for this event.',
     ['Follow the steps from left to right: design, people, check, send. Each says what is done and what is missing.',
      'Look at the certificates in the check before you make them.',
      'Under Send you can plan a day and time, and remind people who have not opened theirs.']),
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
    ('rooms-check', rf'/spoc/room_allocation/{_EID}/review',
     'The last check before teams see their rooms.',
     ['Fix anything in red first, then press Allocate final.',
      'Until then only organisers can see the rooms.']),
    ('rooms', rf'/spoc/room_allocation/{_EID}',
     'Which room each team sits in.',
     ['List the rooms and their seats, then press Save rooms.',
      'Auto-fill the draft places every team. Move any you want to; only you see the draft.',
      'Final check & allocate shows what to fix, then tells the teams their rooms.']),
    ('jerseys', rf'/tournament/{_EID}/jerseys',
     'Every team\'s jersey numbers on one page.',
     ['Type the numbers, then save once for all teams. You are told if two players of a team share one.',
      'Scorers and the public score page show these numbers.']),
    ('round-panel', rf'/spoc/round_panel/{_EID}',
     'Run the event round by round.',
     ['Open a round, check who qualified, then move the qualifiers on.']),
    ('judging-audit', rf'/spoc/judging/audit/{_EID}',
     'Check the judges\' marks before you publish the results.',
     ['See who hasn\'t finished, and where the judges are far apart. Ask those judges first.',
      'If a judge knows an entry, they say so on their own page and it shows here. Give that entry to another judge.',
      'This page only compares. To correct a mark before the results are out, press Change a mark.']),
    ('judge-match', rf'/spoc/judging/matchmaker/{_EID}',
     'Match judges to entries.',
     ['Check the suggested matches, change any that should not be paired, then save.']),
    ('schedule', rf'/spoc/schedule/optimize/{_EID}',
     'See what clashes in the schedule.',
     ['For each clash, open the schedule, put in the free time shown here or choose another, and save.']),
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
    ('fixtures', rf'/(tournament|sports)/fixtures/{_EID}',
     'The fixtures, results and points table that everyone can see.',
     ['Share this page with the teams. Nobody needs to sign in to see it.',
      'To change a match or a score, open the event\'s tournament page.']),
    ('tournament', rf'/(tournament|sports)/{_EID}',
     'Teams, fixtures and scores for this sports event.',
     ['Check the team rosters first, then put the fixtures live.',
      'Open a match to score it.']),
    ('lineup', rf'/cultural/lineup/{_EID}',
     'The running order that everyone can see: who is on now and who is next.',
     ['Share this page or put it on a screen. Nobody needs to sign in to see it.',
      'To change the order, open the event\'s stage manager.']),
    ('performance', rf'/cultural/{_EID}/entry/{_EID}',
     'One performance: what it is, when its turn comes and how it did.',
     ['Fill in the details before the turn comes. They can\'t change after that.',
      'The turn, the place and the certificate show here by themselves.']),
    ('cultural', rf'/cultural/{_EID}(/score-sheet)?',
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

# Texts a page asks for by name, because its path doesn't tell which page it is:
# a kabaddi match and a volleyball match are both scored on .../score (UPG-672)
NAMED = {
    'sets-match': (
        'Score this match rally by rally.',
        ['Press +1 under the team that won the rally. It saves at once, and the public page shows it.',
         'Pressed the wrong side? Press Undo a point under that team.',
         'Each set, and the match, ends by itself when a team has won it.']),
    # Goals and points sports, and cricket before and after the toss (UPG-673)
    'live-match': (
        'Score this match as it is played.',
        ['When a side scores, press the + button under its name. It saves at once, and the public page shows it.',
         'After the first tap, two more buttons come up. Undo the last tap takes back a mistake.',
         'When the match is over, press End match and save the result.']),
    'cricket-toss': (
        'Say who bats first, then score ball by ball.',
        ['After the toss, press the button of the side that will bat first. The scoring buttons come next.']),
    'cricket-match': (
        'Score this match ball by ball.',
        ['After each ball, press its runs, Wicket, Wide +1 or No-ball +1. It saves at once.',
         'Pressed the wrong one? Press Undo the last ball.',
         'Overs, the target and the result are worked out for you. An innings ends by itself at the last wicket or over.']),
    # A concert or a play: nobody enters and nobody is marked (UPG-692)
    'show-stage': (
        'Who performs, and who is on stage now.',
        ['List the acts in the order they go on stage.',
         'On the day, press Call when an act goes on. The public line-up follows by itself.']),
}

_COMPILED = [(k, re.compile(rf'^{pat}/?$'), purpose, steps) for k, pat, purpose, steps in PAGES]

STAFF_ROLES = ('ClubSPOC', 'SPOC', 'UnitAdmin', 'EventOrganizer', 'EventCoordinator', 'Coordinator',
               'SuperAdmin', 'Super Admin', 'Admin', 'UniversityAdmin', 'IQACCoordinator', 'DepartmentAdmin')


def help_for(path, role, key=None):
    """The help for the page at `path`, or for the page called `key`, or None."""
    if role not in STAFF_ROLES or not path:
        return None
    if key in NAMED:
        purpose, steps = NAMED[key]
        return {'key': key, 'purpose': purpose, 'steps': list(steps)}
    for key, rx, purpose, steps in _COMPILED:
        if rx.match(path):
            return {'key': key, 'purpose': purpose, 'steps': list(steps)}
    return None
