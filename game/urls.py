"""game app URL'lari."""

from django.urls import path

from .views import IndexView, LeaderboardView, ScoreCreateView

urlpatterns = [
    path("", IndexView.as_view(), name="index"),
    path("api/scores/", ScoreCreateView.as_view(), name="score-create"),
    path("api/leaderboard/", LeaderboardView.as_view(), name="leaderboard"),
]
