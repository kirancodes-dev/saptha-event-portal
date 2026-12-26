"""
certstudio/artwork/event_motifs.py — large pictures for one event each, and the ornaments that go with them (UPG-802).

A dancer, a robot, a football… in four colours that follow the design: main,
accent, paper, second accent. The outlines are in event_drawings.json, one
picture on a line. In a picture the middle of the box is the middle of the
drawing, so it can be put in a circle.
"""
import json
import os

with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'event_drawings.json'), encoding='utf-8') as _file:
    ART = json.load(_file)
