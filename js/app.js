(() => {
  const { AVATARS, parseHumanNumber, formatCompact } = window.MindRoomEngine;

  const state = {
    selectedAvatar: localStorage.getItem("mindroom_avatar") || "🧠",
    room: null,
    clockOffsetSec: 0,
    lastRoundKey: null,
    selectedBets: [],
    selectedPollVote: null,
    selectedTrapIndex: null,
    timerInterval: null,
  };

  const $ = (id) => document.getElementById(id);

  function escapeHtml(str) {
    return String(str).replace(/[&<>"']/g, (c) => ({
      "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
    }[c]));
  }

  function showToast(msg, isError = false) {
    const el = $("toast");
    el.textContent = msg;
    el.style.borderColor = isError ? "var(--danger)" : "var(--accent)";
    el.classList.remove("hidden");
    clearTimeout(showToast._t);
    showToast._t = setTimeout(() => el.classList.add("hidden"), 3400);
  }

  function announce(text) {
    const sr = $("sr-live");
    if (sr) sr.textContent = text;
  }

  // Safe arithmetic evaluator for the Fermi Scratchpad
  function evalFermiExpression(expr) {
    const tokens = [];
    let i = 0;
    const s = expr.replace(/,/g, "").trim();
    if (!s) return null;
    while (i < s.length) {
      if (/\s/.test(s[i])) { i++; continue; }
      if ("+-*/()".includes(s[i])) { tokens.push({ type: "op", val: s[i] }); i++; continue; }
      const m = s.slice(i).match(/^((?:\d+(?:\.\d*)?|\.\d+)(?:e[+-]?\d+)?)\s*([a-zA-Z]*)/);
      if (!m) return null;
      const num = parseHumanNumber(m[1] + m[2]);
      if (num === null) return null;
      tokens.push({ type: "num", val: num });
      i += m[0].length;
    }
    let pos = 0;
    function parseExpr() {
      let left = parseTerm();
      while (pos < tokens.length && (tokens[pos].val === "+" || tokens[pos].val === "-")) {
        const op = tokens[pos++].val;
        const right = parseTerm();
        left = op === "+" ? left + right : left - right;
      }
      return left;
    }
    function parseTerm() {
      let left = parseFactor();
      while (pos < tokens.length && (tokens[pos].val === "*" || tokens[pos].val === "/")) {
        const op = tokens[pos++].val;
        const right = parseFactor();
        left = op === "*" ? left * right : left / right;
      }
      return left;
    }
    function parseFactor() {
      if (pos >= tokens.length) throw new Error("end");
      if (tokens[pos].val === "-") { pos++; return -parseFactor(); }
      if (tokens[pos].val === "+") { pos++; return parseFactor(); }
      if (tokens[pos].val === "(") {
        pos++;
        const v = parseExpr();
        if (tokens[pos]?.val !== ")") throw new Error(")");
        pos++;
        return v;
      }
      if (tokens[pos].type === "num") return tokens[pos++].val;
      throw new Error("tok");
    }
    try {
      const res = parseExpr();
      return pos === tokens.length && Number.isFinite(res) ? res : null;
    } catch {
      return null;
    }
  }

  const transport = new window.MindRoomTransport(
    (room) => applyRoomState(room),
    (evt) => spawnReaction(evt.emoji, evt.playerName),
    (mode) => {
      const badge = $("network-badge");
      if (mode === "server") {
        badge.textContent = "⚡ Local Server";
        badge.title = "Connected to local Python MindRoom server";
      } else {
        badge.textContent = "🌐 P2P Online";
        badge.title = "Serverless peer-to-peer multiplayer (GitHub Pages ready)";
      }
    }
  );

  function spawnReaction(emoji, name) {
    const layer = $("reaction-layer");
    const node = document.createElement("div");
    node.className = "floating-react";
    node.style.left = `${12 + Math.random() * 72}%`;
    node.innerHTML = `${emoji} <span>${escapeHtml(name)}</span>`;
    layer.appendChild(node);
    setTimeout(() => node.remove(), 2700);
  }

  function applyRoomState(room) {
    const prevPhase = state.room?.phase;
    state.room = room;
    if (room.serverNow) {
      state.clockOffsetSec = room.serverNow - Date.now() / 1000;
    }

    $("room-pill").classList.remove("hidden");
    $("topbar-code").textContent = room.code;

    $("screen-home").classList.add("hidden");
    $("screen-lobby").classList.toggle("hidden", room.phase !== "lobby");
    $("screen-game").classList.toggle("hidden", !["guessing", "betting", "reveal"].includes(room.phase));
    $("screen-podium").classList.toggle("hidden", room.phase !== "podium");

    if (prevPhase !== room.phase) {
      window.scrollTo({ top: 0, behavior: "smooth" });
    }

    if (room.phase === "lobby") renderLobby(room);
    if (["guessing", "betting", "reveal"].includes(room.phase)) renderGame(room);
    if (room.phase === "podium") renderPodium(room);
  }

  function renderLobby(room) {
    const isHost = room.you.isHost;
    $("lobby-code").textContent = room.code;
    const count = room.players.length;
    $("lobby-player-count").textContent = `${count} Player${count === 1 ? "" : "s"} Ready`;
    $("host-only-badge").classList.toggle("hidden", !isHost);
    $("btn-start-game").classList.toggle("hidden", !isHost);
    $("waiting-host-msg").classList.toggle("hidden", isHost);

    const modeBox = $("mode-selector");
    modeBox.innerHTML = "";
    Object.values(room.gameModes).forEach((m) => {
      const btn = document.createElement("button");
      btn.type = "button";
      const active = room.settings.gameMode === m.id;
      btn.className = `mode-option ${active ? "active" : ""}`;
      btn.setAttribute("role", "radio");
      btn.setAttribute("aria-checked", String(active));
      btn.disabled = !isHost;
      btn.innerHTML = `<strong>${escapeHtml(m.icon || "")} ${escapeHtml(m.name)}</strong><span>${escapeHtml(m.tagline)}</span>`;
      btn.onclick = () => updateSettings({ gameMode: m.id });
      modeBox.appendChild(btn);
    });

    const catSelect = $("setting-category");
    if (!catSelect.options.length) {
      Object.entries(room.categories).forEach(([k, label]) => {
        const opt = document.createElement("option");
        opt.value = k;
        opt.textContent = label;
        catSelect.appendChild(opt);
      });
    }
    catSelect.value = room.settings.category;
    catSelect.disabled = !isHost;

    $("setting-rounds").value = String(room.settings.totalRounds);
    $("setting-rounds").disabled = !isHost;
    $("setting-timer").value = String(room.settings.guessSeconds);
    $("setting-timer").disabled = !isHost;
    $("setting-betting").value = String(room.settings.bettingEnabled);
    $("setting-betting").disabled = !isHost;

    const isFermiFamily = ["fermi_showdown", "range_sniper"].includes(room.settings.gameMode);
    $("wrap-category").classList.toggle("hidden", !isFermiFamily);
    $("wrap-custom-q").classList.toggle("hidden", !isFermiFamily);
    $("wrap-betting").classList.toggle("hidden", room.settings.gameMode !== "fermi_showdown");
    $("custom-q-count").textContent = String(room.customQuestionsCount || 0);

    const list = $("lobby-players");
    list.innerHTML = "";
    room.players.forEach((p) => {
      const row = document.createElement("div");
      row.className = "player-row";
      row.innerHTML = `
        <div class="player-ident">
          <span class="player-avatar">${escapeHtml(p.avatar)}</span>
          <span>${escapeHtml(p.name)} ${p.id === room.you.id ? "<small class='muted'>(You)</small>" : ""}</span>
        </div>
        <div>
          ${p.isHost ? '<span class="badge badge-accent">Host</span>' : '<span class="badge badge-green">Ready</span>'}
        </div>
      `;
      list.appendChild(row);
    });
  }

  function renderGame(room) {
    const isHost = room.you.isHost;
    const modeInfo = room.gameModes[room.mode];
    const hasClues = ["fermi_showdown", "range_sniper"].includes(room.mode);
    $("hud-round").textContent = `Round ${room.roundIndex + 1} / ${room.totalRounds}`;
    $("hud-mode").textContent = modeInfo ? `${modeInfo.icon || ""} ${modeInfo.name}`.trim() : room.mode;
    $("hud-clues").textContent = `💡 ${room.you.cluesLeft} Clues`;
    $("hud-clues").classList.toggle("hidden", !hasClues);
    $("btn-host-skip").classList.toggle("hidden", !isHost || room.phase === "reveal");

    $("view-guessing").classList.toggle("hidden", room.phase !== "guessing");
    $("view-betting").classList.toggle("hidden", room.phase !== "betting");
    $("view-reveal").classList.toggle("hidden", room.phase !== "reveal");

    const roundKey = `${room.roundIndex}:${room.phase}:${room.currentQuestion?.id || ""}`;
    const isNewView = roundKey !== state.lastRoundKey;
    state.lastRoundKey = roundKey;

    if (room.phase === "guessing") {
      const q = room.currentQuestion || {};
      $("q-category").textContent = room.categories[q.category] || (q.category === "custom" ? "Custom Question" : (modeInfo?.name || ""));
      $("q-unit").textContent = q.unit || q.title || "Round";
      $("q-prompt").textContent = q.prompt || "";
      if (isNewView) announce(`Round ${room.roundIndex + 1}: ${q.prompt || ""}`);

      const hintBox = $("q-hint-box");
      if (q.hint) {
        hintBox.textContent = `💡 Clue: ${q.hint}`;
        hintBox.classList.remove("hidden");
      } else {
        hintBox.classList.add("hidden");
      }

      $("input-fermi").classList.toggle("hidden", room.mode !== "fermi_showdown");
      $("input-range").classList.toggle("hidden", room.mode !== "range_sniper");
      $("input-mind").classList.toggle("hidden", room.mode !== "mind_read");
      $("input-poll").classList.toggle("hidden", room.mode !== "poll_oracle");
      $("input-traps").classList.toggle("hidden", room.mode !== "brain_traps");
      $("submitted-banner").classList.toggle("hidden", !room.you.hasSubmitted);

      const noMoreClues = room.you.cluesLeft <= 0 || room.you.usedHintThisRound;
      $("btn-use-hint").disabled = noMoreClues;
      $("btn-use-hint-range").disabled = noMoreClues;

      if (isNewView) {
        $("fermi-input").value = "";
        $("fermi-parsed").textContent = "Type a number — shortcuts: K, Lakh, M, Cr, B";
        $("fermi-double").checked = false;
        $("range-min").value = "";
        $("range-max").value = "";
        $("range-min-parsed").textContent = "—";
        $("range-max-parsed").textContent = "—";
        $("calc-expr").value = "";
        $("calc-output").textContent = "= ?";

        if (room.mode === "mind_read") setupMindReadInputs(q);
        if (room.mode === "poll_oracle") setupPollInputs(q);
        if (room.mode === "brain_traps") setupTrapInputs(q);
      }
    } else if (room.phase === "betting") {
      if (isNewView) {
        state.selectedBets = [...(room.you.myBets || [])];
        announce("Side-bet time! Pick up to two guesses.");
      }
      renderBetting(room);
    } else if (room.phase === "reveal") {
      if (isNewView) announce(`Answer revealed: ${room.roundResult?.answerDisplay || ""}`);
      renderReveal(room);
    }

    const pills = $("game-player-pills");
    pills.innerHTML = "";
    room.players.forEach((p) => {
      const done =
        room.phase === "guessing" ? p.hasSubmitted :
        room.phase === "betting" ? p.hasBet : true;
      const pill = document.createElement("div");
      pill.className = `status-pill ${done ? "ready" : ""}`;
      const icon = room.phase === "reveal" ? "🏆" : (done ? "✅" : "⏳");
      pill.innerHTML = `${icon} ${escapeHtml(p.avatar)} ${escapeHtml(p.name)} <small class="muted mono">${p.score}</small>`;
      pills.appendChild(pill);
    });
  }

  function setupMindReadInputs(q) {
    const choicesBox = $("mind-choices");
    const sliderWrap = $("mind-slider-wrap");
    if (q.min === 1 && q.max === 3) {
      choicesBox.classList.remove("hidden");
      sliderWrap.classList.add("hidden");
      choicesBox.innerHTML = "";
      [1, 2, 3].forEach((n) => {
        const btn = document.createElement("button");
        btn.type = "button";
        btn.className = "mind-choice-btn";
        btn.textContent = `Option ${n}`;
        btn.onclick = async () => {
          choicesBox.querySelectorAll(".mind-choice-btn").forEach((b, idx) => b.classList.toggle("selected", idx + 1 === n));
          await submitAction("guess", { value: n }, "Pick locked in!");
        };
        choicesBox.appendChild(btn);
      });
    } else {
      choicesBox.classList.add("hidden");
      sliderWrap.classList.remove("hidden");
      const mid = Math.round((q.min + q.max) / 2);
      $("mind-slider").min = String(q.min);
      $("mind-slider").max = String(q.max);
      $("mind-slider").value = String(mid);
      $("mind-input").min = String(q.min);
      $("mind-input").max = String(q.max);
      $("mind-input").value = String(mid);
      $("mind-picked-val").textContent = String(mid);
    }
  }

  function setupPollInputs(q) {
    state.selectedPollVote = null;
    const yesBtn = $("btn-poll-yes");
    const noBtn = $("btn-poll-no");
    yesBtn.textContent = q.yesLabel || "Yes";
    noBtn.textContent = q.noLabel || "No";
    yesBtn.classList.remove("selected");
    noBtn.classList.remove("selected");
    yesBtn.setAttribute("aria-pressed", "false");
    noBtn.setAttribute("aria-pressed", "false");
    $("poll-yes-ref").textContent = q.yesLabel || "Yes";
    $("poll-slider").value = "50";
    $("poll-pct-display").textContent = "50%";
  }

  function setupTrapInputs(q) {
    state.selectedTrapIndex = null;
    const grid = $("trap-options");
    grid.innerHTML = "";
    const letters = ["A", "B", "C", "D"];
    (q.options || []).forEach((opt, idx) => {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "trap-option-btn";
      btn.setAttribute("aria-pressed", "false");
      btn.textContent = `${letters[idx] || idx + 1}. ${opt}`;
      btn.onclick = async () => {
        state.selectedTrapIndex = idx;
        grid.querySelectorAll(".trap-option-btn").forEach((b, j) => {
          b.classList.toggle("selected", j === idx);
          b.setAttribute("aria-pressed", String(j === idx));
        });
        await submitAction("guess", { choiceIndex: idx }, "Answer locked in!");
      };
      grid.appendChild(btn);
    });
  }

  function renderBetting(room) {
    const grid = $("bet-cards");
    grid.innerHTML = "";
    const counts = {};
    state.selectedBets.forEach((id) => { counts[id] = (counts[id] || 0) + 1; });
    $("bet-chips-count").textContent = String(state.selectedBets.length);

    room.anonymousGuesses.forEach((g) => {
      const chipCount = counts[g.id] || 0;
      const card = document.createElement("button");
      card.type = "button";
      card.className = `bet-card ${chipCount > 0 ? "has-chip" : ""}`;
      card.innerHTML = `
        <div class="bet-card-label">${escapeHtml(g.label)} ${g.isYours ? "• YOURS" : ""}</div>
        <div class="bet-card-val mono">${escapeHtml(g.display)}</div>
        <div class="bet-chips-badge">${"🪙".repeat(chipCount)}</div>
      `;
      card.onclick = () => {
        if (chipCount >= 2) {
          state.selectedBets = state.selectedBets.filter((id) => id !== g.id);
        } else {
          if (state.selectedBets.length >= 2) state.selectedBets.shift();
          state.selectedBets.push(g.id);
        }
        renderBetting(room);
      };
      grid.appendChild(card);
    });
  }

  function renderReveal(room) {
    const res = room.roundResult;
    if (!res) return;
    $("reveal-answer").textContent = res.answerDisplay;
    $("reveal-explanation").textContent = res.explanation || "";

    const rowsBox = $("reveal-rows");
    rowsBox.innerHTML = "";
    res.rows.forEach((r) => {
      const isWin = Boolean(r.isClosest || r.isWinner || (res.mode === "range_sniper" && r.closestBonus > 0));
      const row = document.createElement("div");
      row.className = `reveal-row ${isWin ? "winner" : ""}`;

      let guessLine = "";
      let breakdown = "";
      if (res.mode === "fermi_showdown") {
        guessLine = r.guessDisplay
          ? `Guessed <strong class="mono">${escapeHtml(r.guessDisplay)}</strong> • ${escapeHtml(r.accuracyLabel)}${r.doubleDown ? " • ⚡2x" : ""}`
          : "No guess submitted";
        const parts = [`Acc +${r.accuracyPts}`];
        if (r.closestBonus) parts.push(`Closest +${r.closestBonus}`);
        if (r.doubleDelta) parts.push(`2x ${r.doubleDelta > 0 ? "+" : ""}${r.doubleDelta}`);
        if (r.betPts) parts.push(`Bets +${r.betPts}`);
        breakdown = parts.join(" • ");
      } else if (res.mode === "range_sniper") {
        guessLine = `Range: <strong class="mono">${escapeHtml(r.rangeDisplay)}</strong> • ${r.hit ? "🎯 HIT!" : "💨 Missed"}`;
        breakdown = r.closestBonus ? `Hit +${r.accuracyPts} • Tightest +${r.closestBonus}` : `Total ${r.totalScore} pts`;
      } else if (res.mode === "poll_oracle") {
        guessLine = `Voted <strong>${escapeHtml(r.voteLabel)}</strong> • Predicted <strong class="mono">${r.predictedPct ?? "—"}%</strong>`;
        breakdown = r.closestBonus ? `Prediction +${r.accuracyPts} • Closest +${r.closestBonus}` : `Total ${r.totalScore} pts`;
      } else if (res.mode === "brain_traps") {
        guessLine = `Picked <strong>${escapeHtml(r.pickedText)}</strong> ${r.isWinner ? "✅" : "❌"}`;
        breakdown = `Total: ${r.totalScore} pts`;
      } else {
        guessLine = r.pick !== null && r.pick !== undefined ? `Picked <strong class="mono">${r.pick}</strong>` : "No pick";
        breakdown = `Total: ${r.totalScore} pts`;
      }

      row.innerHTML = `
        <div class="reveal-left">
          <span class="player-avatar">${escapeHtml(r.avatar)}</span>
          <div>
            <div><strong>${escapeHtml(r.name)}</strong> ${isWin ? "👑" : ""}</div>
            <div class="reveal-guess-meta">${guessLine}</div>
          </div>
        </div>
        <div class="reveal-right">
          <div class="reveal-pts mono">+${r.roundTotal} pts</div>
          <div class="reveal-breakdown mono">${escapeHtml(breakdown)} (Total: ${r.totalScore})</div>
        </div>
      `;
      rowsBox.appendChild(row);
    });

    const isHost = room.you.isHost;
    const isLast = room.roundIndex + 1 >= room.totalRounds;
    $("btn-next-round").textContent = isLast ? "🏆 See Final Podium" : "Next Round →";
    $("btn-next-round").classList.toggle("hidden", !isHost);
    $("reveal-wait-host").classList.toggle("hidden", isHost);
  }

  function renderPodium(room) {
    const box = $("podium-standings");
    box.innerHTML = "";
    const medals = ["🥇", "🥈", "🥉"];
    room.players.forEach((p, idx) => {
      const row = document.createElement("div");
      row.className = `podium-row ${idx === 0 ? "rank-1" : ""}`;
      row.innerHTML = `
        <div class="player-ident">
          <span style="font-size:22px">${medals[idx] || `#${idx + 1}`}</span>
          <span class="player-avatar">${escapeHtml(p.avatar)}</span>
          <strong>${escapeHtml(p.name)}</strong>
        </div>
        <div class="reveal-pts mono">${p.score.toLocaleString()} pts</div>
      `;
      box.appendChild(row);
    });

    const hist = $("podium-history");
    hist.innerHTML = "";
    (room.history || []).forEach((h) => {
      const item = document.createElement("div");
      item.className = "history-item";
      item.innerHTML = `<span><strong>R${h.round}:</strong> ${escapeHtml(h.prompt)}</span><strong class="mono" style="color:var(--accent)">${escapeHtml(h.answerDisplay)}</strong>`;
      hist.appendChild(item);
    });

    $("btn-play-again").classList.toggle("hidden", !room.you.isHost);
    $("podium-wait-host").classList.toggle("hidden", room.you.isHost);
  }

  function startTimerLoop() {
    if (state.timerInterval) clearInterval(state.timerInterval);
    state.timerInterval = setInterval(() => {
      const room = state.room;
      if (!room || !room.phaseEndsAt || !["guessing", "betting"].includes(room.phase)) {
        $("timer-text").textContent = "--";
        $("timer-bar-fill").style.width = "100%";
        $("timer-box").classList.remove("urgent");
        return;
      }
      const nowSec = Date.now() / 1000 + state.clockOffsetSec;
      const rem = Math.max(0, room.phaseEndsAt - nowSec);
      const total = room.phase === "guessing" ? room.settings.guessSeconds : room.settings.betSeconds;
      const pct = Math.max(0, Math.min(100, (rem / Math.max(total, 1)) * 100));
      $("timer-text").textContent = `${Math.ceil(rem)}s`;
      $("timer-bar-fill").style.width = `${pct}%`;
      $("timer-box").classList.toggle("urgent", rem <= 7);
    }, 200);
  }

  async function updateSettings(patch) {
    try {
      await transport.action("settings", patch);
    } catch (err) {
      showToast(err.message, true);
    }
  }

  async function submitAction(name, payload, toastMsg = null) {
    try {
      await transport.action(name, payload);
      if (toastMsg) showToast(toastMsg);
    } catch (err) {
      showToast(err.message, true);
    }
  }

  async function copyInviteLink() {
    if (!transport.roomCode) return;
    const base = window.location.href.split("?")[0];
    const url = `${base}?room=${transport.roomCode}`;
    try {
      await navigator.clipboard.writeText(url);
      showToast(`Invite link copied! Room ${transport.roomCode}`);
    } catch {
      showToast(`Share code ${transport.roomCode} or URL: ${url}`);
    }
  }

  function initTheme() {
    const saved = localStorage.getItem("mindroom_theme") || "dark";
    document.documentElement.setAttribute("data-theme", saved);
    $("btn-theme-toggle").textContent = saved === "dark" ? "☀" : "🌙";
    $("btn-theme-toggle").onclick = () => {
      const cur = document.documentElement.getAttribute("data-theme") || "dark";
      const next = cur === "dark" ? "light" : "dark";
      document.documentElement.setAttribute("data-theme", next);
      localStorage.setItem("mindroom_theme", next);
      $("btn-theme-toggle").textContent = next === "dark" ? "☀" : "🌙";
    };
  }

  function initAvatarPicker() {
    const box = $("avatar-picker");
    AVATARS.forEach((av) => {
      const btn = document.createElement("button");
      btn.type = "button";
      const sel = av === state.selectedAvatar;
      btn.className = `avatar-btn ${sel ? "selected" : ""}`;
      btn.setAttribute("aria-pressed", String(sel));
      btn.setAttribute("aria-label", `Avatar ${av}`);
      btn.textContent = av;
      btn.onclick = () => {
        state.selectedAvatar = av;
        localStorage.setItem("mindroom_avatar", av);
        box.querySelectorAll(".avatar-btn").forEach((b) => {
          const isSel = b.textContent === av;
          b.classList.toggle("selected", isSel);
          b.setAttribute("aria-pressed", String(isSel));
        });
      };
      box.appendChild(btn);
    });
  }

  function bindEvents() {
    const savedName = localStorage.getItem("mindroom_name");
    if (savedName) $("player-name").value = savedName;

    $("btn-create-room").onclick = async () => {
      const name = $("player-name").value.trim() || "Host";
      localStorage.setItem("mindroom_name", name);
      $("btn-create-room").disabled = true;
      try {
        await transport.createRoom(name, state.selectedAvatar);
      } catch (err) {
        showToast(err.message, true);
      } finally {
        $("btn-create-room").disabled = false;
      }
    };

    const handleJoin = async () => {
      const code = $("join-code").value.trim().toUpperCase();
      const name = $("player-name").value.trim();
      if (!code) return showToast("Enter a 4-letter room code.", true);
      if (!name) return showToast("Enter your nickname first!", true);
      localStorage.setItem("mindroom_name", name);
      $("btn-join-room").disabled = true;
      try {
        const stored = JSON.parse(localStorage.getItem(`mindroom_auth_${code}`) || "null");
        await transport.joinRoom(code, name, state.selectedAvatar, stored?.token || "");
      } catch (err) {
        showToast(err.message, true);
      } finally {
        $("btn-join-room").disabled = false;
      }
    };
    $("btn-join-room").onclick = handleJoin;
    $("join-code").addEventListener("keydown", (e) => { if (e.key === "Enter") handleJoin(); });

    $("btn-copy-invite").onclick = copyInviteLink;
    $("copy-link-top").onclick = copyInviteLink;

    $("setting-category").onchange = (e) => updateSettings({ category: e.target.value });
    $("setting-rounds").onchange = (e) => updateSettings({ totalRounds: Number(e.target.value) });
    $("setting-timer").onchange = (e) => updateSettings({ guessSeconds: Number(e.target.value) });
    $("setting-betting").onchange = (e) => updateSettings({ bettingEnabled: e.target.value === "true" });

    $("btn-toggle-custom").onclick = () => {
      const panel = $("custom-q-panel");
      panel.classList.toggle("hidden");
      $("btn-toggle-custom").setAttribute("aria-expanded", String(!panel.classList.contains("hidden")));
    };
    $("btn-add-custom").onclick = async () => {
      await submitAction("custom-question", {
        prompt: $("cq-prompt").value,
        answer: $("cq-answer").value,
        unit: $("cq-unit").value,
        hint: $("cq-hint").value,
      }, "Custom question added!");
      $("cq-prompt").value = "";
      $("cq-answer").value = "";
      $("cq-unit").value = "";
      $("cq-hint").value = "";
    };

    $("btn-start-game").onclick = () => submitAction("start", {});
    $("btn-host-skip").onclick = () => submitAction("advance", {});

    // Fermi input
    $("fermi-input").oninput = () => {
      const val = parseHumanNumber($("fermi-input").value);
      $("fermi-parsed").textContent = val === null
        ? "Enter a valid number (e.g. 65M, 1.5 crore, 400k)"
        : `= ${val.toLocaleString()} (${formatCompact(val)})`;
    };
    const submitFermi = () => submitAction("guess", {
      value: $("fermi-input").value,
      doubleDown: $("fermi-double").checked,
    }, "Guess locked in!");
    $("btn-submit-fermi").onclick = submitFermi;
    $("fermi-input").addEventListener("keydown", (e) => { if (e.key === "Enter") submitFermi(); });

    document.querySelectorAll(".mult-pill").forEach((pill) => {
      pill.onclick = () => {
        const inp = $("fermi-input");
        const base = inp.value.replace(/[a-zA-Z\s]+$/, "").trim();
        if (!base) { inp.focus(); return; }
        inp.value = `${base}${pill.dataset.suffix}`;
        inp.dispatchEvent(new Event("input"));
      };
    });

    $("calc-expr").oninput = () => {
      const res = evalFermiExpression($("calc-expr").value);
      $("calc-output").textContent = res === null ? "= ?" : `= ${formatCompact(res)} (${Math.round(res).toLocaleString()})`;
    };
    $("btn-calc-use").onclick = () => {
      const res = evalFermiExpression($("calc-expr").value);
      if (res === null) return showToast("Type a valid math expression first.", true);
      $("fermi-input").value = formatCompact(res);
      $("fermi-input").dispatchEvent(new Event("input"));
    };

    // Range Sniper
    const updateRangePreview = (id, out) => {
      const val = parseHumanNumber($(id).value);
      $(out).textContent = val === null ? "—" : `= ${formatCompact(val)}`;
    };
    $("range-min").oninput = () => updateRangePreview("range-min", "range-min-parsed");
    $("range-max").oninput = () => updateRangePreview("range-max", "range-max-parsed");
    $("btn-submit-range").onclick = () => submitAction("guess", {
      minValue: $("range-min").value,
      maxValue: $("range-max").value,
    }, "Range locked in!");

    $("btn-use-hint").onclick = () => submitAction("hint", {}, "Clue revealed!");
    $("btn-use-hint-range").onclick = () => submitAction("hint", {}, "Clue revealed!");

    // Mind-Read
    $("mind-slider").oninput = () => {
      $("mind-input").value = $("mind-slider").value;
      $("mind-picked-val").textContent = $("mind-slider").value;
    };
    $("mind-input").oninput = () => {
      $("mind-slider").value = $("mind-input").value;
      $("mind-picked-val").textContent = $("mind-input").value || "—";
    };
    $("btn-submit-mind").onclick = () => submitAction("guess", { value: $("mind-input").value }, "Pick locked in!");

    // Poll Oracle
    const pickPollVote = (vote) => {
      state.selectedPollVote = vote;
      $("btn-poll-yes").classList.toggle("selected", vote === "yes");
      $("btn-poll-no").classList.toggle("selected", vote === "no");
      $("btn-poll-yes").setAttribute("aria-pressed", String(vote === "yes"));
      $("btn-poll-no").setAttribute("aria-pressed", String(vote === "no"));
    };
    $("btn-poll-yes").onclick = () => pickPollVote("yes");
    $("btn-poll-no").onclick = () => pickPollVote("no");
    $("poll-slider").oninput = () => { $("poll-pct-display").textContent = `${$("poll-slider").value}%`; };
    $("btn-submit-poll").onclick = () => submitAction("guess", {
      vote: state.selectedPollVote,
      predictedPct: Number($("poll-slider").value),
    }, "Vote & prediction locked!");

    // Betting, Reactions & Navigation
    $("btn-submit-bet").onclick = () => submitAction("bet", { guessIds: state.selectedBets }, "Bets locked in!");
    document.querySelectorAll(".react-btn").forEach((btn) => {
      btn.onclick = () => transport.action("react", { emoji: btn.dataset.emoji }).catch(() => {});
    });
    $("btn-next-round").onclick = () => submitAction("next", {});
    $("btn-play-again").onclick = () => submitAction("lobby", {});
  }

  async function initSession() {
    await transport.detectMode();
    const params = new URLSearchParams(window.location.search);
    const code = (params.get("room") || "").trim().toUpperCase();
    if (!code) return;
    $("join-code").value = code;
    const stored = JSON.parse(localStorage.getItem(`mindroom_auth_${code}`) || "null");
    if (!stored?.token) return;
    try {
      await transport.joinRoom(code, localStorage.getItem("mindroom_name") || "", state.selectedAvatar, stored.token);
    } catch {
      // Room expired or host closed; user can create/join fresh
    }
  }

  initTheme();
  initAvatarPicker();
  bindEvents();
  startTimerLoop();
  initSession();
})();
