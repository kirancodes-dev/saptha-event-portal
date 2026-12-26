"""
certstudio/templates/event_awards.py — Awards: winners, honours and thanks (UPG-824).

One line for each template: picture and what tells it apart | who gets it | arrangement,
words, style, fonts and side | colours. _events.py says what each part means.
"""
from ._events import made

TEMPLATES = made('Awards', '''
# Winners
winner-cup | won | hive classic Modern 0 | ROYAL
winner-cup: Elegant | won | cornerstone classic Elegant 0 | NAVY
winner-cup: Classic | won | podium classic Classic 0 | GOLD
runner-up | won | letterhead headline Modern 8 | CHERRY
runner-up: Night | won | circuit headline Night 0 | GOLD
medal-set | won | rosette formal Classic 6 | GOLD
medal-set: Modern | won | comb classic Modern 4 turned | CRIMSON
podium | won | laurels named Elegant 3 | ROYAL
podium: Bold | won | slope classic Bold 3 | NAVY
crown | won | porthole named Elegant 4 | GOLD
crown: Classic | won | crown formal Classic 8 | BERRY
# Excellence
star-performer | excelled | neon headline Night 4 turned | GOLD
star-performer: Classic | excelled | garland formal Classic 2 | CHERRY
student-of-the-year | excelled | standard named Classic 4 turned | WINE
student-of-the-year: Elegant | excelled | diploma formal Elegant 2 | PLUM
student-of-the-year: Bold | excelled | ticket named Bold 4 | GOLD
innovation-award | excelled | hive named Modern 1 turned | GRAPHITE
innovation-award: Night | excelled | nocturne headline Night 4 | CHERRY
best-team | won | reel classic Bold 1 | INDIGO
best-team: Elegant | won | crescent classic Elegant 7 turned | BRONZE
rising-star | excelled | folio formal Classic 1 | ROYAL
rising-star: Bold | excelled | footage headline Bold 6 | CRIMSON
lifetime-achievement | excelled | window formal Elegant 1 | TEAL
lifetime-achievement: Bold | excelled | ribbonfall classic Bold 0 turned | GOLD
# Thanks
organiser | organised | rose headline Classic 6 | GOLD
organiser: Elegant | organised | cornerstone headline Elegant 5 turned | CHERRY
judge | judged | shield classic Classic 0 | PLUM
judge: Elegant | judged | aura ribbon Elegant 6 | WINE
speaker | spoke | watermark headline Classic 3 | GOLD
speaker: Elegant | spoke | notebook headline Elegant 1 turned | BRONZE
speaker: Bold | spoke | boom classic Bold 1 turned | CRIMSON
mentor | spoke | postcard headline Elegant 0 | CHERRY
mentor: Classic | spoke | cameo headline Classic 7 | GRAPHITE
sponsor | organised | brush headline Elegant 8 | INDIGO
sponsor: Bold | organised | badge classic Bold 8 | ROYAL
appreciation | helped | letterhead classic Modern 8 turned | PLUM
appreciation: Elegant | helped | rosewindow classic Elegant 3 | WINE
appreciation: Bold | helped | dome named Bold 3 | NAVY
best-volunteer | helped | torn named Bold 5 | TEAL
best-volunteer: Classic | helped | coat headline Classic 5 | FOREST
''')
