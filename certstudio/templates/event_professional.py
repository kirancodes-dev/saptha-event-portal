"""
certstudio/templates/event_professional.py — 50 professional certificates (UPG-824).

For training, internships, awards to staff, thanks, membership and permissions.
Each says its own words (“Certificate of Internship”); the pages are drawn by
_formal.py. A line: name | large title / the rest | kinds | page, style and
which of its fonts | colours | emblem | sentence | example event | example
department | more search words. After the example event may come other example
details (“; role: Member Secretary”). A heading gives the topic, and after ':'
the line before the name.
"""
from .. import library
from ._events import COLOURS, slug
from ._formal import FORMAL, Formal
from ._page import ready
from ._scene import SHELF_STYLE

SHELF = 'Professional'
CERTIFIED, AWARDED = 'This is to certify that', 'This award is proudly presented to'
UPRIGHT = {'letter', 'standing', 'curtain', 'spine', 'nightfall', 'record', 'summit', 'framed'}
COLOURS = dict(COLOURS, **{k: v for k, v in (row.split(' ', 1) for row in '''MARINE #10294d #b8902f #ffffff #7f9cc4
EMERALD #0d3f33 #b58b2c #fffefa #5f9c86
OXBLOOD #571320 #b78a3a #fffdf9 #b0606b
CARBON #1b1f27 #a98638 #ffffff #8a93a3
PETROL #0f3d4a #c07a2c #fdfefe #5b9aa8
CORPORATE #12305e #1f6fd0 #ffffff #6bb0f0
JADE #0f3b3a #14847a #fbfefd #6cc2b4
AUBERGINE #33173f #a57a35 #fffdfc #8d63a0'''.splitlines())})

TABLE = r'''
# Training and courses: This is to certify that
Course Completion | Certificate / of Completion | completion participation | guilloche Classic 0 | MARINE | icon-cap | has successfully completed the course **{{event}}**[, conducted by the {{department}}][ on **{{date}}**][, with grade **{{grade}}**]. | Data Analytics with Python | Centre for Continuing Education | course completion class study
Training Programme | Certificate / of Training | completion participation | sidebar Modern 2 | CORPORATE | icon-presentation | has attended and completed the training programme **{{event}}**[, conducted by the {{department}}][ on **{{date}}**]. | Business Communication | Training and Development Cell | corporate training staff programme company
Skill Development | Certificate / of Skill | completion participation merit | bevel Modern 0 | PETROL | icon-gears | has gained practical skill and passed the assessment in **{{event}}**[, held by the {{department}}][ on **{{date}}**]. | Electrical Installation | Skill Development Centre | skill vocational trade technical assessment
Professional Development | Certificate / of Professional Development | completion participation | halo Classic 3 | EMERALD | icon-growth | has earned[ **{{hours}} hours** of] continuing professional development by completing **{{event}}**[ on **{{date}}**]. | Outcome Based Education | Internal Quality Assurance Cell | cpd continuing professional development hours credit faculty
Online Learning | Certificate / of Online Learning | completion participation | plain Minimal 2 | CORPORATE | icon-laptop | has completed all lessons and tests of the online course **{{event}}**[, offered by the {{department}}][ on **{{date}}**]. | Introduction to Cloud Computing | Digital Learning Centre | online course e-learning mooc web digital
Certified Professional | Professional / Certification | completion merit | midnight Night 0 | MARINE | icon-certificate | has met every requirement of **{{event}}** and is recognised as a certified professional[, by the {{department}}][, from **{{date}}**]. | Project Management Essentials | School of Management | certified professional certification expert licence exam
Safety Training | Certificate / of Safety Training | completion participation | record Bold 2 | RUST | icon-hard-hat | has completed the training in workplace safety and knows the safe way to work, to use protective equipment and to act in an emergency. | Industrial Safety and First Aid | Safety Committee | safety training workplace fire first aid industrial emergency
Compliance Training | Certificate / of Compliance Training | completion participation | swiss Modern 7 | CARBON | icon-scales | has read, understood and passed the test on the rules and policies covered in **{{event}}**[, held by the {{department}}][ on **{{date}}**]. | Data Privacy and Workplace Ethics | Office of the Registrar | compliance policy rules ethics privacy posh law
Trainer Certification | Certified / Trainer | completion merit speaker | spine Elegant 3 | OXBLOOD | icon-board | has completed the train the trainer programme **{{event}}** and may teach it to others[, as certified by the {{department}}][ on **{{date}}**]. | Teaching with Technology | Faculty Development Centre | train the trainer instructor master facilitator teacher
Staff Induction | Certificate / of Induction | completion participation | quarter Modern 4 | JADE | icon-key | has completed the induction programme **{{event}}** and is warmly welcomed to the team[ of the {{department}}][ on **{{date}}**]. | New Faculty Orientation | Human Resources Office | induction onboarding orientation joining new staff welcome

# Internships and projects: This is to certify that
Internship Completion | Certificate / of Internship | completion participation | letter Classic 1 | MARINE | icon-briefcase | has successfully completed an internship in **{{event}}**[ at the {{department}}][, ending on **{{date}}**].\nDuring this time[ of **{{hours}} hours**] the work was regular, careful and of good quality. We wish them every success in their career. | Full Stack Web Development; hours: 240 | Centre for Industry Relations | internship intern company letter placement
Research Internship | Certificate / of Research Internship | completion participation | shielded Classic 6 | AUBERGINE | icon-microscope | has completed a research internship in **{{event}}**[ at the {{department}}][, ending on **{{date}}**][, on the topic **{{topic}}**]. | Materials Science; topic: Coatings that Resist Rust | Research and Development Cell | research internship laboratory scholar project
Industrial Training | Certificate / of Industrial Training | completion participation | ledger Modern 6 | PETROL | icon-gear | has completed the industrial training **{{event}}** and has taken part in the daily work of the plant with interest and discipline. | CNC Machining and Maintenance | Department of Mechanical Engineering | industrial training plant factory engineering inplant
Apprenticeship | Certificate / of Apprenticeship | completion participation | pillars Classic 0 | COCOA | icon-wrench | has served the full term of an apprenticeship in **{{event}}**[ with the {{department}}] and has learnt the trade well[. Given on **{{date}}**]. | Refrigeration and Air Conditioning | Skill Development Centre | apprenticeship apprentice trade craft technician
Project Completion | Certificate / of Project Completion | completion participation merit | stream Modern 1 | CORPORATE | icon-clipboard | has successfully completed the project[ **{{topic}}**] as part of **{{event}}**[, guided by the {{department}}][ and submitted on **{{date}}**]. | Capstone Projects 2026 | Department of Computer Science | project completion capstone final year client delivery
Research Fellowship | Fellowship / Award | merit special_mention completion | nightfall Night 4 | EMERALD | icon-books | has been selected as a fellow of **{{event}}**[ by the {{department}}], in recognition of excellent study and the promise of future work[. From **{{date}}**]. | Young Researchers Fellowship | Research and Development Cell | fellowship fellow scholar research grant
Industrial Visit Record | Certificate / of Industrial Visit | participation completion | orbit Modern 5 | OCEAN | icon-crane | has taken part in the industrial visit **{{event}}**[, arranged by the {{department}}][ on **{{date}}**]. | Power Grid Control Centre | Department of Electrical Engineering | industrial visit tour field study plant company
Work Experience | Certificate / of Experience | completion extension participation | letter Minimal 3 | CARBON | icon-contract | has worked with us[ as **{{role}}**][ in the {{department}}] for **{{event}}**[, until **{{date}}**].\nTheir conduct was good and their work was done with care and responsibility. We thank them and wish them well in all that they do next. | Admissions 2026; role: Office Assistant | Office of Admissions | work experience employment relieving service letter reference

# Staff awards: This award is proudly presented to
Employee of the Month | Employee / of the Month | merit special_mention winner | ribboned Elegant 6 | MARINE | icon-star | for excellent work, a helpful spirit and an example that others are glad to follow, honoured at **{{event}}**[ by the {{department}}][ on **{{date}}**]. | Staff Awards 2026 | Human Resources Office | employee month staff recognition best worker
Employee of the Year | Employee / of the Year | merit special_mention winner | midnight Night 4 | CARBON | icon-trophy | for outstanding work through the whole year, honoured at **{{event}}**[ on **{{date}}**][ by the {{department}}]. | Annual Staff Awards 2026 | Human Resources Office | employee year staff annual award best
Years of Service | Long Service / Award | merit special_mention extension | standing Classic 0 | OXBLOOD | icon-calendar | in grateful recognition of many years of loyal and devoted service[ to the {{department}}], honoured at **{{event}}**[ on **{{date}}**]. | Founders' Day 2026 | School of Engineering | years long service loyalty anniversary staff
Retirement Honour | Certificate / of Honour | special_mention merit extension | framed Elegant 2 | EMERALD | icon-sun | on the day of retirement, with deep thanks for a lifetime of teaching, work and friendship[ in the {{department}}], and every good wish for the years ahead. Given at the **{{event}}**[ on **{{date}}**]. | Farewell Ceremony | Department of Physics | retirement farewell superannuation lifetime honour
Outstanding Performance | Outstanding / Performance | merit special_mention winner | cardinal Modern 0 | PETROL | icon-chart | for results far above what was asked, shown in **{{event}}**[ with the {{department}}][ on **{{date}}**]. | Annual Performance Review | Human Resources Office | outstanding performance excellence achievement results
Leadership Award | Leadership / Award | merit special_mention winner | curtain Elegant 0 | AUBERGINE | icon-compass | for guiding people with clear thought, fairness and courage, shown in **{{event}}**[ with the {{department}}][ on **{{date}}**]. | Student Leadership Programme | Office of Student Affairs | leadership leader manager head captain
Sales Achievement | Sales / Achievement Award | merit special_mention winner | sidebar Bold 2 | RUST | icon-coins | for reaching and passing every target of **{{event}}**[ with the {{department}}][ on **{{date}}**]. | Admissions Drive 2026 | Marketing Office | sales target achievement business marketing revenue
Customer Service | Customer Service / Excellence Award | merit special_mention winner | stream Elegant 6 | JADE | icon-chat | for patience, kindness and quick help to everyone who asked, shown in **{{event}}**[ with the {{department}}][ on **{{date}}**]. | Help Desk 2026 | Student Services Office | customer service support care front office helpdesk
Team Excellence | Team Excellence / Award | merit special_mention winner | orbit Modern 0 | INDIGO | icon-people | for working together as one team and reaching a shared goal in **{{event}}**[ with the {{department}}][ on **{{date}}**]. | Accreditation Visit 2026 | Internal Quality Assurance Cell | team teamwork group together cooperation
Innovation at Work | Innovation / Award | merit special_mention winner | summit Modern 5 | IRIS | icon-bulb | for a new idea that makes the work of others better, shown in **{{event}}**[ on **{{date}}**][: **{{topic}}**]. | Ideas at Work 2026; topic: Paperless Gate Pass | Innovation Council | innovation idea creative improvement invention
Full Attendance | Perfect / Attendance | merit special_mention completion participation | plain Modern 8 | JADE | icon-clock | for being present every single day of **{{event}}**[, as recorded by the {{department}}][ until **{{date}}**]. | Academic Year 2025-26 | Department of Commerce | attendance punctual present regular every day
Rising Professional | Rising Star / Award | merit special_mention winner | bevel Bold 2 | AMBER | icon-growth | for quick learning, fresh energy and a very strong beginning, shown in **{{event}}**[ with the {{department}}][ on **{{date}}**]. | Annual Staff Awards 2026 | Human Resources Office | rising star newcomer promising young talent
Teaching Excellence | Teaching Excellence / Award | merit special_mention winner | deco Classic 5 | OXBLOOD | icon-book | for teaching with knowledge, patience and love for the subject, honoured at **{{event}}**[ on **{{date}}**]. | Teachers' Day 2026 | Office of the Vice Chancellor | teaching teacher faculty professor best excellence

# Thanks and appreciation: Presented with sincere thanks to
Guest Speaker | Certificate / of Appreciation | speaker | header Elegant 5 | MARINE | icon-stage-mic | for the inspiring talk[ on **{{topic}}**] given at **{{event}}**[, organised by the {{department}}][ on **{{date}}**]. | Industry Connect 2026; topic: Careers in Cloud Computing | Department of Computer Science | guest speaker talk lecture resource person keynote
Expert Trainer | Certificate / of Appreciation | speaker | swiss Elegant 6 | EMERALD | icon-presentation | for conducting **{{event}}** as an expert trainer[, at the {{department}}][ on **{{date}}**]. | Workshop on Machine Learning | Department of Information Science | trainer resource person workshop facilitator expert
Mentor Recognition | Certificate / of Mentorship | speaker coordinator judge volunteer | quarter Elegant 3 | AUBERGINE | icon-heart-hand | for generous time, honest advice and steady encouragement as a mentor in **{{event}}**[ with the {{department}}][ on **{{date}}**]. | Startup Mentoring Programme | Innovation and Entrepreneurship Cell | mentor guide coach advisor mentorship
Jury Member | Certificate / of Appreciation | judge | shielded Classic 3 | PETROL | icon-gavel | for serving on the jury of **{{event}}** with fairness and care[, at the {{department}}][ on **{{date}}**]. | National Innovation Contest | Innovation Council | jury judge panel evaluator adjudicator
Paper Reviewer | Certificate / of Reviewing | judge speaker | record Classic 7 | COCOA | icon-magnifier | for careful and timely review of the papers submitted to **{{event}}**. | International Conference on Computing | Research and Development Cell | reviewer paper journal conference peer review editor
Sponsor Recognition | Certificate / of Sponsorship | special_mention organiser volunteer | halo Classic 0 | CARBON | icon-handshake | for generous sponsorship that made **{{event}}** possible[, with thanks from the {{department}}][ on **{{date}}**]. | Annual Technical Fest | Student Council | sponsor sponsorship supporter company fund
Industry Partner | Certificate / of Partnership | special_mention organiser coordinator | guilloche Elegant 7 | JADE | icon-globe | for a partnership that opens new ways for our students, celebrated at **{{event}}**[ with the {{department}}][ on **{{date}}**]. | Industry Academia Meet | Centre for Industry Relations | partner partnership industry collaboration mou
Volunteer Service | Certificate / of Volunteer Service | volunteer extension | summit Modern 3 | EMERALD | icon-raised-hand | for giving time and effort freely as a volunteer at **{{event}}**[, for the {{department}}][, on **{{date}}**][: **{{hours}} hours**]. | Community Health Camp | National Service Scheme | volunteer service helper community hours
Donor Thanks | Certificate / of Gratitude | special_mention volunteer extension | framed Classic 3 | OXBLOOD | icon-gift | for a generous gift[ to the {{department}}] that will help many students for years to come, received at **{{event}}**[ on **{{date}}**]. | Alumni Meet 2026 | Scholarship Fund | donor donation gift philanthropy scholarship fund
Organising Committee | Certificate / of Appreciation | organiser coordinator volunteer | ribboned Modern 1 | INDIGO | icon-puzzle | for planning and running **{{event}}** as a member of the organising committee[ of the {{department}}][ on **{{date}}**]. | National Conference 2026 | School of Management | organising committee organiser convener coordinator team

# Membership and posts: This is to certify that
Membership | Certificate / of Membership | participation extension completion | header Classic 3 | EMERALD | icon-people | has been admitted as a member of **{{event}}**[, at the {{department}}][, from **{{date}}**], with all the rights and duties of a member. | Computer Society Student Chapter | Department of Computer Science | membership member society club association chapter
Life Membership | Certificate / of Life Membership | participation extension special_mention | standing Elegant 2 | MARINE | icon-crown | has been admitted as a life member of **{{event}}**[, at the {{department}}][, from **{{date}}**], and is welcome among us always. | Alumni Association | Office of Alumni Relations | life membership member alumni association permanent
Appointment | Certificate / of Appointment | coordinator organiser extension | pillars Elegant 8 | PETROL | icon-quill | is appointed[ as **{{role}}**] for **{{event}}**[ by the {{department}}][, with effect from **{{date}}**]. | Academic Council 2026-27; role: Member Secretary | Office of the Registrar | appointment appointed post office nomination
Office Bearer | Certificate / of Office | coordinator organiser volunteer extension | cardinal Classic 0 | OXBLOOD | icon-flag | has served[ as **{{role}}**] in **{{event}}**[ of the {{department}}][ until **{{date}}**], and has carried out every duty of the post well. | Student Council 2025-26; role: General Secretary | Office of Student Affairs | office bearer president secretary council class representative tenure
Campus Ambassador | Campus / Ambassador | volunteer coordinator participation extension | curtain Modern 1 | OCEAN | icon-megaphone | has represented **{{event}}** on campus with energy and responsibility[, for the {{department}}][, until **{{date}}**]. | Campus Connect 2026 | Student Council | campus ambassador representative brand outreach

# Permissions, quality and publication: This is to certify that
Authorised Partner | Certificate / of Authorisation | extension special_mention | ledger Classic 8 | OXBLOOD | icon-lock | is authorised to work with us and to act for **{{event}}**, as agreed between both sides, from the date shown below. | Skill Training Partner Network | Office of the Registrar | authorised authorization partner dealer agent centre licence
Accreditation | Certificate / of Accreditation | special_mention merit extension | deco Night 0 | MARINE | icon-check | has been examined and found to meet every requirement of **{{event}}**[, as confirmed by the {{department}}][ on **{{date}}**]. | Laboratory Standards Programme | Internal Quality Assurance Cell | accreditation accredited approved recognised standard assessment
Quality Excellence | Quality Excellence / Award | merit special_mention winner | nightfall Night 0 | CARBON | icon-target | for the highest quality in everyday work, seen and measured in **{{event}}**[ by the {{department}}][ on **{{date}}**]. | Quality Month 2026 | Internal Quality Assurance Cell | quality excellence standard audit improvement
Research Publication | Certificate / of Publication | merit completion speaker special_mention | spine Classic 7 | INDIGO | icon-pencil | is the author of a paper[, **{{topic}}**,] published in **{{event}}**[ by the {{department}}][ on **{{date}}**]. | Journal of Applied Sciences; topic: Low Cost Water Filters | Research and Development Cell | publication paper author journal book article research
'''


def _made():
    out, topic, given = [], '', ''
    for line in TABLE.strip().splitlines():
        if line.startswith('#'):
            topic, given = (part.strip('# ') for part in line.split(':'))
        if not line or line.startswith('#'):
            continue
        name, title, kinds, look, colours, emblem, sentence, event, host, words = (part.strip() for part in line.split(' | '))
        big, rest = title.split(' / ')
        event, *more = event.split('; ')
        drawn, style, n = look.split()
        page = Formal('portrait' if drawn in UPRIGHT else 'landscape', COLOURS[colours], style, int(n), library.piece(emblem)['id'], big, rest,
                      sentence.replace('\\n', '\n'), event,
                      AWARDED if sentence.startswith('for ') and given == CERTIFIED else given)
        FORMAL[drawn](page)
        words = ' '.join(dict.fromkeys(f'{name} {big} {rest} {words} {topic} professional formal official'.lower().replace(',', '').split()))
        template = ready(page, f'pro-{slug(name)}', name, SHELF, words, kinds)
        out.append(dict(template, topic=topic, style=SHELF_STYLE.get(style, style), show=dict({'event': event, 'department': host},
                                                                                        **dict(m.split(': ') for m in more))))
    return out


TEMPLATES = _made()
