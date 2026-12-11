from django.contrib import admin, messages
from django.utils import timezone

from .models import Booking, Equipment, Room


admin.site.site_header = "Управление Campus Space"
admin.site.site_title = "Campus Space"


@admin.register(Equipment)
class EquipmentAdmin(admin.ModelAdmin):
    list_display = ["name", "icon", "position"]


@admin.register(Room)
class RoomAdmin(admin.ModelAdmin):
    list_display = ["name", "kind", "location", "capacity", "position"]
    list_filter = ["kind", "equipment"]
    prepopulated_fields = {"slug": ["name"]}
    filter_horizontal = ["equipment"]


@admin.register(Booking)
class BookingAdmin(admin.ModelAdmin):
    fields = ["room", "date", "starts_at", "ends_at", "display_name", "phone_number", "created_at", "cancelled_at"]
    readonly_fields = fields
    list_display = ["room", "date", "starts_at", "ends_at", "display_name", "cancelled_at"]
    list_select_related = ["room"]
    list_filter = ["room", "date", "cancelled_at"]
    search_fields = ["display_name"]
    actions = ["cancel_selected"]

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    @admin.action(description="Отменить выбранные брони")
    def cancel_selected(self, request, queryset):
        count = queryset.active().update(cancelled_at=timezone.now())
        self.message_user(request, f"Отменено броней: {count}", messages.SUCCESS)
