"""DRF serializerlari: natija yuborish va reyting javobi."""

from __future__ import annotations

from rest_framework import serializers

from .constants import MAX_DURATION_MS, MIN_DURATION_MS, MIN_MOVES
from .models import Score


class ScoreSubmitSerializer(serializers.ModelSerializer):
    """Kiruvchi natija: duration_ms va moves.

    Chegaralar constants.py dan olinadi — bu client tomonda hisoblangan
    natija uchun minimal anti-cheat sanity check.
    """

    duration_ms = serializers.IntegerField(
        min_value=MIN_DURATION_MS,
        max_value=MAX_DURATION_MS,
        error_messages={
            "min_value": f"O'yin {MIN_DURATION_MS} ms dan tez tugashi mumkin emas.",
            "max_value": f"O'yin {MAX_DURATION_MS} ms dan uzoq bo'lishi mumkin emas.",
            "invalid": "duration_ms butun son bo'lishi kerak.",
            "required": "duration_ms majburiy maydon.",
        },
    )
    moves = serializers.IntegerField(
        min_value=MIN_MOVES,
        error_messages={
            "min_value": f"Urinishlar soni kamida {MIN_MOVES} bo'lishi kerak.",
            "invalid": "moves butun son bo'lishi kerak.",
            "required": "moves majburiy maydon.",
        },
    )

    class Meta:
        model = Score
        fields = ["duration_ms", "moves"]

    # player view'dan save(player=...) orqali beriladi, grid_size — model
    # default'i (4).


class BestScoreSerializer(serializers.ModelSerializer):
    """POST javobidagi "best" bloki."""

    class Meta:
        model = Score
        fields = ["duration_ms", "moves"]


class LeaderboardEntrySerializer(serializers.ModelSerializer):
    """Reyting qatori. `rank` selectors.best_scores() tomonidan yoziladi."""

    rank = serializers.IntegerField(read_only=True)
    first_name = serializers.CharField(source="player.first_name", read_only=True)
    username = serializers.CharField(source="player.username", read_only=True)

    class Meta:
        model = Score
        fields = ["rank", "first_name", "username", "duration_ms", "moves"]
