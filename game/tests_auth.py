"""game/auth.py uchun testlar: initData imzosi va Player yaratish."""

import hashlib
import hmac
import json
import time
from urllib.parse import urlencode

from django.test import TestCase, override_settings

from .auth import InvalidInitData, get_or_create_player, verify_init_data
from .models import Player

TEST_BOT_TOKEN = "test-token-12345"

DEFAULT_USER = {
    "id": 123456789,
    "first_name": "Ali",
    "username": "ali",
    "language_code": "uz",
}


def build_init_data(
    user: dict | None = None,
    auth_date: int | None = None,
    bot_token: str = TEST_BOT_TOKEN,
    extra: dict | None = None,
    include_hash: bool = True,
) -> str:
    """Haqiqiy algoritm bo'yicha to'g'ri imzolangan initData yasaydi."""
    fields = {
        "user": json.dumps(user if user is not None else DEFAULT_USER),
        "auth_date": str(auth_date if auth_date is not None else int(time.time())),
        "query_id": "AAHdF6IQAAAAAN0XohDhrOrc",
    }
    if extra:
        fields.update(extra)

    data_check_string = "\n".join(
        f"{key}={value}" for key, value in sorted(fields.items())
    )
    secret_key = hmac.new(b"WebAppData", bot_token.encode(), hashlib.sha256).digest()
    calculated = hmac.new(
        secret_key, data_check_string.encode(), hashlib.sha256
    ).hexdigest()

    if include_hash:
        fields["hash"] = calculated
    return urlencode(fields)


@override_settings(BOT_TOKEN=TEST_BOT_TOKEN)
class VerifyInitDataTests(TestCase):
    def test_valid_init_data_returns_parsed_dict(self):
        data = verify_init_data(build_init_data())

        self.assertEqual(data["user"]["id"], DEFAULT_USER["id"])
        self.assertEqual(data["user"]["username"], "ali")
        self.assertIsInstance(data["auth_date"], int)

    def test_signature_key_is_part_of_hash(self):
        """Telegram "signature" ni ham imzolaydi — faqat "hash" chiqariladi.

        Haqiqiy Mini App so'rovlari aynan shu ko'rinishda keladi. Bu yerda
        initData qo'lda, Telegram qoidasi bo'yicha quriladi — build_init_data
        yordamchisiga tayanmasdan, chunki xato aynan o'sha qoidada bo'lgan.
        """
        fields = {
            "user": json.dumps(DEFAULT_USER),
            "auth_date": str(int(time.time())),
            "chat_instance": "-1234567890123456789",
            "chat_type": "sender",
            "signature": "abc-ed25519-signature",
        }
        # Telegram data_check_string'dan FAQAT "hash" ni chiqaradi
        dcs = "\n".join(f"{k}={fields[k]}" for k in sorted(fields))
        secret = hmac.new(b"WebAppData", TEST_BOT_TOKEN.encode(), hashlib.sha256).digest()
        fields["hash"] = hmac.new(secret, dcs.encode(), hashlib.sha256).hexdigest()

        data = verify_init_data(urlencode(fields))

        self.assertEqual(data["user"]["id"], DEFAULT_USER["id"])

    def test_tampered_hash_rejected(self):
        raw = build_init_data()
        head, _, received_hash = raw.rpartition("hash=")
        tampered = head + "hash=" + ("0" * len(received_hash))

        with self.assertRaises(InvalidInitData):
            verify_init_data(tampered)

    def test_tampered_payload_rejected(self):
        # Hash to'g'ri, lekin user boshqasiga almashtirilgan.
        raw = build_init_data()
        forged = raw.replace(urlencode({"user": json.dumps(DEFAULT_USER)}),
                             urlencode({"user": json.dumps({"id": 999, "first_name": "Hacker"})}))

        with self.assertRaises(InvalidInitData):
            verify_init_data(forged)

    def test_missing_hash_rejected(self):
        with self.assertRaises(InvalidInitData):
            verify_init_data(build_init_data(include_hash=False))

    def test_expired_auth_date_rejected(self):
        old = int(time.time()) - 25 * 3600  # 25 soat oldin

        with self.assertRaises(InvalidInitData):
            verify_init_data(build_init_data(auth_date=old))

    def test_future_auth_date_rejected(self):
        future = int(time.time()) + 3600

        with self.assertRaises(InvalidInitData):
            verify_init_data(build_init_data(auth_date=future))

    def test_empty_string_rejected(self):
        with self.assertRaises(InvalidInitData):
            verify_init_data("")

    def test_malformed_query_string_rejected(self):
        with self.assertRaises(InvalidInitData):
            verify_init_data("not-a-query-string")

    def test_wrong_bot_token_rejected(self):
        raw = build_init_data(bot_token="another-token")

        with self.assertRaises(InvalidInitData):
            verify_init_data(raw)

    def test_missing_user_field_rejected(self):
        fields = {"auth_date": str(int(time.time()))}
        data_check_string = f"auth_date={fields['auth_date']}"
        secret_key = hmac.new(b"WebAppData", TEST_BOT_TOKEN.encode(), hashlib.sha256).digest()
        fields["hash"] = hmac.new(
            secret_key, data_check_string.encode(), hashlib.sha256
        ).hexdigest()

        with self.assertRaises(InvalidInitData):
            verify_init_data(urlencode(fields))

    def test_broken_user_json_rejected(self):
        # user JSON emas, lekin hash to'g'ri hisoblangan.
        raw = build_init_data(extra={"user": "{not-json"})

        with self.assertRaises(InvalidInitData):
            verify_init_data(raw)

    def test_explicit_bot_token_argument_used(self):
        raw = build_init_data(bot_token="explicit-token")

        data = verify_init_data(raw, bot_token="explicit-token")

        self.assertEqual(data["user"]["id"], DEFAULT_USER["id"])


class MissingBotTokenTests(TestCase):
    @override_settings(BOT_TOKEN="")
    def test_valid_init_data_rejected_without_bot_token(self):
        raw = build_init_data()

        with self.assertRaises(InvalidInitData):
            verify_init_data(raw)


class GetOrCreatePlayerTests(TestCase):
    def test_creates_new_player(self):
        player = get_or_create_player(DEFAULT_USER)

        self.assertEqual(Player.objects.count(), 1)
        self.assertEqual(player.telegram_id, DEFAULT_USER["id"])
        self.assertEqual(player.first_name, "Ali")
        self.assertEqual(player.username, "ali")

    def test_second_call_does_not_duplicate(self):
        first = get_or_create_player(DEFAULT_USER)
        second = get_or_create_player(DEFAULT_USER)

        self.assertEqual(Player.objects.count(), 1)
        self.assertEqual(first.pk, second.pk)

    def test_updates_changed_names(self):
        get_or_create_player(DEFAULT_USER)

        changed = dict(DEFAULT_USER, username="ali_new", first_name="Alisher")
        player = get_or_create_player(changed)

        self.assertEqual(Player.objects.count(), 1)
        self.assertEqual(player.username, "ali_new")
        self.assertEqual(player.first_name, "Alisher")
        player.refresh_from_db()
        self.assertEqual(player.username, "ali_new")

    def test_missing_username_stored_as_blank(self):
        player = get_or_create_player({"id": 555, "first_name": "Vali"})

        self.assertEqual(player.username, "")
        self.assertEqual(player.first_name, "Vali")

    def test_invalid_user_id_raises(self):
        with self.assertRaises(InvalidInitData):
            get_or_create_player({"first_name": "Nobody"})
