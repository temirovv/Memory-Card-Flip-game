"""Emoji Xotira o'yinining ma'lumotlar modellari."""

from django.db import models


class Player(models.Model):
    """Telegram foydalanuvchisi. initData tekshiruvidan so'ng yaratiladi."""

    telegram_id = models.BigIntegerField(unique=True, db_index=True)
    username = models.CharField(max_length=64, blank=True)
    first_name = models.CharField(max_length=128, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return self.username or self.first_name or str(self.telegram_id)

    @property
    def display_name(self) -> str:
        return self.first_name or self.username or "Anonim"


class Score(models.Model):
    """Yakunlangan bitta o'yin natijasi. Har o'yin alohida yozuv."""

    player = models.ForeignKey(Player, on_delete=models.CASCADE, related_name="scores")
    duration_ms = models.PositiveIntegerField()
    moves = models.PositiveIntegerField()
    grid_size = models.PositiveSmallIntegerField(default=4)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        # Reyting tartibi: tez > kam urinish > oldin qilgan.
        ordering = ["duration_ms", "moves", "created_at"]
        indexes = [models.Index(fields=["duration_ms", "moves"])]

    def __str__(self) -> str:
        return f"{self.player} — {self.duration_ms}ms / {self.moves}"
