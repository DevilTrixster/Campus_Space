from datetime import datetime, timezone as datetime_timezone
from uuid import NAMESPACE_URL, uuid5

from django.utils import timezone


def escape_text(value):
    return (
        value.replace("\\", "\\\\")
        .replace("\r\n", "\n")
        .replace("\r", "\n")
        .replace("\n", "\\n")
        .replace(";", "\\;")
        .replace(",", "\\,")
    )


def fold_line(line):
    output = bytearray()
    width = 0
    for character in line:
        encoded = character.encode("utf-8")
        if width + len(encoded) > 75:
            output.extend(b"\r\n ")
            width = 1
        output.extend(encoded)
        width += len(encoded)
    return bytes(output)


def utc_stamp(value):
    value = value.astimezone(datetime_timezone.utc)
    return f"{value.date().isoformat().replace('-', '')}T{value:%H%M%S}Z"


def booking_event(booking):
    zone = timezone.get_default_timezone()
    start = datetime.combine(booking.date, booking.starts_at, tzinfo=zone)
    end = datetime.combine(booking.date, booking.ends_at, tzinfo=zone)
    uid = uuid5(NAMESPACE_URL, f"campus-space/booking/{booking.pk}/{booking.created_at.isoformat()}")
    lines = (
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//Campus Space//Room Booking//RU",
        "BEGIN:VEVENT",
        f"UID:{uid}@campus-space.local",
        f"DTSTAMP:{utc_stamp(timezone.now())}",
        f"DTSTART:{utc_stamp(start)}",
        f"DTEND:{utc_stamp(end)}",
        f"SUMMARY:{escape_text(booking.room.name)} · Campus Space",
        f"LOCATION:{escape_text(booking.room.location)}",
        "END:VEVENT",
        "END:VCALENDAR",
    )
    return b"\r\n".join(fold_line(line) for line in lines) + b"\r\n"
