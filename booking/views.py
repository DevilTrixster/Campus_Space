from collections import defaultdict
from datetime import date, timedelta
from urllib.parse import urlencode
from uuid import uuid4

from django.contrib import messages
from django.db import IntegrityError, transaction
from django.db.models import Exists, OuterRef
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.debug import sensitive_post_parameters
from django.views.decorators.http import require_GET, require_POST, require_safe, require_http_methods

from .availability import day_availability, nearest_intervals
from .calendar_export import booking_event
from .forms import BookingForm, BookingIntervalForm, CatalogForm, DayForm, DEMO_DATE
from .models import Booking, OVERLAP_ERROR, Room


OWNER_SESSION_KEY = "campus_booking_owner"
OVERLAP_MESSAGE = "Это время уже занято. Выберите свободный интервал в расписании."
RESCHEDULE_CHANGED = "Время брони уже изменилось. Проверьте текущий интервал и подтвердите новое время."


def with_default_day(query):
    data = query.copy()
    if "date" not in data:
        data["date"] = DEMO_DATE.isoformat()
    return data


def selection_query(day, start=None, end=None):
    data = {"date": day.isoformat()}
    if start and end:
        data.update(starts_at=f"{start:%H:%M}", ends_at=f"{end:%H:%M}")
    return urlencode(data)


def active_bookings_by_room(day, room_ids):
    grouped = defaultdict(list)
    for booking in Booking.objects.active().filter(date=day, room_id__in=room_ids):
        grouped[booking.room_id].append(booking)
    return grouped


def owned_booking(request, pk, *, active=False):
    owner = request.session.get(OWNER_SESSION_KEY)
    if not owner:
        raise Http404
    bookings = Booking.objects.select_related("room")
    if active:
        bookings = bookings.active()
    return get_object_or_404(bookings, pk=pk, owner_key=owner)


def room_day_availability(room, day, excluded_booking=None):
    bookings = Booking.objects.active().filter(room=room, date=day)
    if excluded_booking is not None:
        bookings = bookings.exclude(pk=excluded_booking)
    return day_availability(bookings)


@require_safe
def catalog(request):
    form = CatalogForm(with_default_day(request.GET))
    results = []
    suggestions = []
    day, start, end = DEMO_DATE, None, None
    kind = request.GET.get("kind", "")
    if kind not in Room.Kind.values:
        kind = ""
    day_summary = None
    if form.is_valid():
        day = form.cleaned_data["date"]
        start, end = form.cleaned_data["starts_at"], form.cleaned_data["ends_at"]
        rooms = Room.objects.prefetch_related("equipment")
        day_bookings = Booking.objects.active().filter(date=day, room=OuterRef("pk"))
        rooms = rooms.annotate(has_bookings=Exists(day_bookings))
        if start:
            rooms = rooms.annotate(interval_available=~Exists(day_bookings.overlapping(start, end)))
        if kind:
            rooms = rooms.filter(kind=kind)
        if form.cleaned_data["capacity"]:
            rooms = rooms.filter(capacity__gte=form.cleaned_data["capacity"])
        if form.cleaned_data["equipment"]:
            rooms = rooms.filter(equipment=form.cleaned_data["equipment"])
        search = form.cleaned_data["q"].casefold()
        matching = [room for room in rooms if not search or room.matches_search(search)]
        results = [room for room in matching if start is None or room.interval_available]
        if start and matching and not results:
            grouped = active_bookings_by_room(day, [room.pk for room in matching])
            suggestions = [
                (room, slot_start, slot_end, selection_query(day, slot_start, slot_end))
                for room, slot_start, slot_end in nearest_intervals(day, matching, grouped, start, end)
            ]
        day_summary = day

    return render(request, "booking/catalog.html", {
        "form": form,
        "rooms": results,
        "suggestions": suggestions,
        "selected_kind": kind,
        "kinds": Room.Kind.choices,
        "selected_day": day_summary,
        "interval_selected": start is not None,
        "selection_query": selection_query(day, start, end),
    })


@require_safe
def schedule(request):
    form = DayForm(with_default_day(request.GET))
    context = {"form": form, "rows": []}
    if form.is_valid():
        day = form.cleaned_data["date"]
        rooms = list(Room.objects.all())
        bookings_by_room = active_bookings_by_room(day, [room.pk for room in rooms])
        context.update(
            selected_day=day,
            previous_day=day - timedelta(days=1) if day > date.min else None,
            next_day=day + timedelta(days=1) if day < date.max else None,
            rows=[(room, day_availability(bookings_by_room[room.pk])) for room in rooms],
        )
    return render(request, "booking/schedule.html", context)


@sensitive_post_parameters("phone_number")
@never_cache
@require_http_methods(["GET", "HEAD", "POST"])
def room_detail(request, slug):
    room = get_object_or_404(Room.objects.prefetch_related("equipment"), slug=slug)
    day = DEMO_DATE
    if request.method == "POST":
        form = BookingForm(request.POST)
        valid = form.is_valid()
        day = form.cleaned_data.get("date", day)
        if valid:
            owner = request.session.get(OWNER_SESSION_KEY) or str(uuid4())
            try:
                with transaction.atomic():
                    Booking.objects.create(room=room, owner_key=owner, **form.cleaned_data)
            except IntegrityError as error:
                if OVERLAP_ERROR not in str(error):
                    raise
                form.add_error(None, OVERLAP_MESSAGE)
            else:
                if OWNER_SESSION_KEY not in request.session:
                    request.session[OWNER_SESSION_KEY] = owner
                messages.success(request, f"Бронь создана · {room.name}")
                return redirect("my_bookings")
    else:
        data = with_default_day(request.GET)
        day_form = DayForm(data)
        if day_form.is_valid():
            day = day_form.cleaned_data["date"]
        form = BookingForm(initial={"date": day, "starts_at": data.get("starts_at"), "ends_at": data.get("ends_at")})
        if request.method == "GET" and OWNER_SESSION_KEY not in request.session:
            request.session[OWNER_SESSION_KEY] = str(uuid4())

    return render(request, "booking/room.html", {
        "room": room,
        "form": form,
        "day": day,
        "form_url": reverse("room", args=[room.slug]),
        "availability_url": reverse("room_availability", args=[room.slug]),
        "availability": room_day_availability(room, day),
    })


@require_GET
def room_availability(request, slug):
    room = get_object_or_404(Room, slug=slug)
    form = DayForm(request.GET)
    if not form.is_valid():
        raise Http404
    day = form.cleaned_data["date"]
    return render(request, "booking/_availability.html", {
        "form_url": reverse("room", args=[room.slug]),
        "day": day,
        "availability": room_day_availability(room, day),
    })


@never_cache
@require_safe
def my_bookings(request):
    owner = request.session.get(OWNER_SESSION_KEY)
    cancelled = request.GET.get("status") == "cancelled"
    bookings = Booking.objects.none()
    if owner:
        bookings = Booking.objects.filter(owner_key=owner, cancelled_at__isnull=not cancelled).select_related("room")
        if cancelled:
            bookings = bookings.order_by("-cancelled_at", "-pk")
    return render(request, "booking/bookings.html", {"bookings": bookings, "cancelled": cancelled})


@require_POST
def cancel_booking(request, pk):
    booking = owned_booking(request, pk)
    if Booking.objects.active().filter(pk=booking.pk).update(cancelled_at=timezone.now()):
        messages.success(request, f"Бронь отменена · {booking.room.name}. Время снова свободно.")
    return redirect("my_bookings")


@never_cache
@require_http_methods(["GET", "HEAD", "POST"])
def reschedule_booking(request, pk):
    booking = owned_booking(request, pk, active=True)
    original = selection_query(booking.date, booking.starts_at, booking.ends_at)
    day = booking.date
    form_url = reverse("reschedule_booking", args=[pk])

    if request.method == "POST":
        form = BookingIntervalForm(request.POST)
        valid = form.is_valid()
        day = form.cleaned_data.get("date", day)

        if valid and request.POST.get("original_interval") != original:
            form.add_error(None, RESCHEDULE_CHANGED)
        elif valid and selection_query(day, form.cleaned_data["starts_at"], form.cleaned_data["ends_at"]) == original:
            form.add_error(None, "Выберите новую дату или время.")
        elif valid:
            try:
                with transaction.atomic():
                    updated = Booking.objects.active().filter(
                        pk=pk, date=booking.date, starts_at=booking.starts_at, ends_at=booking.ends_at,
                    ).update(**form.cleaned_data)
            except IntegrityError as error:
                if OVERLAP_ERROR not in str(error):
                    raise
                form.add_error(None, OVERLAP_MESSAGE)
            else:
                if updated:
                    messages.success(request, f"Бронь перенесена · {booking.room.name}")
                    return redirect("my_bookings")
                booking = owned_booking(request, pk, active=True)
                original = selection_query(booking.date, booking.starts_at, booking.ends_at)
                form.add_error(None, RESCHEDULE_CHANGED)
    else:
        date_form = DayForm(request.GET)
        if date_form.is_valid():
            day = date_form.cleaned_data["date"]
        form = BookingIntervalForm(initial={
            "date": day,
            "starts_at": request.GET.get("starts_at", booking.starts_at),
            "ends_at": request.GET.get("ends_at", booking.ends_at),
        })

    return render(request, "booking/room.html", {
        "room": booking.room,
        "moving_booking": booking,
        "original_interval": original,
        "form": form,
        "day": day,
        "form_url": form_url,
        "availability_url": reverse("reschedule_availability", args=[pk]),
        "availability": room_day_availability(booking.room, day, pk),
    })


@never_cache
@require_GET
def reschedule_availability(request, pk):
    booking = owned_booking(request, pk, active=True)
    form = DayForm(request.GET)
    if not form.is_valid():
        raise Http404
    day = form.cleaned_data["date"]
    return render(request, "booking/_availability.html", {
        "form_url": reverse("reschedule_booking", args=[pk]),
        "day": day,
        "availability": room_day_availability(booking.room, day, pk),
    })


@never_cache
@require_safe
def booking_calendar(request, pk):
    booking = owned_booking(request, pk, active=True)
    return HttpResponse(
        booking_event(booking),
        content_type="text/calendar; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="campus-space-{booking.pk}.ics"'},
    )
