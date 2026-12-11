from django.db import migrations


def trigger(event, exclude_current):
    return f"""
        CREATE TRIGGER campus_booking_no_overlap_{event.lower()}
        BEFORE {event} ON booking_booking
        WHEN NEW.cancelled_at IS NULL AND EXISTS (
            SELECT 1 FROM booking_booking AS existing
            WHERE existing.room_id = NEW.room_id
              AND existing.date = NEW.date
              AND existing.cancelled_at IS NULL
              AND existing.starts_at < NEW.ends_at
              AND existing.ends_at > NEW.starts_at
              {exclude_current}
        )
        BEGIN
            SELECT RAISE(ABORT, 'campus_booking_overlap');
        END;
    """


class Migration(migrations.Migration):
    dependencies = [("booking", "0001_initial")]
    operations = [
        migrations.RunSQL(
            trigger("INSERT", ""),
            "DROP TRIGGER campus_booking_no_overlap_insert;",
        ),
        migrations.RunSQL(
            trigger("UPDATE", "AND existing.id <> OLD.id"),
            "DROP TRIGGER campus_booking_no_overlap_update;",
        ),
    ]
