from django.urls import path

from . import views


urlpatterns = [
    path("", views.catalog, name="catalog"),
    path("schedule/", views.schedule, name="schedule"),
    path("rooms/<slug:slug>/", views.room_detail, name="room"),
    path("rooms/<slug:slug>/availability/", views.room_availability, name="room_availability"),
    path("bookings/", views.my_bookings, name="my_bookings"),
    path("bookings/<int:pk>/cancel/", views.cancel_booking, name="cancel_booking"),
    path("bookings/<int:pk>/move/", views.reschedule_booking, name="reschedule_booking"),
    path("bookings/<int:pk>/move/availability/", views.reschedule_availability, name="reschedule_availability"),
    path("bookings/<int:pk>/calendar.ics", views.booking_calendar, name="booking_calendar"),
]
