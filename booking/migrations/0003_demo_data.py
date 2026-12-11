from datetime import date, time

from django.db import migrations


ROOMS = [
    ("coworking-a", "Коворкинг А", "coworking", "Библиотека · 2 этаж · 203", 8, ("wifi", "screen"),
     "Общий стол и экран для обсуждений, групповой работы и встреч студенческих команд."),
    ("coworking-b", "Коворкинг Б", "coworking", "Библиотека · 2 этаж · 207", 12, ("wifi", "projector"),
     "Пространство для воркшопов и командных презентаций с несколькими рабочими столами."),
    ("meeting", "Переговорная", "meeting", "Учебный корпус · 1 этаж · 108", 4, ("screen",),
     "Небольшая комната для собеседований, консультаций и обсуждений в узком кругу."),
    ("reading", "Читальный зал", "study", "Библиотека · 1 этаж · 104", 20, ("wifi",),
     "Тихий зал с большими столами для самостоятельной подготовки и учебных занятий."),
    ("project", "Проектная аудитория", "project", "Учебный корпус · 3 этаж · 312", 10, ("board",),
     "Аудитория со свободной расстановкой столов и доской для разбора задач и работы над проектами."),
]


def load_demo(apps, schema_editor):
    alias = schema_editor.connection.alias
    Room = apps.get_model("booking", "Room")
    Equipment = apps.get_model("booking", "Equipment")
    Booking = apps.get_model("booking", "Booking")
    equipment = {
        icon: Equipment.objects.using(alias).create(name=name, icon=icon, position=position)
        for position, (icon, name) in enumerate((
            ("wifi", "Wi-Fi"), ("screen", "Экран"), ("projector", "Проектор"), ("board", "Доска"),
        ), 1)
    }
    rooms = {}
    for position, (slug, name, kind, location, capacity, icons, description) in enumerate(ROOMS, 1):
        room = Room.objects.using(alias).create(
            slug=slug, name=name, kind=kind, location=location, capacity=capacity,
            description=description, photo=slug, position=position,
        )
        room.equipment.set(equipment[icon] for icon in icons)
        rooms[slug] = room

    for slug, hour in (("coworking-a", 12), ("meeting", 14)):
        Booking.objects.using(alias).create(
            room=rooms[slug], date=date(2026, 12, 8), starts_at=time(hour), ends_at=time(hour + 1),
            display_name="Занято по расписанию",
        )


class Migration(migrations.Migration):
    dependencies = [("booking", "0002_prevent_overlapping_bookings")]
    operations = [migrations.RunPython(load_demo)]
