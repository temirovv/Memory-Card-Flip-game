"""API testlari: POST /api/scores/ va GET /api/leaderboard/ hamda reyting mantiqi."""

from django.test import override_settings
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from .models import Player, Score
from .selectors import best_scores, player_rank
from .tests_auth import DEFAULT_USER, TEST_BOT_TOKEN, build_init_data

VALID_PAYLOAD = {"duration_ms": 41_230, "moves": 14}


def make_player(telegram_id: int, first_name: str, username: str = "") -> Player:
    """Test uchun o'yinchi yaratadi."""
    return Player.objects.create(
        telegram_id=telegram_id, first_name=first_name, username=username
    )


def add_score(player: Player, duration_ms: int, moves: int) -> Score:
    """Test uchun natija yozadi."""
    return Score.objects.create(player=player, duration_ms=duration_ms, moves=moves)


@override_settings(BOT_TOKEN=TEST_BOT_TOKEN)
class ScoreCreateTests(APITestCase):
    def setUp(self) -> None:
        self.url = reverse("score-create")

    def post_score(self, payload: dict | None = None, init_data: str | None = None):
        """initData header bilan POST qiladi."""
        raw = build_init_data() if init_data is None else init_data
        return self.client.post(
            self.url,
            payload if payload is not None else VALID_PAYLOAD,
            format="json",
            HTTP_X_TELEGRAM_INIT_DATA=raw,
        )

    def test_missing_header_returns_401(self):
        response = self.client.post(self.url, VALID_PAYLOAD, format="json")

        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)
        self.assertIn("detail", response.json())
        self.assertEqual(Score.objects.count(), 0)

    def test_empty_header_returns_401(self):
        response = self.post_score(init_data="")

        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_invalid_init_data_returns_401(self):
        # To'g'ri imzoning oxiri buzilgan.
        raw = build_init_data()
        head, _, received_hash = raw.rpartition("hash=")
        tampered = head + "hash=" + ("0" * len(received_hash))

        response = self.post_score(init_data=tampered)

        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)
        self.assertEqual(Score.objects.count(), 0)

    def test_init_data_signed_with_wrong_token_returns_401(self):
        response = self.post_score(init_data=build_init_data(bot_token="fake-token"))

        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_too_few_moves_returns_400(self):
        response = self.post_score({"duration_ms": 41_230, "moves": 2})

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("moves", response.json())
        self.assertEqual(Score.objects.count(), 0)

    def test_too_short_duration_returns_400(self):
        response = self.post_score({"duration_ms": 1_000, "moves": 14})

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("duration_ms", response.json())
        self.assertEqual(Score.objects.count(), 0)

    def test_too_long_duration_returns_400(self):
        response = self.post_score({"duration_ms": 99_999_999, "moves": 14})

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("duration_ms", response.json())
        self.assertEqual(Score.objects.count(), 0)

    def test_missing_fields_returns_400(self):
        response = self.post_score({})

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_valid_submission_creates_score(self):
        response = self.post_score()

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(Score.objects.count(), 1)

        score = Score.objects.get()
        self.assertEqual(score.duration_ms, VALID_PAYLOAD["duration_ms"])
        self.assertEqual(score.moves, VALID_PAYLOAD["moves"])
        self.assertEqual(score.grid_size, 4)
        self.assertEqual(score.player.telegram_id, DEFAULT_USER["id"])

        body = response.json()
        self.assertEqual(body["rank"], 1)
        self.assertEqual(body["best"], VALID_PAYLOAD)

    def test_player_created_from_init_data(self):
        self.post_score()

        self.assertEqual(Player.objects.count(), 1)
        player = Player.objects.get()
        self.assertEqual(player.first_name, "Ali")
        self.assertEqual(player.username, "ali")

    def test_worse_second_result_keeps_previous_best(self):
        self.post_score({"duration_ms": 20_000, "moves": 10})
        response = self.post_score({"duration_ms": 55_000, "moves": 20})

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        # Ikkala o'yin ham tarixda saqlanadi.
        self.assertEqual(Score.objects.count(), 2)
        # Lekin "best" avvalgi yaxshi natija bo'lib qoladi.
        self.assertEqual(response.json()["best"], {"duration_ms": 20_000, "moves": 10})

    def test_better_second_result_replaces_best(self):
        self.post_score({"duration_ms": 55_000, "moves": 20})
        response = self.post_score({"duration_ms": 20_000, "moves": 10})

        self.assertEqual(response.json()["best"], {"duration_ms": 20_000, "moves": 10})

    def test_rank_reflects_other_players(self):
        # Ikkita tezroq o'yinchi allaqachon bor.
        add_score(make_player(1, "Bir"), 10_000, 8)
        add_score(make_player(2, "Ikki"), 20_000, 9)

        response = self.post_score({"duration_ms": 30_000, "moves": 12})

        self.assertEqual(response.json()["rank"], 3)


class LeaderboardTests(APITestCase):
    def setUp(self) -> None:
        self.url = reverse("leaderboard")

    def test_empty_database_returns_empty_list(self):
        response = self.client.get(self.url)

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.json(), [])

    def test_no_auth_required(self):
        add_score(make_player(1, "Ali", "ali"), 28_400, 9)

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.json()), 1)

    def test_entry_shape(self):
        add_score(make_player(1, "Ali", "ali"), 28_400, 9)

        entry = self.client.get(self.url).json()[0]

        self.assertEqual(
            entry,
            {
                "rank": 1,
                "first_name": "Ali",
                "username": "ali",
                "duration_ms": 28_400,
                "moves": 9,
            },
        )

    def test_ordering_by_duration_then_moves(self):
        add_score(make_player(1, "Sekin"), 50_000, 8)
        add_score(make_player(2, "Tez"), 10_000, 20)
        add_score(make_player(3, "Orta"), 30_000, 12)
        # Bir xil vaqt, lekin kam urinish yuqorida.
        add_score(make_player(4, "TengKop"), 30_000, 15)

        rows = self.client.get(self.url).json()

        self.assertEqual(
            [row["first_name"] for row in rows], ["Tez", "Orta", "TengKop", "Sekin"]
        )
        self.assertEqual([row["rank"] for row in rows], [1, 2, 3, 4])

    def test_equal_results_ordered_by_created_at(self):
        first = make_player(1, "Oldin")
        second = make_player(2, "Keyin")
        add_score(first, 30_000, 10)
        add_score(second, 30_000, 10)

        names = [row["first_name"] for row in self.client.get(self.url).json()]

        self.assertEqual(names, ["Oldin", "Keyin"])

    def test_player_appears_once_with_best_result(self):
        player = make_player(1, "Ali")
        add_score(player, 50_000, 20)
        add_score(player, 25_000, 9)
        add_score(player, 40_000, 15)

        rows = self.client.get(self.url).json()

        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["duration_ms"], 25_000)
        self.assertEqual(rows[0]["moves"], 9)

    def test_limited_to_leaderboard_limit(self):
        for index in range(15):
            add_score(make_player(index + 1, f"P{index}"), 10_000 + index * 100, 10)

        rows = self.client.get(self.url).json()

        self.assertEqual(len(rows), 10)
        self.assertEqual(rows[0]["first_name"], "P0")
        self.assertEqual(rows[-1]["first_name"], "P9")


class RankingLogicTests(APITestCase):
    """selectors.py — reyting hisobining chekka holatlari."""

    def test_player_rank_without_scores(self):
        rank, best = player_rank(make_player(1, "Yangi"))

        self.assertIsNone(rank)
        self.assertIsNone(best)

    def test_player_rank_returns_best_score(self):
        player = make_player(1, "Ali")
        add_score(player, 50_000, 20)
        add_score(player, 25_000, 9)

        rank, best = player_rank(player)

        self.assertEqual(rank, 1)
        self.assertEqual(best.duration_ms, 25_000)

    def test_repeat_games_do_not_push_other_players_down(self):
        # Kuchli o'yinchi 5 marta o'ynaydi — bu boshqalarning o'rnini
        # surib yubormasligi kerak (har o'yinchidan bitta natija sanaladi).
        strong = make_player(1, "Kuchli")
        for duration in (10_000, 11_000, 12_000, 13_000, 14_000):
            add_score(strong, duration, 8)
        weak = make_player(2, "Oddiy")
        add_score(weak, 60_000, 25)

        rank, best = player_rank(weak)

        self.assertEqual(rank, 2)
        self.assertEqual(best.duration_ms, 60_000)
        self.assertEqual(len(best_scores()), 2)

    def test_best_scores_limit(self):
        for index in range(5):
            add_score(make_player(index + 1, f"P{index}"), 10_000 + index, 10)

        self.assertEqual(len(best_scores(limit=3)), 3)
        self.assertEqual(len(best_scores()), 5)
