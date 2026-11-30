from django.contrib import admin
from .models import Contract, Invoice, Room, RoomImage, Tenant, UserProfile


class RoomImageInline(admin.TabularInline):
    model = RoomImage
    extra = 1


@admin.register(UserProfile)
class UserProfileAdmin(admin.ModelAdmin):
    list_display = ("user", "full_name", "phone", "role")
    list_filter = ("role",)
    search_fields = ("user__username", "full_name", "phone")


@admin.register(Room)
class RoomAdmin(admin.ModelAdmin):
    list_display = ("code", "owner", "floor", "area", "price", "max_occupants", "status")
    list_filter = ("status", "floor")
    search_fields = ("code", "amenities", "description")
    inlines = [RoomImageInline]


@admin.register(RoomImage)
class RoomImageAdmin(admin.ModelAdmin):
    list_display = ("room", "image", "uploaded_at")


@admin.register(Tenant)
class TenantAdmin(admin.ModelAdmin):
    list_display = ("full_name", "cccd", "phone", "hometown", "created_at")
    search_fields = ("full_name", "cccd", "phone")


@admin.register(Contract)
class ContractAdmin(admin.ModelAdmin):
    list_display = ("room", "tenant", "start_date", "end_date", "monthly_rent", "deposit", "status")
    list_filter = ("status",)
    search_fields = ("room__code", "tenant__full_name")


@admin.register(Invoice)
class InvoiceAdmin(admin.ModelAdmin):
    list_display = ("billing_month", "contract", "room_price", "total_amount", "status", "paid_at")
    list_filter = ("status", "billing_month")
    search_fields = ("contract__room__code", "contract__tenant__full_name")