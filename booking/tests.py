from datetime import time

from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction
from django.test import Client, TestCase
from django.urls import reverse

from .forms import DEMO_DATE
from .models import Booking, Room


class HackathonScenarioTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.room = Room.objects.get(slug="coworking-a")
        cls.room_url = reverse("room", args=[cls.room.slug])
        cls.bookings_url = reverse("my_bookings")

    def book(self, start="13:00", end="14:00", **kwargs):
        data = {
            "date": DEMO_DATE.isoformat(), "starts_at": start, "ends_at": end,
            "display_name": "Команда Вектор", "phone_number": "8 (900) 000-00-00",
        }
        return self.client.post(self.room_url, data | kwargs, follow=True)

    def test_exact_seed_catalog_and_schedule(self):
        response = self.client.get(reverse("catalog"))
        actual = {
            room.name: (room.capacity, [item.name for item in room.equipment.all()])
            for room in response.context["rooms"]
        }
        self.assertEqual(actual, {
            "Коворкинг А": (8, ["Wi-Fi", "Экран"]),
            "Коворкинг Б": (12, ["Wi-Fi", "Проектор"]),
            "Переговорная": (4, ["Экран"]),
            "Читальный зал": (20, ["Wi-Fi"]),
            "Проектная аудитория": (10, ["Доска"]),
        })
        self.assertTrue(all(room.location for room in response.context["rooms"]))
        response = self.client.get(reverse("schedule"))
        self.assertContains(response, "Занято: 12:00–13:00")
        self.assertContains(response, "Занято: 14:00–15:00")

    def test_search_filters_and_time_transfer(self):
        response = self.client.get(reverse("catalog"), {"q": "КОВОРКИНГ", "capacity": 8, "starts_at": "12:30", "ends_at": "13:30"})
        self.assertEqual([room.slug for room in response.context["rooms"]], ["coworking-b"])
        self.assertContains(response, "/rooms/coworking-b/?date=2026-12-08&amp;starts_at=12%3A30&amp;ends_at=13%3A30")
        response = self.client.get(reverse("catalog"), {"equipment": self.room.equipment.get(name="Экран").pk, "kind": "meeting"})
        self.assertEqual([room.slug for room in response.context["rooms"]], ["meeting"])

    def test_filter_requires_both_bounds(self):
        response = self.client.get(reverse("catalog"), {"starts_at": "13:00"})
        self.assertContains(response, "Укажите начало и окончание.")

    def test_adjacent_interval_is_saved_and_visible(self):
        response = self.book()
        self.assertRedirects(response, self.bookings_url)
        self.assertContains(response, "Команда Вектор")
        self.assertContains(response, "13:00–14:00")
        self.assertTrue(Booking.objects.active().filter(room=self.room, starts_at=time(13)).exists())

    def test_intersection_is_rejected(self):
        self.book()
        response = self.book("12:30", "13:30")
        self.assertContains(response, "Это время уже занято.")
        self.assertEqual(Booking.objects.active().filter(room=self.room).count(), 2)

    def test_wrong_times_and_empty_name_are_rejected(self):
        for start, end, expected in (
            ("15:00", "14:00", "Окончание должно быть позже начала."),
            ("15:00", "15:00", "Окончание должно быть позже начала."),
            ("08:59", "10:00", "Укажите время с 09:00 до 18:00."),
            ("17:00", "18:01", "Укажите время с 09:00 до 18:00."),
            ("13:00:30", "14:00", "Укажите время в формате ЧЧ:ММ."),
        ):
            with self.subTest(start=start, end=end):
                self.assertContains(self.book(start, end), expected)
        self.assertTrue(self.book(display_name="  ").context["form"].errors.get("display_name"))
        self.assertEqual(Booking.objects.filter(room=self.room).count(), 1)

    def test_phone_is_required_and_normalized(self):
        self.assertContains(self.book(phone_number=""), "Укажите номер телефона.")
        for invalid in ("телефон", "12345", "+7 900 000", "+79000000000 ext 1", "+0123456789"):
            with self.subTest(phone=invalid):
                self.assertContains(self.book(phone_number=invalid), "Укажите номер с кодом страны")
        self.assertEqual(Booking.objects.filter(room=self.room).count(), 1)

        self.assertRedirects(self.book(), self.bookings_url)
        self.assertRedirects(self.book("14:00", "15:00", phone_number="+44 (7700) 900-123"), self.bookings_url)
        phones = Booking.objects.filter(room=self.room, owner_key__isnull=False).values_list("phone_number", flat=True)
        self.assertEqual(list(phones), ["+79000000000", "+447700900123"])

    def test_phone_visibility_is_limited_to_owner_and_admin(self):
        response = self.book()
        booking = Booking.objects.get(room=self.room, starts_at=time(13))
        self.assertContains(response, f'tel:{booking.phone_number}')
        self.assertIn("no-store", response["Cache-Control"])
        self.assertNotContains(self.client.get(reverse("schedule")), booking.phone_number)
        self.assertNotContains(self.client.get(reverse("booking_calendar", args=[booking.pk])), booking.phone_number)
        other = Client()
        other.get(self.room_url)
        self.assertNotContains(other.get(self.bookings_url), booking.phone_number)

        admin = get_user_model().objects.create_superuser(username="campus-admin")
        other.force_login(admin)
        self.assertContains(other.get(reverse("admin:booking_booking_change", args=[booking.pk])), booking.phone_number)

    def test_cancellation_releases_time_and_preserves_history(self):
        self.book()
        booking = Booking.objects.get(room=self.room, starts_at=time(13))
        cancel_url = reverse("cancel_booking", args=[booking.pk])
        self.assertEqual(self.client.get(cancel_url).status_code, 405)
        for _ in range(2):
            self.assertRedirects(self.client.post(cancel_url), self.bookings_url)
        booking.refresh_from_db()
        self.assertIsNotNone(booking.cancelled_at)
        self.assertContains(self.client.get(self.bookings_url + "?status=cancelled"), "13:00–14:00")
        self.assertRedirects(self.book(), self.bookings_url)
        self.assertEqual(Booking.objects.active().filter(room=self.room, starts_at=time(13)).count(), 1)

    def test_other_session_cannot_see_or_cancel_booking(self):
        self.book()
        booking = Booking.objects.get(room=self.room, starts_at=time(13))
        other = Client()
        other.get(self.room_url)
        self.assertNotContains(other.get(self.bookings_url), "Команда Вектор")
        self.assertEqual(other.post(reverse("cancel_booking", args=[booking.pk])).status_code, 404)
        booking.refresh_from_db()
        self.assertIsNone(booking.cancelled_at)

    def test_post_requires_csrf_token(self):
        response = Client(enforce_csrf_checks=True).post(self.room_url, {"date": DEMO_DATE.isoformat()})
        self.assertEqual(response.status_code, 403)

    def test_database_guards_insert_and_update(self):
        data = {"room": self.room, "date": DEMO_DATE, "starts_at": time(11), "ends_at": time(12), "display_name": "Тест"}
        adjacent = Booking.objects.create(**data)
        with self.assertRaisesMessage(IntegrityError, "campus_booking_overlap"), transaction.atomic():
            Booking.objects.create(**(data | {"starts_at": time(11, 30), "ends_at": time(13, 30)}))
        with self.assertRaisesMessage(IntegrityError, "campus_booking_overlap"), transaction.atomic():
            Booking.objects.filter(pk=adjacent.pk).update(ends_at=time(12, 1))
        with self.assertRaisesMessage(IntegrityError, "booking_within_open_hours"), transaction.atomic():
            Booking.objects.create(**(data | {"starts_at": time(8), "ends_at": time(9)}))
        other = Room.objects.get(slug="coworking-b")
        Booking.objects.create(**(data | {"room": other, "starts_at": time(12), "ends_at": time(13)}))

    def test_suggested_windows_keep_duration_and_filters(self):
        response = self.client.get(reverse("catalog"), {
            "q": "КОВОРКИНГ", "capacity": 8, "equipment": self.room.equipment.get(name="Экран").pk,
            "starts_at": "12:15", "ends_at": "12:45",
        })
        self.assertEqual(response.context["rooms"], [])
        self.assertEqual(
            [(room.slug, start, end) for room, start, end, _ in response.context["suggestions"]],
            [(self.room.slug, time(13), time(13, 30)), (self.room.slug, time(11, 30), time(12))],
        )
        self.assertContains(response, "Ближайшие свободные окна")
        self.assertContains(response, "starts_at=13%3A00&amp;ends_at=13%3A30#booking-form")

    def test_suggestions_do_not_shorten_requested_interval(self):
        response = self.client.get(reverse("catalog"), {
            "q": self.room.name, "starts_at": "09:00", "ends_at": "18:00",
        })
        self.assertEqual(response.context["suggestions"], [])

    def test_move_releases_original_time_and_can_use_part_of_current_slot(self):
        self.book()
        booking = Booking.objects.get(room=self.room, starts_at=time(13))
        url = reverse("reschedule_booking", args=[booking.pk])
        original = self.client.get(url).context["original_interval"]
        response = self.client.post(url, {
            "date": DEMO_DATE.isoformat(), "starts_at": "13:30", "ends_at": "14:30", "original_interval": original,
        }, follow=True)
        self.assertRedirects(response, self.bookings_url)
        self.assertContains(response, "13:30–14:30")
        booking.refresh_from_db()
        self.assertEqual(booking.starts_at, time(13, 30))
        self.assertEqual(booking.display_name, "Команда Вектор")
        self.assertEqual(booking.phone_number, "+79000000000")
        self.assertIsNone(booking.cancelled_at)
        self.assertRedirects(self.book("13:00", "13:30"), self.bookings_url)

    def test_conflicting_or_stale_move_preserves_active_booking(self):
        self.book()
        booking = Booking.objects.get(room=self.room, starts_at=time(13))
        url = reverse("reschedule_booking", args=[booking.pk])
        original = self.client.get(url).context["original_interval"]
        data = {"date": DEMO_DATE.isoformat(), "starts_at": "12:30", "ends_at": "13:30", "original_interval": original}
        self.assertContains(self.client.post(url, data), "Это время уже занято.")
        booking.refresh_from_db()
        self.assertEqual(booking.starts_at, time(13))
        self.assertRedirects(self.client.post(url, data | {"starts_at": "15:00", "ends_at": "16:00"}), self.bookings_url)
        self.assertContains(self.client.post(url, data | {"starts_at": "16:00", "ends_at": "17:00"}), "Время брони уже изменилось.")
        booking.refresh_from_db()
        self.assertEqual(booking.starts_at, time(15))

    def test_move_and_calendar_routes_require_an_active_owned_booking(self):
        self.book()
        booking = Booking.objects.get(room=self.room, starts_at=time(13))
        another_session = Client()
        another_session.get(self.room_url)
        urls = [reverse(route, args=[booking.pk]) for route in ("reschedule_booking", "reschedule_availability", "booking_calendar")]
        for url in urls:
            self.assertEqual(another_session.get(url, {"date": DEMO_DATE.isoformat()}).status_code, 404)
        self.client.post(reverse("cancel_booking", args=[booking.pk]))
        for url in urls:
            self.assertEqual(self.client.get(url, {"date": DEMO_DATE.isoformat()}).status_code, 404)

    def test_calendar_has_utc_time_and_tracks_current_booking(self):
        self.book()
        booking = Booking.objects.get(room=self.room, starts_at=time(13))
        location = "Учебный корпус, аудитория; " + "Длинный адрес " * 4 + "\nУровень 2"
        Room.objects.filter(pk=self.room.pk).update(location=location)
        url = reverse("booking_calendar", args=[booking.pk])
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "text/calendar; charset=utf-8")
        self.assertIn(".ics", response["Content-Disposition"])
        self.assertIn("no-store", response["Cache-Control"])
        self.assertTrue(all(len(line) <= 75 for line in response.content.split(b"\r\n")))
        event = response.content.replace(b"\r\n ", b"").decode("utf-8")
        self.assertIn("DTSTART:20261208T100000Z\r\n", event)
        self.assertIn("DTEND:20261208T110000Z\r\n", event)
        self.assertIn("LOCATION:Учебный корпус\\, аудитория\\; ", event)
        self.assertIn("\\nУровень 2", event)
        self.assertNotIn(booking.display_name, event)

        move_url = reverse("reschedule_booking", args=[booking.pk])
        original = self.client.get(move_url).context["original_interval"]
        self.client.post(move_url, {
            "date": "2026-12-09", "starts_at": "12:00", "ends_at": "13:00", "original_interval": original,
        })
        updated = self.client.get(url).content.decode("utf-8")
        uid = next(line for line in event.splitlines() if line.startswith("UID:"))
        self.assertIn(uid, updated)
        self.assertIn("DTSTART:20261209T090000Z\r\n", updated)
