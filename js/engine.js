(() => {
  const ROOM_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789";
  const AVATARS = ["🧠", "🦊", "🦉", "🚀", "⚡", "🎯", "🐙", "🐉", "🌵", "🎩", "👾", "🦄"];
  const GAME_MODES = {
    fermi_showdown: {
      id: "fermi_showdown",
      name: "Fermi Showdown",
      icon: "🎯",
      tagline: "Wild guesstimates + side-bets on who nailed it",
    },
    range_sniper: {
      id: "range_sniper",
      name: "Range Sniper",
      icon: "📐",
      tagline: "Guess a Min–Max range; tighter hits score huge",
    },
    mind_read: {
      id: "mind_read",
      name: "Mind-Read",
      icon: "🃏",
      tagline: "2/3 of Average, Lowest Unique & game-theory traps",
    },
    poll_oracle: {
      id: "poll_oracle",
      name: "Poll Oracle",
      icon: "🔮",
      tagline: "Vote Yes/No on spicy dilemmas & predict the room %",
    },
    brain_traps: {
      id: "brain_traps",
      name: "Brain Traps",
      icon: "🧩",
      tagline: "Cognitive illusions & paradoxes where gut instinct lies",
    },
  };

  const MULTIPLIERS = {
    k: 1e3, thousand: 1e3,
    l: 1e5, lac: 1e5, lacs: 1e5, lakh: 1e5, lakhs: 1e5,
    m: 1e6, mn: 1e6, million: 1e6, millions: 1e6,
    cr: 1e7, crore: 1e7, crores: 1e7,
    b: 1e9, bn: 1e9, billion: 1e9, billions: 1e9,
    t: 1e12, tn: 1e12, trillion: 1e12, trillions: 1e12,
  };

  function parseHumanNumber(raw) {
    if (typeof raw === "number") return Number.isFinite(raw) ? raw : null;
    if (typeof raw !== "string") return null;
    const cleaned = raw.trim().replace(/[,_\s]/g, "");
    if (!cleaned) return null;
    const m = cleaned.match(/^([+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:e[+-]?\d+)?)([a-zA-Z]*)$/);
    if (!m) return null;
    const base = Number(m[1]);
    if (!Number.isFinite(base)) return null;
    const suffix = m[2].toLowerCase();
    if (!suffix) return base;
    const mult = MULTIPLIERS[suffix];
    if (!mult) return null;
    const val = base * mult;
    return Number.isFinite(val) ? val : null;
  }

  function formatCompact(val) {
    if (!Number.isFinite(val)) return String(val);
    const abs = Math.abs(val);
    if (abs >= 1e12) return `${(val / 1e12).toFixed(2).replace(/\.?0+$/, "")}T`;
    if (abs >= 1e9) return `${(val / 1e9).toFixed(2).replace(/\.?0+$/, "")}B`;
    if (abs >= 1e6) return `${(val / 1e6).toFixed(2).replace(/\.?0+$/, "")}M`;
    if (abs >= 1e4) return `${(val / 1e3).toFixed(1).replace(/\.?0+$/, "")}K`;
    if (abs >= 100) return Math.round(val).toLocaleString();
    return Number.isInteger(val) ? String(val) : val.toFixed(2).replace(/\.?0+$/, "");
  }

  function uid(len = 10) {
    const chars = "abcdefghijklmnopqrstuvwxyz0123456789";
    let s = "";
    for (let i = 0; i < len; i++) s += chars[Math.floor(Math.random() * chars.length)];
    return s;
  }

  function shuffle(arr) {
    const copy = [...arr];
    for (let i = copy.length - 1; i > 0; i--) {
      const j = Math.floor(Math.random() * (i + 1));
      [copy[i], copy[j]] = [copy[j], copy[i]];
    }
    return copy;
  }

  function computeLogError(guess, answer) {
    if (answer === 0) return Math.abs(Math.log10(Math.abs(guess) + 1));
    if (guess <= 0 && answer > 0) return 6;
    if (guess >= 0 && answer < 0) return 6;
    return Math.abs(Math.log10(Math.abs(guess) / Math.abs(answer)));
  }

  function computeFermiScore(guess, answer) {
    const logErr = computeLogError(guess, answer);
    if (logErr > 4) return [0, logErr];
    const score = Math.round(1000 * Math.exp(-1.15 * logErr));
    return [Math.max(0, Math.min(1000, score)), logErr];
  }

  function describeAccuracy(guess, answer) {
    if (answer === 0) return guess === 0 ? "Exact!" : `Off by ${formatCompact(Math.abs(guess))}`;
    if (guess <= 0 && answer > 0) return "Wrong sign";
    const ratio = guess / answer;
    const pct = Math.abs(guess - answer) / Math.abs(answer);
    if (pct <= 0.02) return "Bullseye! (<2% off)";
    if (pct <= 0.10) return `Spot on! (${Math.round(pct * 100)}% off)`;
    if (pct <= 0.25) return `Very close (${Math.round(pct * 100)}% off)`;
    if (pct <= 0.50) return `Close (${Math.round(pct * 100)}% off)`;
    if (ratio > 1) return `${ratio.toFixed(1)}x too high`;
    return `${(1 / Math.max(ratio, 1e-12)).toFixed(1)}x too low`;
  }

  function computeRangeScore(minVal, maxVal, answer) {
    let a = minVal;
    let b = maxVal;
    if (a > b) [a, b] = [b, a];
    if (!(a <= answer && answer <= b)) return [false, 0];
    if (a === b) return [true, 1200];
    const logWidth = (a > 0 && b > 0)
      ? Math.log10(b / a)
      : Math.log10(1 + (b - a) / Math.max(Math.abs(answer), 1));
    const score = Math.round(1000 * Math.exp(-0.9 * logWidth));
    return [true, Math.max(50, Math.min(1000, score))];
  }

  class ServerlessGameEngine {
    constructor(hostName, avatar, desiredCode = null) {
      let code = (desiredCode || "").trim().toUpperCase();
      if (!code) {
        code = Array.from({ length: 4 }, () => ROOM_ALPHABET[Math.floor(Math.random() * ROOM_ALPHABET.length)]).join("");
      }
      const hostId = uid(12);
      const token = uid(24);
      const cleanName = (hostName || "Host").trim().slice(0, 20) || "Host";
      const cleanAvatar = AVATARS.includes(avatar) ? avatar : AVATARS[0];
      this.hostAuth = { playerId: hostId, token };
      this.room = {
        code,
        hostId,
        phase: "lobby",
        settings: {
          gameMode: "fermi_showdown",
          category: "all",
          totalRounds: 5,
          guessSeconds: 45,
          betSeconds: 20,
          bettingEnabled: true,
        },
        players: {
          [hostId]: {
            id: hostId,
            token,
            name: cleanName,
            avatar: cleanAvatar,
            score: 0,
            cluesLeft: 2,
            connected: true,
          },
        },
        customQuestions: [],
        deck: [],
        roundIndex: 0,
        currentQuestion: null,
        phaseEndsAt: null,
        submissions: {},
        usedHints: new Set(),
        anonymousGuesses: [],
        bets: {},
        roundResult: null,
        history: [],
      };
    }

    joinPlayer(name, avatar, token = "") {
      const r = this.room;
      if (token) {
        for (const p of Object.values(r.players)) {
          if (p.token === token) {
            p.connected = true;
            if (name && name.trim()) p.name = name.trim().slice(0, 20);
            if (AVATARS.includes(avatar)) p.avatar = avatar;
            return { playerId: p.id, token: p.token };
          }
        }
      }
      const cleanName = (name || "").trim().slice(0, 20);
      if (!cleanName) throw new Error("Please enter a nickname to join.");
      if (Object.keys(r.players).length >= 16) throw new Error("Room is full (max 16 players).");
      const used = new Set(Object.values(r.players).map((p) => p.avatar));
      const chosen = AVATARS.includes(avatar)
        ? avatar
        : (AVATARS.find((a) => !used.has(a)) || AVATARS[0]);
      const id = uid(12);
      const newToken = uid(24);
      r.players[id] = {
        id,
        token: newToken,
        name: cleanName,
        avatar: chosen,
        score: 0,
        cluesLeft: 2,
        connected: true,
      };
      return { playerId: id, token: newToken };
    }

    setConnected(playerId, isConnected) {
      if (this.room.players[playerId]) {
        this.room.players[playerId].connected = isConnected;
      }
    }

    updateSettings(playerId, patch) {
      this._requireHost(playerId);
      if (this.room.phase !== "lobby") throw new Error("Settings can only be changed in the lobby.");
      const s = this.room.settings;
      if (patch.gameMode && GAME_MODES[patch.gameMode]) s.gameMode = patch.gameMode;
      if (patch.category && window.MindRoomData.CATEGORIES[patch.category]) s.category = patch.category;
      if (patch.totalRounds !== undefined) s.totalRounds = Math.max(1, Math.min(12, Number(patch.totalRounds) || 5));
      if (patch.guessSeconds !== undefined) s.guessSeconds = Math.max(15, Math.min(180, Number(patch.guessSeconds) || 45));
      if (patch.bettingEnabled !== undefined) s.bettingEnabled = Boolean(patch.bettingEnabled);
    }

    addCustomQuestion(playerId, payload) {
      this._requirePlayer(playerId);
      const prompt = String(payload.prompt || "").trim();
      const unit = String(payload.unit || "").trim() || "count";
      const answer = parseHumanNumber(payload.answer);
      if (prompt.length < 6) throw new Error("Question prompt must be at least 6 characters.");
      if (answer === null) throw new Error("Answer must be a valid number (e.g. 5000, 1.5M, 2 crore).");
      const author = this.room.players[playerId].name;
      this.room.customQuestions.push({
        id: `custom_${uid(8)}`,
        category: "custom",
        prompt: prompt.slice(0, 220),
        unit: unit.slice(0, 40),
        answer,
        answerDisplay: `${formatCompact(answer)} ${unit}`,
        hint: String(payload.hint || "").trim().slice(0, 200) || "No hint provided.",
        explanation: `Submitted by ${author}!`,
        author,
      });
    }

    startGame(playerId) {
      this._requireHost(playerId);
      const r = this.room;
      const mode = r.settings.gameMode;
      const data = window.MindRoomData;
      for (const p of Object.values(r.players)) {
        p.score = 0;
        p.cluesLeft = 2;
      }
      r.history = [];
      r.roundIndex = 0;

      if (mode === "mind_read") {
        const pool = shuffle(data.MIND_READ_ROUNDS);
        r.deck = pool.slice(0, Math.min(r.settings.totalRounds, pool.length));
      } else if (mode === "poll_oracle") {
        const pool = shuffle(data.POLL_ORACLE_ROUNDS);
        r.deck = pool.slice(0, Math.min(r.settings.totalRounds, pool.length));
      } else if (mode === "brain_traps") {
        const pool = shuffle(data.BRAIN_TRAPS);
        r.deck = pool.slice(0, Math.min(r.settings.totalRounds, pool.length));
      } else {
        const cat = r.settings.category;
        const base = shuffle(data.FERMI_QUESTIONS.filter((q) => cat === "all" || q.category === cat));
        const combined = [...shuffle(r.customQuestions), ...base];
        r.deck = combined.slice(0, Math.min(r.settings.totalRounds, combined.length));
      }
      if (!r.deck.length) throw new Error("No questions available.");
      this._beginRound();
    }

    returnToLobby(playerId) {
      this._requireHost(playerId);
      const r = this.room;
      r.phase = "lobby";
      r.phaseEndsAt = null;
      r.currentQuestion = null;
      r.submissions = {};
      r.anonymousGuesses = [];
      r.bets = {};
      r.roundResult = null;
    }

    useHint(playerId) {
      const r = this.room;
      this._requirePlayer(playerId);
      if (r.phase !== "guessing") throw new Error("Hints only work during guessing.");
      if (["mind_read", "poll_oracle", "brain_traps"].includes(r.settings.gameMode)) {
        throw new Error("No hints in this game mode.");
      }
      const p = r.players[playerId];
      if (!r.usedHints.has(playerId)) {
        if (p.cluesLeft <= 0) throw new Error("No Clue Tokens left!");
        p.cluesLeft -= 1;
        r.usedHints.add(playerId);
      }
    }

    submitGuess(playerId, payload) {
      const r = this.room;
      this._requirePlayer(playerId);
      if (r.phase !== "guessing") throw new Error("Guessing phase has ended.");
      const mode = r.settings.gameMode;
      const now = Date.now() / 1000;

      if (mode === "fermi_showdown") {
        const val = parseHumanNumber(payload.value);
        if (val === null) throw new Error("Enter a valid number (e.g. 25M, 1.5 lakh, 12000).");
        r.submissions[playerId] = { value: val, doubleDown: Boolean(payload.doubleDown), submittedAt: now };
      } else if (mode === "range_sniper") {
        let minV = parseHumanNumber(payload.minValue);
        let maxV = parseHumanNumber(payload.maxValue);
        if (minV === null || maxV === null) throw new Error("Enter valid numbers for both Min and Max.");
        if (minV > maxV) [minV, maxV] = [maxV, minV];
        r.submissions[playerId] = { minValue: minV, maxValue: maxV, submittedAt: now };
      } else if (mode === "mind_read") {
        const q = r.currentQuestion;
        const num = Math.round(Number(payload.value));
        if (!Number.isFinite(num) || num < q.min || num > q.max) {
          throw new Error(`Number must be between ${q.min} and ${q.max}.`);
        }
        r.submissions[playerId] = { value: num, submittedAt: now };
      } else if (mode === "poll_oracle") {
        const vote = String(payload.vote || "").toLowerCase();
        if (vote !== "yes" && vote !== "no") throw new Error("Pick Yes or No first.");
        const pct = Math.max(0, Math.min(100, Math.round(Number(payload.predictedPct ?? 50))));
        r.submissions[playerId] = { vote, predictedPct: pct, submittedAt: now };
      } else if (mode === "brain_traps") {
        const q = r.currentQuestion;
        const idx = Number(payload.choiceIndex);
        if (!Number.isInteger(idx) || idx < 0 || idx >= q.options.length) {
          throw new Error("Select one of the options.");
        }
        r.submissions[playerId] = { choiceIndex: idx, submittedAt: now };
      }

      const active = Object.values(r.players).filter((p) => p.connected);
      if (active.length && active.every((p) => r.submissions[p.id])) {
        this._finishGuessing();
      }
    }

    submitBet(playerId, guessIds) {
      const r = this.room;
      this._requirePlayer(playerId);
      if (r.phase !== "betting") throw new Error("Betting phase is not active.");
      const valid = new Set(r.anonymousGuesses.map((g) => g.id));
      const cleaned = (Array.isArray(guessIds) ? guessIds : []).filter((id) => valid.has(id)).slice(0, 2);
      if (!cleaned.length) throw new Error("Select at least 1 guess to bet on.");
      r.bets[playerId] = cleaned;
      const active = Object.values(r.players).filter((p) => p.connected);
      if (active.length && active.every((p) => r.bets[p.id])) {
        this._resolveFermiReveal();
      }
    }

    nextRound(playerId) {
      this._requireHost(playerId);
      const r = this.room;
      if (r.phase !== "reveal") throw new Error("Can only advance from reveal phase.");
      if (r.roundIndex + 1 >= r.deck.length) {
        r.phase = "podium";
        r.phaseEndsAt = null;
      } else {
        r.roundIndex += 1;
        this._beginRound();
      }
    }

    forceAdvance(playerId) {
      this._requireHost(playerId);
      const r = this.room;
      if (r.phase === "guessing") this._finishGuessing();
      else if (r.phase === "betting") this._resolveFermiReveal();
    }

    tick() {
      const r = this.room;
      if (!r.phaseEndsAt) return false;
      const now = Date.now() / 1000;
      if (now < r.phaseEndsAt) return false;
      if (r.phase === "guessing") {
        this._finishGuessing();
        return true;
      }
      if (r.phase === "betting") {
        this._resolveFermiReveal();
        return true;
      }
      return false;
    }

    _requirePlayer(id) {
      if (!this.room.players[id]) throw new Error("Not a member of this room.");
    }

    _requireHost(id) {
      this._requirePlayer(id);
      if (this.room.hostId !== id) throw new Error("Only the host can do that.");
    }

    _beginRound() {
      const r = this.room;
      r.currentQuestion = r.deck[r.roundIndex];
      r.phase = "guessing";
      r.submissions = {};
      r.usedHints = new Set();
      r.anonymousGuesses = [];
      r.bets = {};
      r.roundResult = null;
      r.phaseEndsAt = Date.now() / 1000 + r.settings.guessSeconds;
    }

    _finishGuessing() {
      const mode = this.room.settings.gameMode;
      if (mode === "fermi_showdown") {
        const entries = Object.entries(this.room.submissions).map(([pid, sub]) => ({
          id: `g_${uid(8)}`,
          ownerId: pid,
          value: sub.value,
          display: formatCompact(sub.value),
          doubleDown: Boolean(sub.doubleDown),
        }));
        entries.sort((a, b) => a.value - b.value);
        this.room.anonymousGuesses = entries;
        if (this.room.settings.bettingEnabled && entries.length >= 2) {
          this.room.phase = "betting";
          this.room.bets = {};
          this.room.phaseEndsAt = Date.now() / 1000 + this.room.settings.betSeconds;
        } else {
          this._resolveFermiReveal();
        }
      } else if (mode === "range_sniper") this._resolveRangeReveal();
      else if (mode === "mind_read") this._resolveMindReadReveal();
      else if (mode === "poll_oracle") this._resolvePollOracleReveal();
      else if (mode === "brain_traps") this._resolveBrainTrapsReveal();
    }

    _resolveFermiReveal() {
      const r = this.room;
      const q = r.currentQuestion;
      const answer = q.answer;
      const entries = r.anonymousGuesses;
      let bestErr = Infinity;
      const scored = entries.map((e) => {
        const [acc, err] = computeFermiScore(e.value, answer);
        if (err < bestErr) bestErr = err;
        return { e, acc, err };
      });
      const winnerIds = new Set(scored.filter((x) => Math.abs(x.err - bestErr) < 1e-9).map((x) => x.e.id));
      const entryByOwner = Object.fromEntries(entries.map((e) => [e.ownerId, e]));

      const rows = Object.entries(r.players).map(([pid, p]) => {
        const ge = entryByOwner[pid];
        let accPts = 0, closestBonus = 0, doubleDelta = 0, logErr = 99, isClosest = false;
        let guessDisplay = null, accuracyLabel = "No guess";
        if (ge) {
          [accPts, logErr] = computeFermiScore(ge.value, answer);
          guessDisplay = ge.display;
          accuracyLabel = describeAccuracy(ge.value, answer);
          isClosest = winnerIds.has(ge.id);
          if (isClosest) closestBonus = 250;
          if (ge.doubleDown) {
            if (logErr <= 0.305 || isClosest) doubleDelta = Math.round(accPts * 0.5);
            else if (logErr > 0.70) doubleDelta = -150;
          }
        }
        const chips = r.bets[pid] || [];
        const winningChips = chips.filter((gid) => winnerIds.has(gid)).length;
        const betPts = winningChips * 200;
        const roundTotal = Math.max(0, accPts + closestBonus + doubleDelta + betPts);
        p.score += roundTotal;
        return {
          playerId: pid, name: p.name, avatar: p.avatar,
          guessDisplay, accuracyLabel, logError: Number(logErr.toFixed(3)),
          isClosest, doubleDown: ge ? ge.doubleDown : false,
          accuracyPts: accPts, closestBonus, doubleDelta, betPts,
          roundTotal, totalScore: p.score,
        };
      });
      rows.sort((a, b) => (b.roundTotal - a.roundTotal) || (a.logError - b.logError));
      r.phase = "reveal";
      r.phaseEndsAt = null;
      r.roundResult = { mode: "fermi_showdown", answerDisplay: q.answerDisplay, explanation: q.explanation, rows };
      r.history.push({ round: r.roundIndex + 1, prompt: q.prompt, answerDisplay: q.answerDisplay });
    }

    _resolveRangeReveal() {
      const r = this.room;
      const q = r.currentQuestion;
      const answer = q.answer;
      let bestPts = -1;
      for (const sub of Object.values(r.submissions)) {
        const [hit, pts] = computeRangeScore(sub.minValue, sub.maxValue, answer);
        if (hit && pts > bestPts) bestPts = pts;
      }
      const rows = Object.entries(r.players).map(([pid, p]) => {
        const sub = r.submissions[pid];
        let hit = false, pts = 0, bonus = 0, rangeDisplay = "No range";
        if (sub) {
          [hit, pts] = computeRangeScore(sub.minValue, sub.maxValue, answer);
          rangeDisplay = `${formatCompact(sub.minValue)} – ${formatCompact(sub.maxValue)}`;
          if (hit && pts === bestPts && bestPts > 0) bonus = 200;
        }
        const total = pts + bonus;
        p.score += total;
        return {
          playerId: pid, name: p.name, avatar: p.avatar,
          rangeDisplay, hit, accuracyPts: pts, closestBonus: bonus,
          roundTotal: total, totalScore: p.score,
        };
      });
      rows.sort((a, b) => (b.roundTotal - a.roundTotal) || (b.accuracyPts - a.accuracyPts));
      r.phase = "reveal";
      r.phaseEndsAt = null;
      r.roundResult = { mode: "range_sniper", answerDisplay: q.answerDisplay, explanation: q.explanation, rows };
      r.history.push({ round: r.roundIndex + 1, prompt: q.prompt, answerDisplay: q.answerDisplay });
    }

    _resolveMindReadReveal() {
      const r = this.room;
      const q = r.currentQuestion;
      const picks = Object.fromEntries(Object.entries(r.submissions).map(([pid, s]) => [pid, s.value]));
      const vals = Object.values(picks);
      let summary = "";
      let winners = new Set();
      const scores = {};
      if (!vals.length) {
        summary = "Nobody locked in a choice this round!";
      } else if (q.type === "two_thirds" || q.type === "target_multiplier") {
        const avg = vals.reduce((a, b) => a + b, 0) / vals.length;
        const mult = q.type === "two_thirds" ? (2 / 3) : (q.multiplier || 1.5);
        const target = Math.min(q.max, avg * mult);
        const bestDist = Math.min(...vals.map((v) => Math.abs(v - target)));
        for (const [pid, v] of Object.entries(picks)) {
          const dist = Math.abs(v - target);
          let pts = Math.round(Math.max(0, 900 - dist * 18));
          if (Math.abs(dist - bestDist) < 1e-6) { winners.add(pid); pts += 300; }
          scores[pid] = pts;
        }
        summary = `Room average: ${avg.toFixed(1)} → Target: ${target.toFixed(1)}`;
      } else if (q.type === "lowest_unique") {
        const counts = {};
        vals.forEach((v) => { counts[v] = (counts[v] || 0) + 1; });
        const uniques = Object.keys(counts).map(Number).filter((v) => counts[v] === 1).sort((a, b) => a - b);
        if (uniques.length) {
          const win = uniques[0];
          for (const [pid, v] of Object.entries(picks)) if (v === win) { winners.add(pid); scores[pid] = 1000; }
          summary = `Lowest unique number was ${win}!`;
        } else summary = "Total collision! Every number repeated — 0 pts!";
      } else if (q.type === "highest_unique") {
        const counts = {};
        vals.forEach((v) => { counts[v] = (counts[v] || 0) + 1; });
        const uniques = Object.keys(counts).map(Number).filter((v) => counts[v] === 1);
        const maxU = uniques.length ? Math.max(...uniques) : null;
        for (const [pid, v] of Object.entries(picks)) {
          if (counts[v] === 1) { scores[pid] = v * 100; if (v === maxU) winners.add(pid); }
        }
        summary = maxU !== null ? `Highest unique bid: ${maxU} (${maxU * 100} pts)` : "Everyone collided!";
      } else if (q.type === "greed_limit") {
        const avg = vals.reduce((a, b) => a + b, 0) / vals.length;
        if (avg <= 6) {
          const maxV = Math.max(...vals);
          for (const [pid, v] of Object.entries(picks)) { scores[pid] = v * 100; if (v === maxV) winners.add(pid); }
          summary = `Average was ${avg.toFixed(2)} (≤ 6.0) — the pot survived!`;
        } else summary = `BOOM! Average hit ${avg.toFixed(2)} (> 6.0) — greed broke the pot!`;
      } else if (q.type === "minority_choice") {
        const counts = {};
        vals.forEach((v) => { counts[v] = (counts[v] || 0) + 1; });
        const minC = Math.min(...Object.values(counts));
        const minVals = new Set(Object.keys(counts).map(Number).filter((v) => counts[v] === minC));
        if (minVals.size === Object.keys(counts).length && Object.keys(counts).length > 1) {
          summary = `Exact tie (${minC} each) — no minority winner!`;
        } else {
          for (const [pid, v] of Object.entries(picks)) if (minVals.has(v)) { winners.add(pid); scores[pid] = 1000; }
          summary = `Minority pick(s): ${[...minVals].sort().join(", ")}`;
        }
      }
      const rows = Object.entries(r.players).map(([pid, p]) => {
        const pts = scores[pid] || 0;
        p.score += pts;
        return {
          playerId: pid, name: p.name, avatar: p.avatar,
          pick: picks[pid] ?? null, isWinner: winners.has(pid),
          roundTotal: pts, totalScore: p.score,
        };
      });
      rows.sort((a, b) => (b.roundTotal - a.roundTotal) || ((b.pick || 0) - (a.pick || 0)));
      r.phase = "reveal";
      r.phaseEndsAt = null;
      r.roundResult = { mode: "mind_read", answerDisplay: summary, explanation: q.explanation, rows };
      r.history.push({ round: r.roundIndex + 1, prompt: q.title, answerDisplay: summary });
    }

    _resolvePollOracleReveal() {
      const r = this.room;
      const q = r.currentQuestion;
      const subs = r.submissions;
      const vals = Object.values(subs);
      const yesCount = vals.filter((s) => s.vote === "yes").length;
      const totalVotes = vals.length;
      const actualPct = totalVotes ? Math.round((100 * yesCount) / totalVotes) : 0;
      const bestDiff = vals.length ? Math.min(...vals.map((s) => Math.abs(s.predictedPct - actualPct))) : 999;

      const rows = Object.entries(r.players).map(([pid, p]) => {
        const sub = subs[pid];
        let acc = 0, bonus = 0, isWinner = false, voteLabel = "No vote", pred = null;
        if (sub) {
          pred = sub.predictedPct;
          const diff = Math.abs(pred - actualPct);
          acc = Math.round(Math.max(0, 1000 - diff * 14));
          if (diff === bestDiff) { bonus = 250; isWinner = true; }
          voteLabel = sub.vote === "yes" ? q.yesLabel : q.noLabel;
        }
        const total = acc + bonus;
        p.score += total;
        return {
          playerId: pid, name: p.name, avatar: p.avatar,
          voteLabel, predictedPct: pred, isWinner,
          accuracyPts: acc, closestBonus: bonus, roundTotal: total, totalScore: p.score,
        };
      });
      rows.sort((a, b) => (b.roundTotal - a.roundTotal) || (b.accuracyPts - a.accuracyPts));
      const summary = `${actualPct}% chose "${q.yesLabel}" (${yesCount}/${totalVotes})`;
      r.phase = "reveal";
      r.phaseEndsAt = null;
      r.roundResult = {
        mode: "poll_oracle",
        actualPct, yesCount, totalVotes,
        answerDisplay: summary,
        explanation: `${q.yesLabel}: ${yesCount} • ${q.noLabel}: ${totalVotes - yesCount}. How well do you know your friends?`,
        rows,
      };
      r.history.push({ round: r.roundIndex + 1, prompt: q.title, answerDisplay: summary });
    }

    _resolveBrainTrapsReveal() {
      const r = this.room;
      const q = r.currentQuestion;
      const endsAt = r.phaseEndsAt || Date.now() / 1000;
      const totalSec = Math.max(1, r.settings.guessSeconds);
      const correctText = q.options[q.correctIndex];
      const rows = Object.entries(r.players).map(([pid, p]) => {
        const sub = r.submissions[pid];
        let pickedText = "No answer", isWinner = false, pts = 0;
        if (sub) {
          pickedText = q.options[sub.choiceIndex];
          if (sub.choiceIndex === q.correctIndex) {
            isWinner = true;
            const remRatio = Math.max(0, Math.min(1, (endsAt - sub.submittedAt) / totalSec));
            pts = 800 + Math.round(200 * remRatio);
          }
        }
        p.score += pts;
        return {
          playerId: pid, name: p.name, avatar: p.avatar,
          pickedText, isWinner, roundTotal: pts, totalScore: p.score,
        };
      });
      rows.sort((a, b) => (b.roundTotal - a.roundTotal) || a.name.localeCompare(b.name));
      r.phase = "reveal";
      r.phaseEndsAt = null;
      r.roundResult = { mode: "brain_traps", answerDisplay: correctText, explanation: q.explanation, rows };
      r.history.push({ round: r.roundIndex + 1, prompt: q.title, answerDisplay: correctText });
    }

    serializeFor(viewerId) {
      const r = this.room;
      const q = r.currentQuestion;
      let publicQ = null;
      if (q) {
        publicQ = { ...q };
        delete publicQ.answer;
        delete publicQ.answerDisplay;
        delete publicQ.explanation;
        delete publicQ.correctIndex;
        if (r.phase !== "reveal" && r.phase !== "podium" && !r.usedHints.has(viewerId)) {
          delete publicQ.hint;
        }
      }
      const players = Object.values(r.players).map((p) => ({
        id: p.id, name: p.name, avatar: p.avatar, score: p.score,
        cluesLeft: p.cluesLeft, isHost: p.id === r.hostId, connected: p.connected,
        hasSubmitted: Boolean(r.submissions[p.id]), hasBet: Boolean(r.bets[p.id]),
      }));
      players.sort((a, b) => (b.score - a.score) || a.name.localeCompare(b.name));

      const anon = (r.phase === "betting" || r.phase === "reveal")
        ? r.anonymousGuesses.map((e, i) => ({
            id: e.id, label: `Guess #${i + 1}`, display: e.display, isYours: e.ownerId === viewerId,
          }))
        : [];

      return {
        code: r.code,
        phase: r.phase,
        hostId: r.hostId,
        you: {
          id: viewerId,
          isHost: viewerId === r.hostId,
          cluesLeft: r.players[viewerId]?.cluesLeft ?? 0,
          hasSubmitted: Boolean(r.submissions[viewerId]),
          hasBet: Boolean(r.bets[viewerId]),
          mySubmission: r.submissions[viewerId] || null,
          myBets: r.bets[viewerId] || [],
          usedHintThisRound: r.usedHints.has(viewerId),
        },
        settings: { ...r.settings },
        gameModes: GAME_MODES,
        categories: window.MindRoomData.CATEGORIES,
        players,
        roundIndex: r.roundIndex,
        totalRounds: r.deck.length || r.settings.totalRounds,
        currentQuestion: publicQ,
        phaseEndsAt: r.phaseEndsAt,
        serverNow: Date.now() / 1000,
        customQuestionsCount: r.customQuestions.length,
        anonymousGuesses: anon,
        roundResult: r.phase === "reveal" ? r.roundResult : null,
        history: r.history,
        mode: r.settings.gameMode,
      };
    }
  }

  window.MindRoomEngine = {
    AVATARS,
    GAME_MODES,
    parseHumanNumber,
    formatCompact,
    ServerlessGameEngine,
  };
})();
