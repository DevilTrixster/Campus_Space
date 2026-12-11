import re
from datetime import date

from django import forms

from .models import Booking, CLOSING_TIME, Equipment, OPENING_TIME


DEMO_DATE = date(2026, 12, 8)


class DateField(forms.DateField):
    def __init__(self, **kwargs):
        super().__init__(
            input_formats=["%Y-%m-%d"],
            widget=forms.DateInput(format="%Y-%m-%d", attrs={"type": "date"}),
            **kwargs,
        )


class TimeField(forms.TimeField):
    def __init__(self, **kwargs):
        super().__init__(
            input_formats=["%H:%M"],
            widget=forms.TimeInput(format="%H:%M", attrs={"type": "time", "step": "60"}),
            error_messages={"invalid": "Укажите время в формате ЧЧ:ММ."},
            **kwargs,
        )

    def validate(self, value):
        super().validate(value)
        if value and not OPENING_TIME <= value <= CLOSING_TIME:
            raise forms.ValidationError("Укажите время с 09:00 до 18:00.")


class DayForm(forms.Form):
    date = DateField(label="Дата")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, label_suffix="", **kwargs)


class IntervalForm(DayForm):
    def clean(self):
        data = super().clean()
        start, end = data.get("starts_at"), data.get("ends_at")
        if "starts_at" not in self.errors and "ends_at" not in self.errors:
            if bool(start) != bool(end):
                field = "ends_at" if start else "starts_at"
                self.add_error(field, "Укажите начало и окончание.")
            elif start and end <= start:
                self.add_error("ends_at", "Окончание должно быть позже начала.")
        return data


class CatalogForm(IntervalForm):
    q = forms.CharField(label="Поиск", required=False, max_length=100, widget=forms.TextInput(attrs={"placeholder": "Название или адрес", "type": "search"}))
    capacity = forms.TypedChoiceField(
        label="Вместимость",
        required=False,
        coerce=int,
        choices=[("", "Любая"), (4, "От 4 человек"), (8, "От 8 человек"), (10, "От 10 человек"), (12, "От 12 человек"), (20, "От 20 человек")],
    )
    equipment = forms.ModelChoiceField(label="Оснащение", queryset=Equipment.objects.all(), required=False, empty_label="Любое")
    starts_at = TimeField(label="С", required=False)
    ends_at = TimeField(label="До", required=False)


class BookingIntervalForm(IntervalForm):
    starts_at = TimeField(label="Начало")
    ends_at = TimeField(label="Окончание")


class BookingForm(BookingIntervalForm):
    display_name = forms.CharField(
        label="Ваше имя или название команды",
        max_length=Booking._meta.get_field("display_name").max_length,
        widget=forms.TextInput(attrs={"placeholder": "Например, команда «Вектор»", "autocomplete": "nickname"}),
    )
    phone_number = forms.CharField(
        label="Номер телефона",
        max_length=40,
        help_text="Для связи по бронированию.",
        error_messages={"required": "Укажите номер телефона."},
        widget=forms.TextInput(attrs={"type": "tel", "autocomplete": "tel", "placeholder": "+7 (900) 000-00-00"}),
    )

    def clean_phone_number(self):
        number = re.sub(r"[\s().\-–—]", "", self.cleaned_data["phone_number"])
        if re.fullmatch(r"[78][0-9]{10}", number):
            number = "+7" + number[1:]
        elif re.fullmatch(r"[1-9][0-9]{9}", number):
            number = "+7" + number

        if not re.fullmatch(r"\+[1-9][0-9]{6,14}", number) or (number.startswith("+7") and len(number) != 12):
            raise forms.ValidationError("Укажите номер с кодом страны, например +7 (900) 000-00-00.")
        return number
