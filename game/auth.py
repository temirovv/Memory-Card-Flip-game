"""Telegram WebApp initData tekshiruvi va Player olish.

Bu yerda faqat ikkita ish bajariladi: imzoni tekshirish va foydalanuvchini
bazaga yozish. View'lar bu modulga tayanadi.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import time
from urllib.parse import parse_qsl

from django.conf import settings

from .constants import INIT_DATA_MAX_AGE
from .models import Player

# data_check_string'dan FAQAT "hash" chiqariladi — imzoning o'zi.
# "signature" (Ed25519) ham HMAC hisobiga KIRADI: Telegram uni boshqa
# maydonlar qatorida imzolaydi. Uni chiqarib tashlash hamma haqiqiy
# so'rovni 401 ga olib boradi.
_EXCLUDED_KEYS = ("hash",)

# Soat farqi uchun kichik zapas — bundan uzoq kelajakdagi auth_date soxta.
_FUTURE_TOLERANCE = 60


class InvalidInitData(Exception):
    """initData imzosi yaroqsiz yoki eskirgan."""


def verify_init_data(raw: str, bot_token: str | None = None) -> dict:
    """initData query-string'ini tekshiradi va parse qilingan dict qaytaradi.

    bot_token berilmasa settings.BOT_TOKEN ishlatiladi. BOT_TOKEN bo'sh
    bo'lsa hech qanday initData qabul qilinmaydi — tekshiruvsiz o'tkazish
    xavfsizlik teshigi bo'lardi.
    """
    if bot_token is None:
        bot_token = getattr(settings, "BOT_TOKEN", "") or ""
    if not bot_token:
        raise InvalidInitData("BOT_TOKEN sozlanmagan")

    if not raw or not isinstance(raw, str):
        raise InvalidInitData("initData bo'sh")

    # strict_parsing buzilgan query-string'da ValueError beradi.
    try:
        pairs = parse_qsl(raw, strict_parsing=True, keep_blank_values=True)
    except ValueError as exc:
        raise InvalidInitData("initData parse qilinmadi") from exc

    data = dict(pairs)

    received_hash = data.get("hash")
    if not received_hash:
        raise InvalidInitData("hash yo'q")

    # Kalitlar alifbo tartibida, "key=value" ko'rinishida \n bilan birlashadi.
    data_check_string = "\n".join(
        f"{key}={value}"
        for key, value in sorted(data.items())
        if key not in _EXCLUDED_KEYS
    )

    secret_key = hmac.new(b"WebAppData", bot_token.encode(), hashlib.sha256).digest()
    calculated = hmac.new(
        secret_key, data_check_string.encode(), hashlib.sha256
    ).hexdigest()

    if not hmac.compare_digest(calculated, received_hash):
        raise InvalidInitData("hash mos kelmadi")

    try:
        auth_date = int(data["auth_date"])
    except (KeyError, ValueError) as exc:
        raise InvalidInitData("auth_date yaroqsiz") from exc

    # Eskirgan ham, kelajakdagi sana ham rad etiladi.
    age = time.time() - auth_date
    if age > INIT_DATA_MAX_AGE or age < -_FUTURE_TOLERANCE:
        raise InvalidInitData("initData eskirgan")

    try:
        data["user"] = json.loads(data["user"])
    except (KeyError, ValueError) as exc:
        raise InvalidInitData("user maydoni yaroqsiz") from exc

    if not isinstance(data["user"], dict):
        raise InvalidInitData("user maydoni yaroqsiz")

    data["auth_date"] = auth_date
    return data


def get_or_create_player(user_data: dict) -> Player:
    """initData'ning "user" dict'idan Player oladi yoki yaratadi.

    Nomlar Telegram tomonda o'zgargan bo'lsa bazadagi yozuv yangilanadi.
    """
    try:
        telegram_id = int(user_data["id"])
    except (TypeError, KeyError, ValueError) as exc:
        raise InvalidInitData("user.id yaroqsiz") from exc

    # Model maydonlari cheklangan uzunlikda — kesib qo'yamiz.
    username = str(user_data.get("username") or "")[:64]
    first_name = str(user_data.get("first_name") or "")[:128]

    player, created = Player.objects.get_or_create(
        telegram_id=telegram_id,
        defaults={"username": username, "first_name": first_name},
    )

    if not created and (player.username != username or player.first_name != first_name):
        player.username = username
        player.first_name = first_name
        player.save(update_fields=["username", "first_name"])

    return player
