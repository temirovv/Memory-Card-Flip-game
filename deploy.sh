#!/usr/bin/env bash
#
# Emoji Xotira — Ubuntu/Debian VPS ga to'liq avtomatik o'rnatish.
#
# Ishlatish (VPS da, root sifatida):
#   curl -fsSL https://raw.githubusercontent.com/temirovv/Memory-Card-Flip-game/main/deploy.sh -o deploy.sh
#   chmod +x deploy.sh
#   ./deploy.sh
#
# Skript IDEMPOTENT: qayta ishga tushirilsa yangilanish qiladi
# (git pull + migrate + restart). Mavjud .env, nginx SSL sozlamasi va
# ma'lumotlar bazasi saqlanib qoladi.
#
# Bayroqlar:
#   --yes     interaktiv savollarni o'tkazib yuboradi (BOT_TOKEN muhit
#             o'zgaruvchisi orqali berilishi shart)
#   --help    yordam

set -euo pipefail

# ============================ SOZLAMALAR ============================

DOMAIN="game.temirovv.uz"
APP_PORT="9999"
APP_USER="emojigame"
APP_DIR="/opt/emoji-xotira"
REPO_URL="https://github.com/temirovv/Memory-Card-Flip-game.git"
BRANCH="main"
SERVICE_NAME="emojigame"
GUNICORN_WORKERS="3"

ASSUME_YES="no"
CF_DETECTED="no"

# ============================ YORDAMCHILAR ============================

C_RESET=$'\033[0m'; C_BOLD=$'\033[1m'
C_GREEN=$'\033[32m'; C_YELLOW=$'\033[33m'; C_RED=$'\033[31m'; C_BLUE=$'\033[34m'

STEP_NO=0
step() {
    STEP_NO=$((STEP_NO + 1))
    printf '\n%s[%d/11] %s%s\n' "${C_BOLD}${C_BLUE}" "$STEP_NO" "$1" "$C_RESET"
}
ok()   { printf '   %s✓%s %s\n' "$C_GREEN" "$C_RESET" "$1"; }
warn() { printf '   %s!%s %s\n' "$C_YELLOW" "$C_RESET" "$1"; }
die()  { printf '\n%sXATO:%s %s\n\n' "$C_RED" "$C_RESET" "$1" >&2; exit 1; }

# Interaktiv tasdiq. --yes berilgan bo'lsa avtomatik "ha".
confirm() {
    [ "$ASSUME_YES" = "yes" ] && return 0
    local answer
    read -rp "   $1 [h/Y] " answer
    case "$answer" in [hHyY]*) return 0 ;; *) return 1 ;; esac
}

# APP_USER nomidan buyruq bajarish.
# runuser util-linux tarkibida — minimal o'rnatmalarda ham bor, sudo esa
# bo'lmasligi mumkin. Shuning uchun avval runuser.
if command -v runuser >/dev/null 2>&1; then
    as_app() { runuser -u "$APP_USER" -- "$@"; }
else
    as_app() { sudo -u "$APP_USER" "$@"; }
fi

usage() {
    sed -n '2,20p' "$0" | sed 's/^#\s\?//'
    exit 0
}

for arg in "$@"; do
    case "$arg" in
        --yes|-y) ASSUME_YES="yes" ;;
        --help|-h) usage ;;
        *) die "Noma'lum bayroq: $arg (--help ni ko'ring)" ;;
    esac
done

# ============================ 1. PREFLIGHT ============================

step "Tekshiruvlar (root, OS, DNS)"

[ "$(id -u)" -eq 0 ] || die "Skript root sifatida ishga tushirilishi kerak: sudo ./deploy.sh"
ok "root huquqi bor"

[ -r /etc/os-release ] || die "/etc/os-release topilmadi — qo'llab-quvvatlanmaydigan tizim."
# shellcheck disable=SC1091
. /etc/os-release
case "${ID:-}${ID_LIKE:-}" in
    *debian*|*ubuntu*) ok "OS: ${PRETTY_NAME:-$ID}" ;;
    *) die "Bu skript Ubuntu/Debian uchun. Topilgan: ${PRETTY_NAME:-$ID}" ;;
esac

command -v curl >/dev/null 2>&1 || { apt-get update -qq && apt-get install -y -qq curl; }

# DNS tekshiruvi — certbot ni behuda urinishga qo'ymaslik uchun.
# Let's Encrypt da haftalik urinish limiti bor, noto'g'ri DNS bilan
# urinish o'sha limitni yeydi.
resolved_ip="$(getent ahostsv4 "$DOMAIN" 2>/dev/null | awk 'NR==1{print $1}' || true)"
if [ -z "$resolved_ip" ]; then
    warn "$DOMAIN hech qanday IP ga resolve bo'lmadi (DNS hali tarqalmagan bo'lishi mumkin)"
    confirm "Baribir davom etaylikmi?" || die "DNS A-record sozlangach qayta urinib ko'ring."
else
    local_ips="$(hostname -I 2>/dev/null || true)"
    public_ip="$(curl -fsS --max-time 5 https://api.ipify.org 2>/dev/null || true)"
    if echo "$local_ips" | grep -qw "$resolved_ip" || [ "$resolved_ip" = "$public_ip" ]; then
        ok "DNS to'g'ri: $DOMAIN -> $resolved_ip (shu server)"
    else
        # IP mos kelmasligining eng keng tarqalgan sababi — domen CDN
        # (Cloudflare) proxy orqasida. Buni javob header'idan aniqlaymiz.
        if curl -sSI --max-time 8 "http://$DOMAIN" 2>/dev/null \
             | tr '[:upper:]' '[:lower:]' | grep -qE '^(server: cloudflare|cf-ray:)'; then
            CF_DETECTED="yes"
            warn "$DOMAIN Cloudflare proxy orqasida ($resolved_ip)"
            printf '     Cloudflare "to\047q sariq bulut" yoqilgan bo\047lsa:\n'
            printf '       * certbot sertifikat ololmasligi mumkin;\n'
            printf '       * SSL rejimi "Flexible" bo\047lsa cheksiz redirect bo\047ladi.\n'
            printf '     Tavsiya: A-record ni vaqtincha "DNS only" (kulrang bulut)\n'
            printf '     qiling, skriptni ishga tushiring, so\047ng proxy ni qaytarib\n'
            printf '     yoqib SSL rejimini "Full (strict)" ga qo\047ying.\n'
        else
            warn "$DOMAIN -> $resolved_ip, lekin bu serverning IP si: ${public_ip:-$local_ips}"
            warn "Mos kelmasa Let's Encrypt sertifikat BERMAYDI."
        fi
        confirm "Baribir davom etaylikmi?" || die "A-record ni $DOMAIN uchun to'g'rilang."
    fi
fi

# ============================ 2. PAKETLAR ============================

step "Kerakli paketlarni o'rnatish"

export DEBIAN_FRONTEND=noninteractive
apt-get update -qq
apt-get install -y -qq \
    python3 python3-venv python3-pip \
    git curl ca-certificates \
    nginx certbot python3-certbot-nginx
ok "python3, git, nginx, certbot o'rnatildi"

systemctl enable --now nginx >/dev/null 2>&1 || true
ok "nginx ishlayapti"

# ============================ 3. FOYDALANUVCHI ============================

step "Tizim foydalanuvchisini yaratish ($APP_USER)"

if id -u "$APP_USER" >/dev/null 2>&1; then
    ok "$APP_USER allaqachon mavjud"
else
    # --create-home ATAYLAB ishlatilmaydi: u /etc/skel dan .bashrc, .profile
    # ko'chirib, katalogni bo'sh bo'lmagan holga keltiradi va git clone ni
    # bloklaydi. Katalogni o'zimiz yaratamiz.
    useradd --system --no-create-home --home-dir "$APP_DIR" \
            --shell /usr/sbin/nologin "$APP_USER"
    ok "$APP_USER yaratildi (login qila olmaydi — xavfsizlik uchun)"
fi

mkdir -p "$APP_DIR"
chown "$APP_USER:$APP_USER" "$APP_DIR"
# nginx (www-data) static fayllarni o'qiy olishi uchun katalog ochiq bo'lishi kerak
chmod 755 "$APP_DIR"
ok "$APP_DIR tayyor"

# ============================ 4. KOD ============================

step "Kodni olish ($REPO_URL)"

if [ -d "$APP_DIR/.git" ]; then
    as_app git -C "$APP_DIR" remote set-url origin "$REPO_URL"
    as_app git -C "$APP_DIR" fetch --quiet origin "$BRANCH"
    as_app git -C "$APP_DIR" reset --hard --quiet "origin/$BRANCH"
    ok "kod yangilandi: $(as_app git -C "$APP_DIR" rev-parse --short HEAD)"
else
    # $APP_DIR bo'sh bo'lmasligi mumkin (avvalgi urinishdan qolgan fayllar),
    # git esa bo'sh bo'lmagan katalogga clone qilmaydi. Shuning uchun avval
    # /tmp ga klonlab, so'ng kontentni ko'chiramiz.
    #
    # /tmp ni tanlash muhim: $APP_USER /opt ichida katalog yarata olmaydi,
    # u yer root'niki.
    tmp_dir="$(mktemp -d /tmp/emoji-xotira-clone.XXXXXX)"
    chown "$APP_USER:$APP_USER" "$tmp_dir"

    if ! as_app git clone --quiet --branch "$BRANCH" "$REPO_URL" "$tmp_dir/src"; then
        rm -rf "$tmp_dir"
        die "git clone muvaffaqiyatsiz. Repo public ekanini va $REPO_URL
       manzili to'g'riligini tekshiring."
    fi

    cp -a "$tmp_dir/src/." "$APP_DIR/"
    rm -rf "$tmp_dir"
    chown -R "$APP_USER:$APP_USER" "$APP_DIR"
    ok "kod klonlandi: $(as_app git -C "$APP_DIR" rev-parse --short HEAD)"
fi

# ============================ 5. VIRTUALENV ============================

step "Python virtualenv va bog'liqliklar"

if [ ! -x "$APP_DIR/venv/bin/python" ]; then
    as_app python3 -m venv "$APP_DIR/venv"
    ok "venv yaratildi"
else
    ok "venv allaqachon mavjud"
fi

as_app "$APP_DIR/venv/bin/pip" install --quiet --upgrade pip
as_app "$APP_DIR/venv/bin/pip" install --quiet -r "$APP_DIR/requirements.txt"
as_app "$APP_DIR/venv/bin/pip" install --quiet gunicorn
ok "Django, DRF va gunicorn o'rnatildi"

# ============================ 6. .env ============================

step "Muhit sozlamalari (.env)"

ENV_FILE="$APP_DIR/.env"

if [ -f "$ENV_FILE" ]; then
    ok ".env allaqachon mavjud — TEGILMADI (tokeningiz saqlanib qoldi)"
else
    # BOT_TOKEN: muhit o'zgaruvchisidan yoki interaktiv so'raladi.
    bot_token="${BOT_TOKEN:-}"
    if [ -z "$bot_token" ]; then
        [ "$ASSUME_YES" = "yes" ] && \
            die "--yes rejimida BOT_TOKEN muhit o'zgaruvchisi berilishi shart:
       BOT_TOKEN='123:ABC' ./deploy.sh --yes"
        printf '   BotFather bergan BOT_TOKEN ni kiriting (ekranda ko\047rinmaydi):\n'
        read -rsp "   BOT_TOKEN: " bot_token
        printf '\n'
    fi
    [ -n "$bot_token" ] || die "BOT_TOKEN bo'sh bo'lishi mumkin emas."

    secret_key="$("$APP_DIR/venv/bin/python" -c \
        'import secrets; print(secrets.token_urlsafe(50))')"

    umask 077
    cat > "$ENV_FILE" <<ENVEOF
BOT_TOKEN=$bot_token
SECRET_KEY=$secret_key
DEBUG=False
ALLOWED_HOSTS=$DOMAIN
CSRF_TRUSTED_ORIGINS=https://$DOMAIN
ENVEOF
    umask 022
    chown "$APP_USER:$APP_USER" "$ENV_FILE"
    chmod 600 "$ENV_FILE"
    ok ".env yaratildi (SECRET_KEY avtomatik, huquq 600 — faqat $APP_USER o'qiydi)"
fi

# ============================ 7. DJANGO ============================

step "Migratsiyalar va statik fayllar"

as_app "$APP_DIR/venv/bin/python" "$APP_DIR/manage.py" migrate --noinput
ok "migratsiyalar qo'llandi"

as_app "$APP_DIR/venv/bin/python" "$APP_DIR/manage.py" collectstatic --noinput --clear >/dev/null
ok "statik fayllar $APP_DIR/staticfiles ga yig'ildi"

# SQLite fayli va uning katalogi APP_USER uchun yozuvchi bo'lishi kerak
[ -f "$APP_DIR/db.sqlite3" ] && chown "$APP_USER:$APP_USER" "$APP_DIR/db.sqlite3"
chmod -R a+rX "$APP_DIR/staticfiles"

# ============================ 8. SYSTEMD ============================

step "systemd xizmati (gunicorn, port $APP_PORT)"

cat > "/etc/systemd/system/${SERVICE_NAME}.service" <<UNITEOF
[Unit]
Description=Emoji Xotira — Telegram Mini App (gunicorn)
After=network.target

[Service]
Type=notify
User=$APP_USER
Group=$APP_USER
WorkingDirectory=$APP_DIR
ExecStart=$APP_DIR/venv/bin/gunicorn config.wsgi:application \\
    --bind 127.0.0.1:$APP_PORT \\
    --workers $GUNICORN_WORKERS \\
    --access-logfile - \\
    --error-logfile -
Restart=always
RestartSec=3

# Xavfsizlik cheklovlari
NoNewPrivileges=true
PrivateTmp=true
ProtectSystem=full
ProtectHome=true
ReadWritePaths=$APP_DIR

[Install]
WantedBy=multi-user.target
UNITEOF

systemctl daemon-reload
systemctl enable --quiet "$SERVICE_NAME"
systemctl restart "$SERVICE_NAME"

sleep 2
if systemctl is-active --quiet "$SERVICE_NAME"; then
    ok "gunicorn 127.0.0.1:$APP_PORT da ishlayapti (faqat nginx orqali kiriladi)"
else
    journalctl -u "$SERVICE_NAME" -n 30 --no-pager || true
    die "$SERVICE_NAME ishga tushmadi — yuqoridagi log ga qarang."
fi

# ============================ 9. NGINX ============================

step "nginx server bloki ($DOMAIN)"

NGINX_CONF="/etc/nginx/sites-available/$DOMAIN"

if [ -f "$NGINX_CONF" ]; then
    # Fayl mavjud bo'lsa TEGMAYMIZ: certbot unga SSL sozlamasini yozgan
    # bo'lishi mumkin, uni qayta yozish sertifikatni uzib qo'yadi.
    ok "$NGINX_CONF allaqachon mavjud — tegilmadi"
else
    cat > "$NGINX_CONF" <<NGINXEOF
# Emoji Xotira — Telegram Mini App
# HTTPS sozlamasini certbot shu faylga o'zi qo'shadi.
server {
    listen 80;
    listen [::]:80;
    server_name $DOMAIN;

    # Telegram initData header'i uzun bo'lishi mumkin
    large_client_header_buffers 4 16k;
    client_max_body_size 1m;

    location /static/ {
        alias $APP_DIR/staticfiles/;
        access_log off;
        expires 7d;
    }

    location / {
        proxy_pass http://127.0.0.1:$APP_PORT;
        proxy_set_header Host \$host;
        proxy_set_header X-Real-IP \$remote_addr;
        proxy_set_header X-Forwarded-For \$proxy_add_x_forwarded_for;
        # Django shu header orqali so'rov HTTPS ekanini biladi
        proxy_set_header X-Forwarded-Proto \$scheme;
        proxy_redirect off;
    }
}
NGINXEOF
    ok "$NGINX_CONF yozildi"
fi

ln -sf "$NGINX_CONF" "/etc/nginx/sites-enabled/$DOMAIN"

if nginx -t >/dev/null 2>&1; then
    systemctl reload nginx
    ok "nginx sozlamasi to'g'ri, qayta yuklandi (boshqa saytlarga tegilmadi)"
else
    nginx -t || true
    die "nginx sozlamasida xato — yuqoriga qarang."
fi

# ============================ 10. SSL ============================

step "Let's Encrypt SSL sertifikati"

if [ -d "/etc/letsencrypt/live/$DOMAIN" ]; then
    ok "sertifikat allaqachon mavjud — qayta olinmadi"
else
    certbot_args=(--nginx -d "$DOMAIN" --non-interactive --agree-tos --redirect)

    if [ -n "${CERTBOT_EMAIL:-}" ]; then
        certbot_args+=(--email "$CERTBOT_EMAIL")
    elif [ "$ASSUME_YES" = "yes" ]; then
        certbot_args+=(--register-unsafely-without-email)
    else
        printf '   Sertifikat tugashi haqida ogohlantirish uchun email\n'
        printf '   (bo\047sh qoldirsangiz emailsiz ro\047yxatdan o\047tiladi):\n'
        read -rp "   Email: " certbot_email
        if [ -n "$certbot_email" ]; then
            certbot_args+=(--email "$certbot_email")
        else
            certbot_args+=(--register-unsafely-without-email)
        fi
    fi

    if certbot "${certbot_args[@]}"; then
        ok "sertifikat olindi, HTTP -> HTTPS redirect yoqildi"
    else
        die "certbot muvaffaqiyatsiz. Sabablari odatda: DNS hali tarqalmagan,
       80-port tashqaridan yopiq (ufw/firewall), yoki urinish limiti.
       Tuzatib, skriptni qayta ishga tushiring."
    fi
fi

# Avtoyangilanish: certbot paketi systemd timer o'rnatadi
if systemctl list-timers 2>/dev/null | grep -q certbot; then
    ok "avtoyangilanish yoqilgan (certbot.timer)"
else
    warn "certbot.timer topilmadi — yangilanishni qo'lda tekshiring: certbot renew --dry-run"
fi

# ============================ 11. TEKSHIRUV ============================

step "Yakuniy tekshiruv"

sleep 2
check_url() {
    local url="$1" expect="$2" code
    code="$(curl -sS -o /dev/null -w '%{http_code}' --max-time 15 "$url" || echo "000")"
    if [ "$code" = "$expect" ]; then
        ok "$url -> $code"
        return 0
    fi
    warn "$url -> $code (kutilgani $expect)"
    return 1
}

failed=0
check_url "https://$DOMAIN/" "200" || failed=1
check_url "https://$DOMAIN/api/leaderboard/" "200" || failed=1
# Auth ishlayaptimi: header'siz POST 401 qaytarishi kerak
code="$(curl -sS -o /dev/null -w '%{http_code}' --max-time 15 \
        -X POST -H 'Content-Type: application/json' \
        -d '{"duration_ms":41230,"moves":14}' \
        "https://$DOMAIN/api/scores/" || echo "000")"
if [ "$code" = "401" ]; then
    ok "https://$DOMAIN/api/scores/ -> 401 (imzosiz so'rov to'g'ri rad etildi)"
else
    warn "https://$DOMAIN/api/scores/ -> $code (kutilgani 401)"
    failed=1
fi

printf '\n%s' "$C_BOLD"
if [ "$failed" -eq 0 ]; then
    printf '%s========================================\n' "$C_GREEN"
    printf ' TAYYOR — https://%s ishlayapti\n' "$DOMAIN"
    printf '========================================%s\n' "$C_RESET"
else
    printf '%s========================================\n' "$C_YELLOW"
    printf ' O\047rnatildi, lekin ba\047zi tekshiruvlar o\047tmadi\n'
    printf '========================================%s\n' "$C_RESET"
    printf '\nLog: journalctl -u %s -n 50 --no-pager\n' "$SERVICE_NAME"
fi

cat <<FINALEOF

${C_BOLD}Keyingi qadam — Telegram ga ulash:${C_RESET}

  1. @BotFather -> /myapps (yoki /newapp)
  2. Botni tanlang, Web App URL sifatida kiriting:

       https://$DOMAIN

  3. Bot menyusidan o'yinni oching.

${C_BOLD}Foydali buyruqlar:${C_RESET}

  systemctl status $SERVICE_NAME        # holat
  systemctl restart $SERVICE_NAME       # qayta ishga tushirish
  journalctl -u $SERVICE_NAME -f        # jonli log
  ./deploy.sh                           # yangilanish (git pull + restart)

${C_BOLD}Fayllar:${C_RESET}

  kod       $APP_DIR
  sozlama   $APP_DIR/.env      (huquq 600)
  baza      $APP_DIR/db.sqlite3
  nginx     $NGINX_CONF

FINALEOF

if [ "$CF_DETECTED" = "yes" ]; then
    printf '%s' "$C_YELLOW"
    cat <<'CFEOF'
DIQQAT — Cloudflare:

  Sertifikat olingach, Cloudflare panelida SSL/TLS rejimini
  "Full (strict)" ga qo'ying. "Flexible" qolsa brauzer cheksiz
  redirect xatosini beradi (ERR_TOO_MANY_REDIRECTS).

CFEOF
    printf '%s' "$C_RESET"
fi
