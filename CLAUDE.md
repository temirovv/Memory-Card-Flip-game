# CLAUDE.md

Bu fayl ushbu repozitoriyda ishlaydigan Claude Code uchun yo'riqnoma.

## Loyiha

**Emoji Xotira** — Telegram Web App (Mini App) ko'rinishidagi xotira o'yini.
Ekranda 4x4 yopiq kartalar. O'yinchi ikkitadan ochib, bir xil emoji juftlarini
topadi. Eng kam vaqt va urinishda hammasini topgan o'yinchi reytingda yuqori
turadi.

**Asosiy tamoyil: soddalik.** Bu tez ishga tushirilishi kerak bo'lgan MVP.
Ortiqcha abstraksiya, dizayn pattern va "kelajakda kerak bo'ladi" degan kod
yozilmaydi (YAGNI).

## Stack

| Qatlam | Texnologiya |
|---|---|
| Backend | Django 5 + Django REST Framework |
| DB | SQLite (fayl, `db.sqlite3`) |
| Frontend | Vanilla JS + CSS, build step yo'q |
| Serving | Django o'zi HTML va `static/` ni beradi |
| Auth | Telegram `initData` HMAC-SHA256 tekshiruvi |

Alohida frontend server, Node.js, npm, bundler, CSS framework va JS
kutubxonalari **ishlatilmaydi**. Yagona tashqi skript — Telegram'ning
`telegram-web-app.js` fayli.

## Buyruqlar

```bash
python -m venv venv
venv\Scripts\activate           # Windows
pip install -r requirements.txt

python manage.py migrate
python manage.py runserver
python manage.py test
```

Lokalda Telegram HTTPS talab qilgani uchun tunnel kerak:

```bash
ngrok http 8000
```

Olingan HTTPS URL ni BotFather → `/newapp` orqali botga ulanadi va
`.env` dagi `ALLOWED_HOSTS` ga qo'shiladi.

## Struktura

```
game project/
├── CLAUDE.md
├── requirements.txt
├── .env.example              # BOT_TOKEN, SECRET_KEY, DEBUG, ALLOWED_HOSTS
├── manage.py
├── config/                   # settings.py, urls.py, wsgi.py
├── game/
│   ├── models.py             # Player, Score
│   ├── serializers.py
│   ├── auth.py               # initData tekshiruvi + Player olish
│   ├── views.py              # ScoreCreateView, LeaderboardView
│   ├── urls.py
│   ├── tests.py
│   └── templates/game/index.html
└── static/game/
    ├── css/style.css
    └── js/game.js            # butun o'yin mantiqi
```

Yangi Django app ochilmaydi — hamma narsa `game` app ichida.

## Ma'lumotlar modeli

**Player**
- `telegram_id` — BigInteger, unique, indexed
- `username` — CharField, bo'sh bo'lishi mumkin
- `first_name` — CharField
- `created_at` — auto

**Score**
- `player` — FK → Player, `related_name="scores"`
- `duration_ms` — PositiveInteger, o'yin davomiyligi millisekundda
- `moves` — PositiveInteger, nechta juft ochishga urinilgan
- `grid_size` — PositiveSmallInteger, default `4`
- `created_at` — auto

Har bir o'yin alohida `Score` yozuvi sifatida saqlanadi (tarix yo'qolmaydi).
Reyting hisoblashda har bir o'yinchining eng yaxshisi olinadi.

**Reyting tartibi:** avval `duration_ms` o'sish bo'yicha, teng bo'lsa
`moves` o'sish bo'yicha, u ham teng bo'lsa `created_at` bo'yicha (kim
oldin qilgan bo'lsa — yuqorida).

## API shartnomasi

### `GET /`
O'yin sahifasi. Django template, `index.html` qaytaradi.

### `POST /api/scores/`
Yakunlangan o'yin natijasini saqlaydi.

Header: `X-Telegram-Init-Data: <window.Telegram.WebApp.initData>`

```json
// so'rov
{ "duration_ms": 41230, "moves": 14 }

// javob 201
{ "rank": 7, "best": { "duration_ms": 41230, "moves": 14 } }
```

Xatolar: `401` — initData yaroqsiz yoki eskirgan; `400` — natija
validatsiyadan o'tmadi.

### `GET /api/leaderboard/`
TOP-10. Auth talab qilinmaydi.

```json
[
  { "rank": 1, "first_name": "Ali", "username": "ali", "duration_ms": 28400, "moves": 9 }
]
```

## Autentifikatsiya

`game/auth.py` da bitta funksiya: `verify_init_data(raw: str) -> dict`.

1. Query-string parse qilinadi, `hash` ajratib olinadi.
2. Qolgan kalitlar alifbo tartibida `key=value` ko'rinishida `\n` bilan
   birlashtiriladi (data_check_string).

   > **Diqqat:** data_check_string'dan **faqat `hash`** chiqariladi.
   > `signature` (Ed25519 maydoni) ham HMAC hisobiga **kiradi** — Telegram
   > uni boshqa maydonlar qatorida imzolaydi. Uni "Ed25519 uchun-ku" deb
   > chiqarib tashlash barcha haqiqiy so'rovni 401 ga olib boradi, lekin
   > qo'lda yasalgan test ma'lumotlarida sezilmaydi (test yordamchisi ham
   > xuddi shu xato qoidada imzolasa, testlar yashil qoladi). Haqiqiy
   > initData'da `signature`, `chat_instance`, `chat_type` maydonlari bor —
   > test ma'lumotlarida ular ham bo'lishi kerak.
3. `secret_key = HMAC_SHA256(key=b"WebAppData", msg=BOT_TOKEN)`
4. `HMAC_SHA256(key=secret_key, msg=data_check_string).hexdigest()` ni
   `hash` bilan `hmac.compare_digest` orqali solishtiriladi.
5. `auth_date` 24 soatdan eski bo'lsa rad etiladi.

Tekshiruvdan o'tgach `user` maydonidan `Player.objects.get_or_create()`
qilinadi. Alohida ro'yxatdan o'tish, login, parol, session **yo'q**.

`BOT_TOKEN` faqat `.env` dan o'qiladi va hech qachon frontendga
yuborilmaydi yoki repozitoriyga commit qilinmaydi.

## Anti-cheat (minimal)

Natija client tomonda hisoblanadi, shuning uchun server sanity check qiladi:

- `moves >= 8` (8 juftni kamida 8 urinishda topish mumkin)
- `duration_ms >= 3000`
- `duration_ms <= 3_600_000`

Bularga tushmagan natija `400` bilan rad etiladi. Bundan ortiq murakkab
himoya (server tomonda deck generatsiya, har bir flip'ni yuborish) MVP ga
kirmaydi.

## O'yin mantiqi (`game.js`)

- 8 ta emoji tanlanadi, ikki nusxadan → 16 ta karta.
- Fisher-Yates bilan aralashtiriladi.
- Birinchi klikda taymer boshlanadi.
- Ikkinchi karta ochilganda input **bloklanadi** (`isLocked = true`) —
  bu eng ko'p uchraydigan bug, uchinchi kartani bosib qo'yish.
- Mos kelsa: ochiq qoladi, `matched` klass qo'shiladi, `moves++`.
- Mos kelmasa: 800ms dan keyin ikkalasi yopiladi, `moves++`.
- 8-juft topilganda: taymer to'xtaydi, natija POST qilinadi, g'alaba
  ekrani va reyting ko'rsatiladi.

Flip animatsiya sof CSS: `transform: rotateY(180deg)` + `backface-visibility: hidden`.

## Telegram WebApp qoidalari

- Sahifa boshida `<script src="https://telegram.org/js/telegram-web-app.js"></script>`.
- `Telegram.WebApp.ready()` va `Telegram.WebApp.expand()` chaqiriladi.
- Ranglar `var(--tg-theme-bg-color)`, `var(--tg-theme-text-color)` kabi
  theme o'zgaruvchilari orqali olinadi — light/dark avtomatik moslashadi.
- Muhim tugmalar uchun `Telegram.WebApp.HapticFeedback` ishlatiladi.
- Faqat HTTPS ishlaydi. `http://localhost` da Telegram ichida ochilmaydi.
- Sahifa mobil ekranga mo'ljallangan: `viewport` meta, `user-scalable=no`.

## Konvensiyalar

- Biznes-logika `views.py` da emas — `auth.py` va model metodlarida.
  View faqat so'rovni qabul qiladi va javob qaytaradi.
- DRF `APIView` yoki generic view ishlatiladi, ViewSet/Router MVP uchun
  ortiqcha.
- Sirlar faqat `.env` da. `.env` `.gitignore` da, `.env.example` commit qilinadi.
- Migratsiyalar commit qilinadi.
- Kod va commit xabarlari inglizcha, izohlar va hujjatlar o'zbekcha.
- Frontendda `<div>` ga inline `onclick` yozilmaydi — event delegation
  grid konteynerida.

## Test

`game/tests.py` da faqat muhim narsalar:

1. `verify_init_data` — to'g'ri hash o'tadi, buzilgan hash `None`/xato beradi.
2. `POST /api/scores/` — yaroqsiz initData bilan `401`.
3. `POST /api/scores/` — `moves=2` bilan `400`.
4. `GET /api/leaderboard/` — tartib to'g'ri, har o'yinchidan bittadan.

Frontend uchun avtomatik test yozilmaydi.

## Bajarilgan hisoblanadi (Definition of Done)

- [ ] Telegram ichida bot menyusidan o'yin ochiladi
- [ ] 4x4 grid ishlaydi, kartalar to'g'ri flip bo'ladi, uchinchi karta bosilmaydi
- [ ] Vaqt va urinishlar hisoblanadi
- [ ] Natija serverga saqlanadi, soxta initData rad etiladi
- [ ] TOP-10 reyting ko'rinadi
- [ ] Dark va light temada normal ko'rinadi

## MVP dan keyin (hozir qilinmaydi)

- 6x6 daraja va daraja tanlash ekrani
- Do'stlar orasidagi reyting (`switch_inline_query` orqali ulashish)
- Kunlik challenge (hamma uchun bir xil aralashtirish)
- Ovoz effektlari
- PostgreSQL ga o'tish
