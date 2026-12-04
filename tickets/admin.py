from django.contrib import admin

from .models import Category, Comment, Intervention, Tag, Ticket, TicketEvent


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ("name", "is_active")
    list_filter = ("is_active",)


@admin.register(Tag)
class TagAdmin(admin.ModelAdmin):
    search_fields = ("name",)


class CommentInline(admin.TabularInline):
    model = Comment
    extra = 0


class InterventionInline(admin.TabularInline):
    model = Intervention
    extra = 0


class TicketEventInline(admin.TabularInline):
    model = TicketEvent
    extra = 0
    can_delete = False
    readonly_fields = ("event_type", "actor", "old_value", "new_value", "created_at")

    def has_add_permission(self, request, obj=None):
        return False  # history is written by the application, never by hand


@admin.register(Ticket)
class TicketAdmin(admin.ModelAdmin):
    list_display = ("id", "title", "customer", "status", "priority", "assigned_to", "created_at")
    list_filter = ("status", "priority", "category")
    search_fields = ("title", "description", "customer__name")
    list_select_related = ("customer", "assigned_to")  # avoids one query per row
    filter_horizontal = ("tags",)
    inlines = [CommentInline, InterventionInline, TicketEventInline]


@admin.register(Intervention)
class InterventionAdmin(admin.ModelAdmin):
    list_display = ("id", "ticket", "technician", "status", "started_at", "ended_at")
    list_filter = ("status",)
    list_select_related = ("ticket", "technician")
