"""routes_room_calendar.py — /admin/venues/calendar (UPG-507)."""
import datetime

from flask import Blueprint, render_template, request

from models import db
from utils import login_required, role_required
import services_room_calendar as rc

room_calendar_bp = Blueprint('room_calendar', __name__)

SUPER_ROLES = ['SuperAdmin', 'Super Admin', 'UniversityAdmin']


@room_calendar_bp.route('/admin/venues/calendar')
@login_required
@role_required(SUPER_ROLES)
def calendar():
    start = rc.week_start(request.args.get('week'))
    data = rc.week(db, start)
    step = datetime.timedelta(days=7)
    return render_template('admin/room_calendar.html', data=data, start=start,
                           prev_week=(start - step).isoformat(), next_week=(start + step).isoformat(),
                           this_week=rc.week_start().isoformat())
