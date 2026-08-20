"""Reyting hisob-kitoblari.

Biznes-logika view'da yozilmaydi (CLAUDE.md). Model fayli tayyor va
tegilmaydi, shuning uchun reyting bilan bog'liq barcha o'qish (read)
mantiqi shu modulda turadi.

Reyting tartibi: duration_ms o'sish -> moves o'sish -> created_at o'sish
(teng natijada kim oldin qilgan bo'lsa yuqorida). id — determinizm uchun
oxirgi tie-breaker.
"""

from __future__ import annotations

from .models import Player, Score

# Reyting tartibi uchun yagona manba — SQL ORDER BY da ham shu ishlatiladi.
RANK_ORDER = ("duration_ms", "moves", "created_at", "id")


def best_scores(limit: int | None = None) -> list[Score]:
    """Har o'yinchining eng yaxshi natijasi, reyting tartibida.

    Qaytarilgan har bir Score obyektiga `rank` atributi yoziladi (1 dan
    boshlanadi). `rank` — bazadagi maydon emas, faqat shu ro'yxat uchun
    hisoblangan qiymat.

    Ma'lumot hajmi kichik (MVP), shuning uchun guruhlash Python tomonda
    qilinadi: natijalar reyting tartibida o'qiladi va har o'yinchidan
    BIRINCHI uchragani (ya'ni eng yaxshisi) olinadi.
    """
    ordered = Score.objects.select_related("player").order_by(*RANK_ORDER)

    seen_players: set[int] = set()
    best: list[Score] = []
    for score in ordered.iterator():
        if score.player_id in seen_players:
            continue
        seen_players.add(score.player_id)
        best.append(score)

    # Ro'yxat allaqachon tartibda, shuning uchun indeks = o'rin. Bu ayni
    # paytda "shu natijadan yaxshiroq natijaga ega BOSHQA o'yinchilar soni
    # + 1" degani — bitta o'yinchining bir necha o'yini o'rinni surmaydi.
    for position, score in enumerate(best, start=1):
        score.rank = position

    if limit is not None:
        return best[:limit]
    return best


def player_best(player: Player) -> Score | None:
    """O'yinchining eng yaxshi natijasi (natija yo'q bo'lsa None)."""
    return player.scores.order_by(*RANK_ORDER).first()


def player_rank(player: Player) -> tuple[int | None, Score | None]:
    """O'yinchining eng yaxshi natijasi va uning global o'rni.

    Natija yo'q bo'lsa (None, None) qaytadi.
    """
    for score in best_scores():
        if score.player_id == player.pk:
            return score.rank, score
    return None, None
