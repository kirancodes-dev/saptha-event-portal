"""
services_venue.py — Venue Hierarchy, Room Booking & Conflict Detection Engine
=============================================================================

Features:
1. Campus → Building → Room hierarchy management and seeding.
2. VenueBooking (room_id, event_id or session_id, start_time, end_time, status = hold|confirmed|cancelled).
3. Conflict detection:
   - Checks overlapping confirmed bookings on the same room.
   - Touching slots (e.g. 10:00–12:00 and 12:00–14:00) do NOT clash.
   - Cancelled bookings do not block.
   - All times parsed in Asia/Kolkata timezone and stored in UTC.
4. Per-event Google Calendar URL generation and RFC 5545 iCalendar (.ics) exports.
"""

import hashlib
import json
import logging
import uuid
import urllib.parse
from datetime import datetime, timezone, timedelta
from typing import Any, Dict, List, Optional, Tuple

logger = logging.getLogger(__name__)
try:
    from zoneinfo import ZoneInfo
except ImportError:
    from dateutil.tz import gettz as ZoneInfo

KOLKATA_TZ = ZoneInfo("Asia/Kolkata")


class VenueConflictError(Exception):
    """Raised when a room booking conflicts with an existing confirmed booking."""
    pass


# ── Timezone Helpers ─────────────────────────────────────────────────────────

def parse_to_utc(dt_input) -> datetime:
    """
    Parse a datetime string or object into a timezone-aware UTC datetime.
    If naive, assumes Asia/Kolkata timezone.
    """
    if dt_input is None:
        return datetime.now(timezone.utc)
    if isinstance(dt_input, datetime):
        if dt_input.tzinfo is None:
            dt_input = dt_input.replace(tzinfo=KOLKATA_TZ)
        return dt_input.astimezone(timezone.utc)

    # String input
    from dateutil import parser as dparser
    s = str(dt_input).strip()
    dt = dparser.parse(s)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=KOLKATA_TZ)
    return dt.astimezone(timezone.utc)


def format_kolkata(dt_utc) -> str:
    """Format a UTC datetime into human-readable Asia/Kolkata string."""
    if not dt_utc:
        return ""
    if isinstance(dt_utc, str):
        from dateutil import parser as dparser
        dt_utc = dparser.parse(dt_utc)
    if dt_utc.tzinfo is None:
        dt_utc = dt_utc.replace(tzinfo=timezone.utc)
    local_dt = dt_utc.astimezone(KOLKATA_TZ)
    return local_dt.strftime("%Y-%m-%d %I:%M %p IST")


def to_utc_iso(dt_input) -> str:
    """Convert input to standard ISO format in UTC."""
    return parse_to_utc(dt_input).isoformat()


# ── Overlap & Conflict Detection ─────────────────────────────────────────────

def slots_overlap(start_a: datetime, end_a: datetime, start_b: datetime, end_b: datetime) -> bool:
    """
    Return True if intervals [start_a, end_a] and [start_b, end_b] overlap.
    Touching slots (start_a == end_b or end_a == start_b) do NOT overlap.
    """
    return start_a < end_b and end_a > start_b


def check_room_conflict(
    db,
    room_id: str,
    start_time,
    end_time,
    exclude_booking_id: Optional[str] = None,
    exclude_event_id: Optional[str] = None,
) -> Tuple[bool, Optional[Dict[str, Any]]]:
    """
    Check if an overlapping confirmed booking exists for room_id.

    Returns:
        (True, conflict_details) if a clash exists.
        (False, None) if the slot is clear.
    """
    start_utc = parse_to_utc(start_time)
    end_utc = parse_to_utc(end_time)

    if start_utc > end_utc:
        return True, {
            "reason": "Invalid time interval: start_time must be before end_time."
        }
    if start_utc == end_utc:
        end_utc = start_utc + timedelta(hours=2)

    # Query all confirmed bookings for the room
    bookings_ref = db.collection("venue_bookings").where("room_id", "==", room_id).stream()

    for b in bookings_ref:
        b_data = b.to_dict()
        b_id = b.id

        # Check exclusion
        if exclude_booking_id and str(b_id) == str(exclude_booking_id):
            continue
        b_event_id = b_data.get("event_id") or b_data.get("eventId")
        if exclude_event_id and b_event_id and str(b_event_id) == str(exclude_event_id):
            continue

        # Cancelled bookings don't block
        status = (b_data.get("status") or "confirmed").strip().lower()
        if status == "cancelled":
            continue

        # Touching slots are fine; check confirmed overlap
        if status == "confirmed":
            b_start_raw = b_data.get("start_time") or b_data.get("startTime")
            b_end_raw = b_data.get("end_time") or b_data.get("endTime")
            if not b_start_raw or not b_end_raw:
                continue

            b_start = parse_to_utc(b_start_raw)
            b_end = parse_to_utc(b_end_raw)
            if b_end <= b_start:
                # A booking for an event saved without times holds its date like
                # the request does (2 hours from its start), so it still clashes (UPG-47)
                b_end = b_start + timedelta(hours=2)

            if slots_overlap(start_utc, end_utc, b_start, b_end):
                # Retrieve room and clashing event title
                room_doc = db.collection("rooms").document(room_id).get()
                room_name = room_doc.to_dict().get("name") if room_doc.exists else f"Room {room_id}"

                clashing_title = "Another Event"
                if b_event_id:
                    ev_doc = db.collection("events").document(str(b_event_id)).get()
                    if ev_doc.exists:
                        clashing_title = ev_doc.to_dict().get("title") or "Another Event"
                elif b_data.get("session_id"):
                    clashing_title = f"Session {b_data.get('session_id')}"

                return True, {
                    "booking_id": b_id,
                    "room_id": room_id,
                    "room_name": room_name,
                    "clashing_event_id": str(b_event_id) if b_event_id else None,
                    "clashing_event_title": clashing_title,
                    "start_ist": format_kolkata(b_start),
                    "end_ist": format_kolkata(b_end),
                    "message": (
                        f"Room clash: Room '{room_name}' is already booked for confirmed event "
                        f"'{clashing_title}' from {format_kolkata(b_start)} to {format_kolkata(b_end)}."
                    ),
                }

    return False, None


# ── Booking Management ───────────────────────────────────────────────────────

def create_or_update_venue_booking(
    db,
    *,
    room_id: str,
    start_time,
    end_time,
    event_id: Optional[str] = None,
    session_id: Optional[str] = None,
    status: str = "confirmed",
    notes: str = "",
    booking_id: Optional[str] = None,
    force: bool = False,
) -> Dict[str, Any]:
    """
    Create or update a room booking, validating conflicts if status is confirmed.
    """
    start_utc = parse_to_utc(start_time)
    end_utc = parse_to_utc(end_time)
    now_iso = datetime.now(timezone.utc).isoformat()
    status_clean = status.strip().lower()

    if status_clean == "confirmed" and not force:
        has_clash, clash_info = check_room_conflict(
            db,
            room_id=room_id,
            start_time=start_utc,
            end_time=end_utc,
            exclude_booking_id=booking_id,
            exclude_event_id=event_id,
        )
        if has_clash and clash_info:
            raise VenueConflictError(clash_info.get("message", "Room booking clash detected."))

    bid = booking_id or f"vb_{uuid.uuid4().hex[:12]}"
    booking_data = {
        "id": bid,
        "room_id": room_id,
        "roomId": room_id,
        "event_id": str(event_id) if event_id else None,
        "eventId": str(event_id) if event_id else None,
        "session_id": session_id,
        "sessionId": session_id,
        "start_time": start_utc.isoformat(),
        "startTime": start_utc.isoformat(),
        "end_time": end_utc.isoformat(),
        "endTime": end_utc.isoformat(),
        "status": status_clean,
        "notes": notes,
        "created_at": now_iso,
        "updated_at": now_iso,
    }

    db.collection("venue_bookings").document(bid).set(booking_data)

    # Link room_id to event if provided
    if event_id:
        try:
            ev_ref = db.collection("events").document(str(event_id))
            ev_doc = ev_ref.get()
            if ev_doc.exists:
                ev_ref.update({
                    "room_id": room_id,
                    "roomId": room_id,
                    "start_datetime": start_utc.isoformat(),
                    "startDatetime": start_utc.isoformat(),
                    "end_datetime": end_utc.isoformat(),
                    "endDatetime": end_utc.isoformat(),
                })
        except Exception:
            pass

    return booking_data


# ── Moving an event moves its room (UPG-651) ─────────────────────────────────

def _live_bookings(db, event_id) -> list:
    """The event's own bookings that still hold a room: (id, booking) pairs."""
    rows = db.collection("venue_bookings").where("event_id", "==", str(event_id)).stream()
    return [(b.id, d) for b, d in ((b, b.to_dict() or {}) for b in rows)
            if not (d.get("session_id") or d.get("sessionId"))
            and (d.get("status") or "confirmed").strip().lower() != "cancelled"]


def moved_times(event: Dict[str, Any], updates: Dict[str, Any]) -> Dict[str, Any]:
    """The stored start and end that go with a new day or time, for an edit form
    that asks only for those two; the event keeps its length. {} when neither
    changed, or when the day isn't a date."""
    from services_registration_state import india_time
    day = str(updates.get("date") or event.get("date") or "")[:10]
    clock = str(updates.get("time") or event.get("time") or "")[:5]
    if (day, clock) == (str(event.get("date") or "")[:10], str(event.get("time") or "")[:5]):
        return {}
    old_start = india_time(event.get("start_datetime"))[:16]
    try:
        start = datetime.fromisoformat(f"{day}T{clock or old_start[11:16] or '00:00'}")
    except ValueError:
        return {}
    try:
        before = datetime.fromisoformat(old_start)
        length = datetime.fromisoformat(india_time(event.get("end_datetime"))[:16]) - before
    except ValueError:
        before, length = None, timedelta(0)
    out = {"start_datetime": start.isoformat(), "end_datetime": (start + max(length, timedelta(0))).isoformat()}
    last = str(event.get("end_date") or "")[:10]
    if last and before and "end_date" not in updates:
        try:
            out["end_date"] = (datetime.fromisoformat(last) + (start.date() - before.date())).date().isoformat()
        except ValueError:
            pass
    return out


def _room_of(event: Dict[str, Any]) -> str:
    return str((event["room_id"] if "room_id" in event else event.get("roomId")) or "")


def clash_after(db, event_id: str, event: Dict[str, Any], updates: Dict[str, Any]) -> str:
    """Why the event can't move to where `updates` puts it, or '' when its room
    is free then or neither the room nor the time changes."""
    from services_registration_state import india_time
    new = {**event, **updates}
    room, start = _room_of(new), new.get("start_datetime") or new.get("date")
    same = all(india_time(new.get(k))[:16] == india_time(event.get(k))[:16] for k in ("start_datetime", "end_datetime"))
    if not room or not start or (same and room == _room_of(event)):
        return ""
    clash, info = check_room_conflict(db, room_id=room, start_time=start, end_time=new.get("end_datetime") or start,
                                      exclude_event_id=event_id)
    return ((info or {}).get("message") or (info or {}).get("reason")
            or "That room is already booked at that time.") if clash else ""


def move_booking(db, event_id: str, event: Dict[str, Any]) -> str:
    """Make the event's room booking say what the saved `event` says: moved with
    it, made when a room was added, released when the room was taken away. A
    tentative booking stays tentative and a confirmed one confirmed. '' when
    done, else what to tell the person who saved the event."""
    try:
        _move_booking(db, event_id, event)
        return ""
    except Exception as exc:
        logger.warning("Room booking of event %s not moved: %s", event_id, exc)
        return "The event is saved, but its room couldn't be booked for the new time. Choose the room again."


def _move_booking(db, event_id: str, event: Dict[str, Any]) -> None:
    # A booking writes these a second time in another spelling: keep both the same
    twins = {twin: event.get(name) for name, twin in (("room_id", "roomId"), ("start_datetime", "startDatetime"),
                                                      ("end_datetime", "endDatetime"))
             if name in event and event.get(twin) and event.get(twin) != event.get(name)}
    if twins:
        db.collection("events").document(str(event_id)).update(twins)
    room, start = _room_of(event), event.get("start_datetime") or event.get("date")
    live = _live_bookings(db, event_id)
    now_iso = datetime.now(timezone.utc).isoformat()
    if not room or not start:
        for bid, _ in ([] if room else live):
            db.collection("venue_bookings").document(bid).update({"status": "cancelled", "updated_at": now_iso})
        return
    status = (event.get("status") or "").strip().lower()
    if not live:
        if status != "cancelled":
            create_or_update_venue_booking(
                db, room_id=room, start_time=start, end_time=event.get("end_datetime") or start, event_id=event_id,
                status="tentative" if status in ("", "draft", "pending_approval", "rejected") else "confirmed",
                notes=f"Booking for event '{event.get('title', '')}'")
        return
    begins, ends = parse_to_utc(start).isoformat(), parse_to_utc(event.get("end_datetime") or start).isoformat()
    for bid, _ in live:
        db.collection("venue_bookings").document(bid).update({
            "room_id": room, "roomId": room, "start_time": begins, "startTime": begins,
            "end_time": ends, "endTime": ends, "updated_at": now_iso})


# ── Seeding Helper ───────────────────────────────────────────────────────────

def seed_default_venues(db) -> Dict[str, int]:
    """
    Seed standard campus, buildings, and rooms if they do not already exist.
    """
    now_iso = datetime.now(timezone.utc).isoformat()
    counts = {"campuses": 0, "buildings": 0, "rooms": 0}

    # 1. Campus
    campus_id = "campus-main"
    campus_doc = db.collection("campuses").document(campus_id).get()
    if not campus_doc.exists:
        db.collection("campuses").document(campus_id).set({
            "id": campus_id,
            "organization_id": "default",
            "name": "Main Campus",
            "slug": "main-campus",
            "address": "Sapthagiri NPS University, Chikkabanavara, Bangalore - 560090",
            "created_at": now_iso,
            "updated_at": now_iso,
        })
        counts["campuses"] += 1

    # 2. Buildings
    buildings = [
        {"id": "bldg-acad-a", "campus_id": campus_id, "name": "Academic Block A", "code": "BLOCK-A"},
        {"id": "bldg-eng", "campus_id": campus_id, "name": "Science & Engineering Block", "code": "BLOCK-ENG"},
        {"id": "bldg-sac", "campus_id": campus_id, "name": "Student Activity Center", "code": "SAC"},
    ]
    for b in buildings:
        doc = db.collection("buildings").document(b["id"]).get()
        if not doc.exists:
            db.collection("buildings").document(b["id"]).set({
                "id": b["id"],
                "campus_id": b["campus_id"],
                "name": b["name"],
                "code": b["code"],
                "created_at": now_iso,
                "updated_at": now_iso,
            })
            counts["buildings"] += 1

    # 3. Rooms
    rooms = [
        {
            "id": "room-auditorium",
            "building_id": "bldg-sac",
            "name": "Main Auditorium",
            "room_number": "AUD-01",
            "capacity": 800,
            "type": "auditorium",
            "facilities": ["Projector", "Sound System", "AC", "Stage Lighting", "Live Stream Setup"],
        },
        {
            "id": "room-seminar-1",
            "building_id": "bldg-acad-a",
            "name": "Seminar Hall 1",
            "room_number": "SH-101",
            "capacity": 150,
            "type": "seminar_hall",
            "facilities": ["Projector", "Sound System", "AC", "Podium"],
        },
        {
            "id": "room-cs-lab-301",
            "building_id": "bldg-eng",
            "name": "CS Lab 301",
            "room_number": "CS-301",
            "capacity": 60,
            "type": "lab",
            "facilities": ["Desktop PCs", "High-speed Internet", "Projector", "AC"],
        },
        {
            "id": "room-mech-workshop",
            "building_id": "bldg-eng",
            "name": "Mech Workshop",
            "room_number": "MW-102",
            "capacity": 40,
            "type": "lab",
            "facilities": ["Toolsets", "Safety Gear", "Workbenches"],
        },
        {
            "id": "room-amphitheatre",
            "building_id": "bldg-sac",
            "name": "Open Amphitheatre",
            "room_number": "OAT-01",
            "capacity": 500,
            "type": "outdoor",
            "facilities": ["Open Air Seating", "PA System", "Spotlights"],
        },
        {
            "id": "room-class-204",
            "building_id": "bldg-acad-a",
            "name": "Classroom 204",
            "room_number": "CR-204",
            "capacity": 70,
            "type": "classroom",
            "facilities": ["Smart Board", "Projector", "Whiteboard"],
        },
    ]

    for r in rooms:
        doc = db.collection("rooms").document(r["id"]).get()
        if not doc.exists:
            db.collection("rooms").document(r["id"]).set({
                "id": r["id"],
                "building_id": r["building_id"],
                "name": r["name"],
                "room_number": r["room_number"],
                "capacity": r["capacity"],
                "type": r["type"],
                "facilities": r["facilities"],
                "facilities_json": json.dumps(r["facilities"]),
                "created_at": now_iso,
                "updated_at": now_iso,
            })
            counts["rooms"] += 1

    return counts


# ── Calendar & Export Helpers ────────────────────────────────────────────────

def calendar_times(event: Dict[str, Any]):
    """When the event starts and ends, in UTC, for every calendar link and file
    (UPG-660): its stored start and end, else its day with its time of day.
    With no end it's given two hours, on its last day (UPG-746)."""
    from datetime import timedelta

    def moment(day, clock):
        day, clock = str(day or '').strip()[:10], str(clock or '').strip()
        for text in ([f'{day} {clock}'] if clock else []) + [day]:
            try:
                return parse_to_utc(text) if day else None
            except (ValueError, OverflowError):   # a time typed in words: the day alone
                continue
        return None

    start = (parse_to_utc(event["start_datetime"]) if event.get("start_datetime")
             else moment(event.get("date"), event.get("time"))) or datetime.now(timezone.utc)
    end = (parse_to_utc(event["end_datetime"]) if event.get("end_datetime")
           else moment(event.get("end_date") or event.get("date"), event.get("end_time")) if event.get("end_time")
           else None)
    if not end or end <= start:
        end = start + timedelta(hours=2)
    last_day = str(event.get("end_date") or "").strip()[:10]
    closing = moment(last_day, event.get("end_time") or event.get("time")) if last_day else None
    if closing and closing > end:                # it goes on after the day it starts
        end = closing if event.get("end_time") else closing + timedelta(hours=2)
    return start, end


def get_google_calendar_url(event_data: Dict[str, Any]) -> str:
    """Generate a direct 'Add to Google Calendar' URL."""
    title = event_data.get("title") or event_data.get("name") or "Campus Event"
    desc = event_data.get("description") or ""
    venue = event_data.get("room_name") or event_data.get("venue") or "Sapthagiri NPS University"

    start_dt, end_dt = calendar_times(event_data)

    fmt_start = start_dt.strftime("%Y%m%dT%H%M%SZ")
    fmt_end = end_dt.strftime("%Y%m%dT%H%M%SZ")

    params = {
        "action": "TEMPLATE",
        "text": title,
        "dates": f"{fmt_start}/{fmt_end}",
        "details": desc[:500],
        "location": venue,
    }
    return f"https://calendar.google.com/calendar/render?{urllib.parse.urlencode(params)}"


def _ics_text(value: Any) -> str:
    """Typed words as calendar apps read them: a comma, a semicolon or a line break is
    text, never the start of another line of the file (RFC 5545, UPG-292)."""
    text = str(value or "").replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,")
    return " ".join("".join(c if c >= " " and c != "\x7f" else " " for c in text).split())


def _ics_line(line: str) -> str:
    """A line of at most 75 bytes; what is longer goes on in the next, after a space."""
    parts, now = [], ""
    for c in line:
        if len((now + c).encode("utf-8")) > (75 if not parts else 74):
            parts.append(now)
            now = ""
        now += c
    return "\r\n ".join(parts + [now])


def generate_event_ics(event_data: Dict[str, Any]) -> str:
    """Generate RFC 5545 iCalendar format for a single event."""
    title = _ics_text(event_data.get("title") or event_data.get("name") or "Campus Event")
    desc = _ics_text(event_data.get("description"))
    venue = _ics_text(event_data.get("room_name") or event_data.get("venue") or "Sapthagiri NPS University")
    ev_id = event_data.get("id") or "event"

    start_dt, end_dt = calendar_times(event_data)

    dt_stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    dt_start = start_dt.strftime("%Y%m%dT%H%M%SZ")
    dt_end = end_dt.strftime("%Y%m%dT%H%M%SZ")
    uid = f"event-{ev_id}@events.snpsu.edu.in"

    ics = (
        "BEGIN:VCALENDAR\r\n"
        "VERSION:2.0\r\n"
        "PRODID:-//SapthaEvent//Universal Event OS//EN\r\n"
        "CALSCALE:GREGORIAN\r\n"
        "METHOD:PUBLISH\r\n"
        "BEGIN:VEVENT\r\n"
        f"UID:{uid}\r\n"
        f"DTSTAMP:{dt_stamp}\r\n"
        f"DTSTART:{dt_start}\r\n"
        f"DTEND:{dt_end}\r\n"
        f"{_ics_line('SUMMARY:' + title)}\r\n"
        f"{_ics_line('DESCRIPTION:' + desc)}\r\n"
        f"{_ics_line('LOCATION:' + venue)}\r\n"
        "STATUS:CONFIRMED\r\n"
        "END:VEVENT\r\n"
        "END:VCALENDAR\r\n"
    )
    return ics


def generate_calendar_feed_ics(events_list: List[Dict[str, Any]], calendar_name: str = "My Campus Events", link_to=None) -> str:
    """Generate an RFC 5545 calendar feed of several events; `link_to(event)` is the address of its page."""
    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//SapthaEvent//Personal Feed//EN",
        "CALSCALE:GREGORIAN",
        "METHOD:PUBLISH",
        f"X-WR-CALNAME:{_ics_text(calendar_name)}",
        "X-WR-TIMEZONE:Asia/Kolkata",
    ]
    dt_stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")

    for ev in events_list:
        title = _ics_text(ev.get("title") or ev.get("name") or "Event")
        desc = _ics_text(ev.get("description"))
        venue = _ics_text(ev.get("room_name") or ev.get("venue") or "Sapthagiri NPS University")
        ev_id = ev.get("id") or uuid.uuid4().hex[:8]

        start_dt, end_dt = calendar_times(ev)

        dt_start = start_dt.strftime("%Y%m%dT%H%M%SZ")
        dt_end = end_dt.strftime("%Y%m%dT%H%M%SZ")
        uid = f"feed-{ev_id}@events.snpsu.edu.in"

        lines.extend([
            "BEGIN:VEVENT",
            f"UID:{uid}",
            f"DTSTAMP:{dt_stamp}",
            f"DTSTART:{dt_start}",
            f"DTEND:{dt_end}",
            _ics_line(f"SUMMARY:{title}"),
            _ics_line(f"DESCRIPTION:{desc}"),
            _ics_line(f"LOCATION:{venue}"),
            *([_ics_line(f"URL:{link_to(ev)}")] if link_to else []),
            "STATUS:CONFIRMED",
            "END:VEVENT",
        ])

    lines.append("END:VCALENDAR\r\n")
    return "\r\n".join(lines)


# ── Change Notification Trigger ──────────────────────────────────────────────

def notify_event_details_changed(
    db,
    *,
    event_id: str,
    previous_data: Dict[str, Any],
    new_data: Dict[str, Any],
) -> int:
    """
    Checks if an event's venue, room, date, or time has changed.
    If so, notifies all registered participants through services_automation / routes_notifications_v2
    exactly once per participant.

    Returns the number of participants notified.
    """
    if not previous_data or not new_data:
        return 0

    prev_venue = str(previous_data.get("venue") or "").strip()
    new_venue = str(new_data.get("venue") or "").strip()
    prev_room = str(previous_data.get("room_id") or previous_data.get("roomId") or "").strip()
    new_room = str(new_data.get("room_id") or new_data.get("roomId") or "").strip()
    prev_date = str(previous_data.get("date") or "").strip()
    new_date = str(new_data.get("date") or "").strip()
    prev_time = str(previous_data.get("time") or "").strip()
    new_time = str(new_data.get("time") or "").strip()
    from services_registration_state import event_when, india_time
    # The same moment in another spelling (a booking keeps it in UTC) is no change (UPG-648)
    prev_start = india_time(previous_data.get("start_datetime") or previous_data.get("startDatetime"))[:16]
    new_start = india_time(new_data.get("start_datetime") or new_data.get("startDatetime"))[:16]

    venue_changed = (new_venue and new_venue != prev_venue) or (new_room and new_room != prev_room)
    time_changed = (new_date and new_date != prev_date) or (new_time and new_time != prev_time) or (new_start and new_start != prev_start)

    if not venue_changed and not time_changed:
        return 0

    # Determine display info
    event_title = new_data.get("title") or previous_data.get("title") or "Event"
    display_venue = new_data.get("room_name") or new_data.get("venue") or prev_venue or "Campus"
    display_time = event_when(new_data) or prev_date or "Scheduled Date"

    changes = []
    if venue_changed:
        changes.append(f"Venue updated to '{display_venue}'")
    if time_changed:
        changes.append(f"Date/Time updated to '{display_time}'")
    change_summary = "; ".join(changes)

    try:
        from services_automation import NotificationAutomationEngine
        regs = list(db.collection("registrations").where("event_id", "==", str(event_id)).stream())
        notified_emails = set()
        count = 0

        from services_recipients import registration_people
        for r in regs:
            rd = r.to_dict()
            if (rd.get("status") or "").strip().lower() == "cancelled":
                continue
            import services_entry   # not on the SPOC's entry list: told nothing more (UPG-214)
            if services_entry.left_out(new_data, rd):
                continue
            # The lead and every team member, once each (UPG-48)
            for email, recipient_name, _phone in registration_people(rd):
                if email in notified_emails:
                    continue
                notified_emails.add(email)
                context = {
                    "recipient_email": email,
                    "recipient_name": recipient_name,
                    "event_title": event_title,
                    "venue_name": display_venue,
                    "start_time": display_time,
                    "link": f"/event/{event_id}",
                    "event_id": str(event_id),   # a portal-only event sends no email (UPG-195)
                }
                custom_rule = {
                    "title": f"Update: {event_title}",
                    "message": f"Hello {recipient_name}, important schedule change for '{event_title}': {change_summary}.",
                    "notif_type": "event_reminder",
                    "channels": ["in_app", "email", "push"],   # push for subscribers (UPG-157)
                }
                # Stable across processes (hash() isn't): the same change is sent once
                change_id = hashlib.sha256(
                    f"{prev_venue}|{prev_room}|{prev_date}|{prev_time}|{prev_start}>"
                    f"{new_venue}|{new_room}|{new_date}|{new_time}|{new_start}".encode()).hexdigest()[:16]
                idempotency_key = f"event_change_{event_id}_{email}_{change_id}"
                NotificationAutomationEngine.dispatch_trigger(
                    db,
                    trigger_name="on_event_details_changed",
                    context=context,
                    custom_rule=custom_rule,
                    idempotency_key=idempotency_key,
                )
                if _phone:   # WhatsApp too, once, if they opted in (UPG-147)
                    from services_whatsapp import notify
                    from utils_email import _base_url
                    notify(db, 'event_changed', _phone, {
                        'name': recipient_name, 'event': event_title, 'change': change_summary,
                        'event_link': f"{_base_url().rstrip('/')}/event/{event_id}"}, key=f"{event_id}:{change_id}")
                count += 1
        return count
    except Exception as e:
        import logging
        logging.getLogger(__name__).error(f"Failed to notify participants of event change: {e}")
        return 0

