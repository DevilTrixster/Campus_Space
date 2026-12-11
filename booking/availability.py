from datetime import datetime, timedelta

from .models import CLOSING_TIME, OPENING_TIME


def minutes(value):
    return value.hour * 60 + value.minute + value.second / 60 + value.microsecond / 60_000_000


def day_availability(bookings):
    segments, free = [], []
    cursor = OPENING_TIME
    origin = minutes(OPENING_TIME)
    duration = minutes(CLOSING_TIME) - origin

    for booking in bookings:
        if cursor < booking.starts_at:
            free.append((cursor, booking.starts_at))
        start, end = minutes(booking.starts_at), minutes(booking.ends_at)
        segments.append({
            "start": booking.starts_at,
            "end": booking.ends_at,
            "offset": f"{100 * (start - origin) / duration:.5f}",
            "width": f"{100 * (end - start) / duration:.5f}",
        })
        cursor = booking.ends_at

    if cursor < CLOSING_TIME:
        free.append((cursor, CLOSING_TIME))
    return {"segments": segments, "free": free}


def nearest_intervals(day, rooms, bookings_by_room, start, end):
    requested_start = datetime.combine(day, start)
    duration = datetime.combine(day, end) - requested_start
    options = []

    for room in rooms:
        for free_start, free_end in day_availability(bookings_by_room[room.pk])["free"]:
            earliest = datetime.combine(day, free_start)
            if free_start.second or free_start.microsecond:
                earliest = earliest.replace(second=0, microsecond=0) + timedelta(minutes=1)
            latest = datetime.combine(day, free_end.replace(second=0, microsecond=0)) - duration
            if earliest > latest:
                continue

            slot_start = min(max(requested_start, earliest), latest)
            slot_end = slot_start + duration
            shift = slot_start - requested_start
            options.append((shift, room, slot_start.time(), slot_end.time()))

    options.sort(key=lambda option: (abs(option[0]), option[0] < timedelta(0)))
    return [(room, start, end) for _, room, start, end in options[:3]]
