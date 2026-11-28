from django.contrib import admin

from .models import Coach, League, Match, News, Performance, Player, Referee, Season, Team


@admin.register(Match, Performance, Player, Team, Season, League, Coach, Referee, News)
class DomainAdmin(admin.ModelAdmin):
    """Inspect records here; write via the transactional API to preserve consistency."""

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
