"""O'yin doimiylari — backend va frontend uchun yagona manba."""

GRID_SIZE = 4
PAIR_COUNT = (GRID_SIZE * GRID_SIZE) // 2  # 8 juft

# Anti-cheat sanity check chegaralari.
MIN_MOVES = PAIR_COUNT          # 8 juftni kamida 8 urinishda topish mumkin
MIN_DURATION_MS = 3_000         # 3 soniyadan tez o'ynash imkonsiz
MAX_DURATION_MS = 3_600_000     # 1 soatdan uzoq o'yin qabul qilinmaydi

# initData qancha vaqt yaroqli (soniyada).
INIT_DATA_MAX_AGE = 86_400      # 24 soat

LEADERBOARD_LIMIT = 10
