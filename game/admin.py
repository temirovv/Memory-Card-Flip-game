from django.contrib import admin

from .models import Player, Score


@admin.register(Player)
class PlayerAdmin(admin.ModelAdmin):
    list_display = ("telegram_id", "first_name", "username", "created_at")
    search_fields = ("telegram_id", "username", "first_name")


@admin.register(Score)
class ScoreAdmin(admin.ModelAdmin):
    list_display = ("player", "duration_ms", "moves", "grid_size", "created_at")
    list_filter = ("grid_size",)
