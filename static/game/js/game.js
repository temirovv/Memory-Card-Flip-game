/* Emoji Xotira — o'yin mantiqi. Sof vanilla JS, tashqi kutubxonasiz. */

(function () {
  "use strict";

  const tg = window.Telegram?.WebApp;
  tg?.ready();
  tg?.expand();

  const EMOJIS = ["🍎", "🍌", "🍇", "🍓", "🍉", "🥝", "🍒", "🥑"];
  const PAIRS = EMOJIS.length;
  const FLIP_BACK_MS = 800;

  const el = {
    grid: document.getElementById("grid"),
    timer: document.getElementById("timer"),
    moves: document.getElementById("moves"),
    winModal: document.getElementById("win-modal"),
    winTime: document.getElementById("win-time"),
    winMoves: document.getElementById("win-moves"),
    winRank: document.getElementById("win-rank"),
    winNote: document.getElementById("win-note"),
    restart: document.getElementById("restart"),
    boardModal: document.getElementById("board-modal"),
    boardList: document.getElementById("board-list"),
    openBoard: document.getElementById("open-leaderboard"),
    closeBoard: document.getElementById("close-leaderboard"),
  };

  // O'yin holati
  let firstCard = null;
  let isLocked = false;
  let moves = 0;
  let matchedPairs = 0;
  let startedAt = 0;
  let tickerId = null;

  /* --- Yordamchilar --- */

  // Fisher-Yates aralashtirish
  function shuffle(items) {
    for (let i = items.length - 1; i > 0; i--) {
      const j = Math.floor(Math.random() * (i + 1));
      [items[i], items[j]] = [items[j], items[i]];
    }
    return items;
  }

  function formatTime(ms) {
    const total = Math.floor(ms / 1000);
    const mm = String(Math.floor(total / 60)).padStart(2, "0");
    const ss = String(total % 60).padStart(2, "0");
    return mm + ":" + ss;
  }

  function haptic(type, style) {
    try {
      if (type === "notify") tg?.HapticFeedback?.notificationOccurred(style);
      else tg?.HapticFeedback?.impactOccurred(style);
    } catch (e) { /* haptic bo'lmasa e'tibor bermaymiz */ }
  }

  /* --- Taxta qurish --- */

  function buildBoard() {
    const deck = shuffle([...EMOJIS, ...EMOJIS]);
    el.grid.innerHTML = deck.map((emoji) =>
      '<div class="card" data-emoji="' + emoji + '">' +
        '<div class="card-inner">' +
          '<div class="card-front">?</div>' +
          '<div class="card-back">' + emoji + '</div>' +
        "</div>" +
      "</div>"
    ).join("");
  }

  function resetGame() {
    firstCard = null;
    isLocked = false;
    moves = 0;
    matchedPairs = 0;
    startedAt = 0;
    clearInterval(tickerId);
    tickerId = null;
    el.moves.textContent = "0";
    el.timer.textContent = "00:00";
    buildBoard();
  }

  function startTimer() {
    startedAt = Date.now();
    // setInterval faqat ko'rsatish uchun, aniq vaqt Date.now() dan olinadi
    tickerId = setInterval(() => {
      el.timer.textContent = formatTime(Date.now() - startedAt);
    }, 250);
  }

  /* --- Klik mantiqi (event delegation) --- */

  el.grid.addEventListener("click", (event) => {
    const card = event.target.closest(".card");
    if (!card || isLocked) return;
    if (card.classList.contains("flipped") || card.classList.contains("matched")) return;

    if (!startedAt) startTimer();

    card.classList.add("flipped");
    haptic("impact", "light");

    if (!firstCard) {
      firstCard = card;
      return;
    }

    // Ikkinchi karta ochildi — uchinchisini bosib bo'lmasin
    isLocked = true;
    moves++;
    el.moves.textContent = String(moves);

    const second = card;
    if (firstCard.dataset.emoji === second.dataset.emoji) {
      firstCard.classList.add("matched");
      second.classList.add("matched");
      matchedPairs++;
      haptic("notify", "success");
      firstCard = null;
      isLocked = false;
      if (matchedPairs === PAIRS) finishGame();
    } else {
      const prev = firstCard;
      firstCard = null;
      setTimeout(() => {
        prev.classList.remove("flipped");
        second.classList.remove("flipped");
        isLocked = false;
      }, FLIP_BACK_MS);
    }
  });

  /* --- O'yin yakuni --- */

  async function finishGame() {
    clearInterval(tickerId);
    tickerId = null;
    const durationMs = Date.now() - startedAt;
    el.timer.textContent = formatTime(durationMs);
    haptic("notify", "success");

    el.winTime.textContent = formatTime(durationMs);
    el.winMoves.textContent = String(moves);
    el.winRank.textContent = "—";
    el.winNote.textContent = "";
    el.winModal.classList.remove("hidden");

    const result = await sendScore(durationMs, moves);
    if (result.rank) el.winRank.textContent = "#" + result.rank;
    else el.winNote.textContent = result.note;
  }

  // Natijani serverga yuboradi. Xato bo'lsa o'yin baribir buzilmaydi.
  async function sendScore(durationMs, moveCount) {
    if (!tg?.initData) return { note: "Natija faqat Telegram ichida saqlanadi" };
    try {
      const res = await fetch("/api/scores/", {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "X-Telegram-Init-Data": tg.initData,
        },
        body: JSON.stringify({ duration_ms: durationMs, moves: moveCount }),
      });
      if (res.status === 401) return { note: "Avtorizatsiya xatosi" };
      if (!res.ok) return { note: "Natija saqlanmadi" };
      const data = await res.json();
      return { rank: data.rank };
    } catch (e) {
      return { note: "Server bilan aloqa yo'q" };
    }
  }

  /* --- Reyting --- */

  function playerName(row) {
    return row.first_name || row.username || "Anonim";
  }

  async function showLeaderboard() {
    el.boardList.innerHTML = "";
    el.boardModal.classList.remove("hidden");
    try {
      const res = await fetch("/api/leaderboard/");
      if (!res.ok) throw new Error("bad status");
      const rows = await res.json();
      if (!rows.length) {
        el.boardList.innerHTML = '<li class="hint">Hali natijalar yo\'q</li>';
        return;
      }
      el.boardList.innerHTML = rows.map((row) =>
        '<li class="board-item">' +
          '<span class="board-rank">' + row.rank + "</span>" +
          '<span class="board-name"></span>' +
          '<span class="board-score">' + formatTime(row.duration_ms) + " · " + row.moves + "</span>" +
        "</li>"
      ).join("");
      // Ism foydalanuvchi ma'lumoti — HTML sifatida emas, matn sifatida qo'yiladi
      el.boardList.querySelectorAll(".board-name").forEach((node, i) => {
        node.textContent = playerName(rows[i]);
      });
    } catch (e) {
      el.boardList.innerHTML = '<li class="hint">Reytingni yuklab bo\'lmadi</li>';
    }
  }

  /* --- Tugmalar --- */

  el.openBoard.addEventListener("click", showLeaderboard);
  el.closeBoard.addEventListener("click", () => el.boardModal.classList.add("hidden"));
  el.restart.addEventListener("click", () => {
    el.winModal.classList.add("hidden");
    resetGame();
  });

  resetGame();
})();
