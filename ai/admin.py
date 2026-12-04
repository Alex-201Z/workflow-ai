from django.contrib import admin

from .models import AISuggestion


@admin.register(AISuggestion)
class AISuggestionAdmin(admin.ModelAdmin):
    list_display = ("id", "ticket", "kind", "status", "provider", "latency_ms", "created_at")
    list_filter = ("kind", "status", "provider")
    readonly_fields = [f.name for f in AISuggestion._meta.fields]

    def has_add_permission(self, request):
        return False  # suggestions only come from the AI service
