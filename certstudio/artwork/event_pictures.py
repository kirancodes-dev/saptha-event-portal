"""
certstudio/artwork/event_pictures.py — one large picture for every kind of event (UPG-824).

Table tennis, yakshagana, a drone race, blood donation… in four colours that
follow the design: main, accent, paper, second accent. Skin keeps its own brown.
There are hundreds, so the build gives each a file of its own, which is read only
when a design has it. The outlines are in event_pictures.json, one on a line; a
picture's name is the event's.
"""
import json
import os

with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'event_pictures.json'), encoding='utf-8') as _file:
    PICTURES = json.load(_file)
