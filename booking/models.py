from datetime import time

from django.db import models
from django.db.models import F, Q


OPENING_TIME = time(9)
CLOSING_TIME = time(18)
OVERLAP_ERROR = "campus_booking_overlap"


class Equipment(models.Model):
    class Icon(models.TextChoices):
        WIFI = "wifi", "Wi-Fi"
        SCREEN = "screen", "Экран"
        PROJECTOR = "projector", "Проектор"
        BOARD = "board", "Доска"

    name = models.CharField("название", max_length=50, unique=True)
    icon = models.CharField("иконка", max_length=20, choices=Icon.choices)
    position = models.PositiveSmallIntegerField("порядок", default=0)

    class Meta:
        ordering = ["position", "name"]
        verbose_name = "оборудование"
        verbose_name_plural = "оборудование"

    def __str__(self):
        return self.name


class Room(models.Model):
    class Kind(models.TextChoices):
        COWORKING = "coworking", "Коворкинги"
        MEETING = "meeting", "Переговорные"
        STUDY = "study", "Учебные залы"
        PROJECT = "project", "Проектные"

    class Photo(models.TextChoices):
        COWORKING_A = "coworking-a", "Коворкинг А"
        COWORKING_B = "coworking-b", "Коворкинг Б"
        MEETING = "meeting", "Переговорная"
        READING = "reading", "Читальный зал"
        PROJECT = "project", "Проектная аудитория"
        LOUNGE = "lounge", "Холл кампуса"

    name = models.CharField("название", max_length=100)
    slug = models.SlugField("адрес страницы", unique=True)
    kind = models.CharField("тип", max_length=20, choices=Kind.choices)
    location = models.CharField("расположение", max_length=120)
    capacity = models.PositiveSmallIntegerField("вместимость")
    equipment = models.ManyToManyField(Equipment, verbose_name="оснащение", blank=True)
    description = models.TextField("описание", blank=True)
    photo = models.CharField("фотография", max_length=20, choices=Photo.choices, default=Photo.LOUNGE)
    position = models.PositiveSmallIntegerField("порядок", default=0)

    class Meta:
        ordering = ["position", "name"]
        constraints = [models.CheckConstraint(condition=Q(capacity__gt=0), name="room_capacity_positive")]
        verbose_name = "помещение"
        verbose_name_plural = "помещения"

    def __str__(self):
        return self.name

    @property
    def image_path(self):
        return f"campus/images/{self.photo}.webp"

    def matches_search(self, query):
        searchable = [self.name, self.location, self.get_kind_display()]
        searchable.extend(item.name for item in self.equipment.all())
        return query in " ".join(searchable).casefold()


class BookingQuerySet(models.QuerySet):
    def active(self):
        return self.filter(cancelled_at__isnull=True)

    def overlapping(self, start, end):
        return self.filter(starts_at__lt=end, ends_at__gt=start)


class Booking(models.Model):
    room = models.ForeignKey(Room, verbose_name="помещение", on_delete=models.PROTECT)
    date = models.DateField("дата")
    starts_at = models.TimeField("начало")
    ends_at = models.TimeField("окончание")
    display_name = models.CharField("имя", max_length=80)
    phone_number = models.CharField("номер телефона", max_length=16, blank=True, null=True)
    owner_key = models.UUIDField("идентификатор владельца", null=True, editable=False, db_index=True)
    created_at = models.DateTimeField("создано", auto_now_add=True)
    cancelled_at = models.DateTimeField("отменено", null=True, blank=True)

    objects = BookingQuerySet.as_manager()

    class Meta:
        ordering = ["date", "starts_at", "pk"]
        constraints = [
            models.CheckConstraint(condition=Q(starts_at__lt=F("ends_at")), name="booking_start_before_end"),
            models.CheckConstraint(
                condition=Q(starts_at__gte=OPENING_TIME, ends_at__lte=CLOSING_TIME),
                name="booking_within_open_hours",
            ),
        ]
        indexes = [
            models.Index(fields=["date", "room", "starts_at"], condition=Q(cancelled_at__isnull=True), name="booking_active_day_room"),
        ]
        verbose_name = "бронь"
        verbose_name_plural = "брони"

    def __str__(self):
        return f"{self.room} · {self.date:%d.%m.%Y} · {self.starts_at:%H:%M}–{self.ends_at:%H:%M}"
