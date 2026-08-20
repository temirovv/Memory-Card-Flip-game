"""View'lar: o'yin sahifasi, natija saqlash va reyting.

View faqat so'rovni qabul qiladi va javob qaytaradi. Imzo tekshiruvi
auth.py da, reyting hisobi selectors.py da.
"""

from __future__ import annotations

from django.views.generic import TemplateView
from rest_framework import status
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from .auth import InvalidInitData, get_or_create_player, verify_init_data
from .constants import LEADERBOARD_LIMIT
from .selectors import best_scores, player_rank
from .serializers import (
    BestScoreSerializer,
    LeaderboardEntrySerializer,
    ScoreSubmitSerializer,
)

INIT_DATA_HEADER = "X-Telegram-Init-Data"


class IndexView(TemplateView):
    """O'yin sahifasi."""

    template_name = "game/index.html"


class ScoreCreateView(APIView):
    """POST /api/scores/ — yakunlangan o'yin natijasini saqlaydi."""

    def post(self, request: Request) -> Response:
        raw = request.headers.get(INIT_DATA_HEADER) or ""
        if not raw:
            return Response(
                {"detail": f"{INIT_DATA_HEADER} header yuborilmagan."},
                status=status.HTTP_401_UNAUTHORIZED,
            )

        # Imzo tekshiruvi va Player olish — ikkalasi ham InvalidInitData
        # ko'tarishi mumkin, ikkalasi ham 401 degani.
        try:
            init_data = verify_init_data(raw)
            player = get_or_create_player(init_data["user"])
        except InvalidInitData as exc:
            return Response(
                {"detail": f"initData yaroqsiz: {exc}"},
                status=status.HTTP_401_UNAUTHORIZED,
            )

        serializer = ScoreSubmitSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)  # xato bo'lsa DRF 400 qaytaradi
        serializer.save(player=player)

        # Yangi yuborilgan natija eng yaxshisi bo'lmasligi mumkin — javobda
        # baribir o'yinchining eng yaxshisi va uning o'rni qaytadi.
        rank, best = player_rank(player)
        return Response(
            {"rank": rank, "best": BestScoreSerializer(best).data},
            status=status.HTTP_201_CREATED,
        )


class LeaderboardView(APIView):
    """GET /api/leaderboard/ — TOP-10, har o'yinchidan bitta natija."""

    def get(self, request: Request) -> Response:
        entries = best_scores(limit=LEADERBOARD_LIMIT)
        return Response(LeaderboardEntrySerializer(entries, many=True).data)
