(() => {
  const PEER_PREFIX = "mindroom-v1-";
  const ICE_SERVERS = [
    { urls: "stun:stun.l.google.com:19302" },
    { urls: "stun:stun1.l.google.com:19302" },
  ];

  class UnifiedTransport {
    constructor(onState, onReaction, onModeDetected) {
      this.onState = onState;
      this.onReaction = onReaction;
      this.onModeDetected = onModeDetected;
      this.mode = null; // 'server' | 'p2p'
      this.roomCode = null;
      this.playerId = null;
      this.token = null;

      // Server mode handles
      this.sse = null;

      // P2P mode handles
      this.peer = null;
      this.isHost = false;
      this.engine = null;
      this.hostTick = null;
      this.guestConns = new Map(); // playerId -> DataConnection
      this.connToPlayer = new Map(); // DataConnection -> playerId
      this.hostConn = null;
      this.pendingRpcs = new Map();
      this.rpcCounter = 1;
    }

    async detectMode() {
      if (this.mode) return this.mode;
      if (window.location.protocol === "file:") {
        this.mode = "p2p";
        this.onModeDetected(this.mode);
        return this.mode;
      }
      try {
        const ctrl = new AbortController();
        const timer = setTimeout(() => ctrl.abort(), 800);
        const res = await fetch("/api/health", { signal: ctrl.signal, cache: "no-store" });
        clearTimeout(timer);
        this.mode = res.ok ? "server" : "p2p";
      } catch {
        this.mode = "p2p";
      }
      this.onModeDetected(this.mode);
      return this.mode;
    }

    async _api(path, body = null) {
      const opts = body !== null
        ? { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) }
        : { method: "GET" };
      const res = await fetch(path, opts);
      const data = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(data.error || `Request failed (${res.status})`);
      return data;
    }

    async createRoom(name, avatar) {
      await this.detectMode();
      if (this.mode === "server") {
        const res = await this._api("/api/rooms", { name, avatar });
        this._bindSession(res.state.code, res.auth);
        this._connectSSE();
        this.onState(res.state);
        return res.state;
      }
      return this._createP2PRoom(name, avatar);
    }

    async joinRoom(code, name, avatar, token = "") {
      await this.detectMode();
      const cleanCode = code.trim().toUpperCase();
      if (this.mode === "server") {
        const res = await this._api(`/api/rooms/${cleanCode}/join`, { name, avatar, token });
        this._bindSession(res.state.code, res.auth);
        this._connectSSE();
        this.onState(res.state);
        return res.state;
      }
      return this._joinP2PRoom(cleanCode, name, avatar, token);
    }

    async action(actionName, payload = {}) {
      if (this.mode === "server") {
        const res = await this._api(`/api/rooms/${this.roomCode}/${actionName}`, {
          playerId: this.playerId,
          ...payload,
        });
        if (res.state) this.onState(res.state);
        return res;
      }
      if (this.isHost) {
        return this._executeHostAction(this.playerId, actionName, payload);
      }
      return this._sendGuestRpc(actionName, payload);
    }

    _bindSession(code, auth) {
      this.roomCode = code;
      this.playerId = auth.playerId;
      this.token = auth.token;
      localStorage.setItem(`mindroom_auth_${code}`, JSON.stringify(auth));
      const url = new URL(window.location.href);
      url.searchParams.set("room", code);
      window.history.replaceState({}, "", url.toString());
    }

    _connectSSE() {
      if (this.sse) this.sse.close();
      const url = `/api/events?room=${encodeURIComponent(this.roomCode)}&playerId=${encodeURIComponent(this.playerId)}`;
      const es = new EventSource(url);
      es.addEventListener("state", (ev) => this.onState(JSON.parse(ev.data)));
      es.addEventListener("reaction", (ev) => this.onReaction(JSON.parse(ev.data)));
      this.sse = es;
    }

    // ---- PeerJS P2P Implementation (Serverless GitHub Pages) ----

    _ensurePeerLib() {
      if (typeof window.Peer !== "function") {
        throw new Error("PeerJS library failed to load. Check internet connection.");
      }
    }

    _teardownP2P() {
      if (this.hostTick) clearInterval(this.hostTick);
      this.hostTick = null;
      this.guestConns.clear();
      this.connToPlayer.clear();
      this.pendingRpcs.clear();
      if (this.hostConn) {
        try { this.hostConn.close(); } catch {}
        this.hostConn = null;
      }
      if (this.peer) {
        try { this.peer.destroy(); } catch {}
        this.peer = null;
      }
    }

    _createP2PRoom(name, avatar, attempt = 0) {
      this._ensurePeerLib();
      this._teardownP2P();
      const { ServerlessGameEngine } = window.MindRoomEngine;
      const engine = new ServerlessGameEngine(name, avatar);
      const code = engine.room.code;

      return new Promise((resolve, reject) => {
        const peer = new window.Peer(PEER_PREFIX + code, {
          config: { iceServers: ICE_SERVERS },
        });
        let settled = false;
        const timeout = setTimeout(() => {
          if (!settled) {
            settled = true;
            try { peer.destroy(); } catch {}
            reject(new Error("Could not connect to free P2P room directory. Try again."));
          }
        }, 12000);

        peer.on("open", () => {
          if (settled) return;
          settled = true;
          clearTimeout(timeout);
          this.peer = peer;
          this.isHost = true;
          this.engine = engine;
          this._bindSession(code, engine.hostAuth);
          this._startHostLoops();
          const initial = engine.serializeFor(engine.hostAuth.playerId);
          this.onState(initial);
          resolve(initial);
        });

        peer.on("connection", (conn) => this._handleIncomingGuest(conn));

        peer.on("error", (err) => {
          if (!settled) {
            settled = true;
            clearTimeout(timeout);
            try { peer.destroy(); } catch {}
            if (err.type === "unavailable-id" && attempt < 4) {
              this._createP2PRoom(name, avatar, attempt + 1).then(resolve, reject);
              return;
            }
            reject(new Error(err.message || "P2P room creation failed."));
          }
        });
      });
    }

    _startHostLoops() {
      this.hostTick = setInterval(() => {
        if (this.engine && this.engine.tick()) {
          this._broadcastP2PState();
        }
      }, 500);
    }

    _handleIncomingGuest(conn) {
      conn.on("data", (msg) => {
        if (!msg || typeof msg !== "object") return;
        if (msg.kind === "join") {
          try {
            const auth = this.engine.joinPlayer(msg.name, msg.avatar, msg.token || "");
            this.guestConns.set(auth.playerId, conn);
            this.connToPlayer.set(conn, auth.playerId);
            conn.send({
              kind: "join_ok",
              reqId: msg.reqId,
              auth,
              state: this.engine.serializeFor(auth.playerId),
            });
            this._broadcastP2PState();
          } catch (err) {
            conn.send({ kind: "join_err", reqId: msg.reqId, error: err.message });
          }
          return;
        }
        if (msg.kind === "rpc") {
          const pid = this.connToPlayer.get(conn);
          try {
            const res = this._executeHostAction(pid, msg.action, msg.payload || {});
            conn.send({ kind: "rpc_ok", reqId: msg.reqId, res });
          } catch (err) {
            conn.send({ kind: "rpc_err", reqId: msg.reqId, error: err.message });
          }
        }
      });

      const handleDisconnect = () => {
        const pid = this.connToPlayer.get(conn);
        if (pid && this.guestConns.get(pid) === conn) {
          this.guestConns.delete(pid);
          this.connToPlayer.delete(conn);
          this.engine.setConnected(pid, false);
          this._broadcastP2PState();
        }
      };
      conn.on("close", handleDisconnect);
      conn.on("error", handleDisconnect);
    }

    _executeHostAction(playerId, actionName, payload) {
      const eng = this.engine;
      if (actionName === "settings") eng.updateSettings(playerId, payload);
      else if (actionName === "custom-question") eng.addCustomQuestion(playerId, payload);
      else if (actionName === "start") eng.startGame(playerId);
      else if (actionName === "lobby") eng.returnToLobby(playerId);
      else if (actionName === "hint") eng.useHint(playerId);
      else if (actionName === "guess") eng.submitGuess(playerId, payload);
      else if (actionName === "bet") eng.submitBet(playerId, payload.guessIds || []);
      else if (actionName === "next") eng.nextRound(playerId);
      else if (actionName === "advance") eng.forceAdvance(playerId);
      else if (actionName === "react") {
        const p = eng.room.players[playerId];
        if (p) {
          const evt = { emoji: payload.emoji, playerName: p.name, avatar: p.avatar };
          this.onReaction(evt);
          for (const c of this.guestConns.values()) {
            if (c.open) c.send({ kind: "reaction", data: evt });
          }
        }
        return { ok: true };
      } else {
        throw new Error(`Unknown action: ${actionName}`);
      }
      this._broadcastP2PState();
      return { state: eng.serializeFor(playerId) };
    }

    _broadcastP2PState() {
      if (!this.engine) return;
      this.onState(this.engine.serializeFor(this.playerId));
      for (const [pid, conn] of this.guestConns.entries()) {
        if (conn.open) {
          conn.send({ kind: "state", state: this.engine.serializeFor(pid) });
        }
      }
    }

    _joinP2PRoom(code, name, avatar, token = "") {
      this._ensurePeerLib();
      this._teardownP2P();
      return new Promise((resolve, reject) => {
        const peer = new window.Peer(undefined, { config: { iceServers: ICE_SERVERS } });
        let settled = false;
        const timeout = setTimeout(() => {
          if (!settled) {
            settled = true;
            try { peer.destroy(); } catch {}
            reject(new Error(`Could not find room "${code}". Make sure the host's tab is open!`));
          }
        }, 12000);

        peer.on("open", () => {
          const conn = peer.connect(PEER_PREFIX + code, { reliable: true });
          conn.on("open", () => {
            const reqId = this.rpcCounter++;
            this.hostConn = conn;
            this.peer = peer;
            this.isHost = false;
            conn.send({ kind: "join", reqId, name, avatar, token });
          });

          conn.on("data", (msg) => {
            if (!msg || typeof msg !== "object") return;
            if (msg.kind === "join_ok") {
              if (!settled) {
                settled = true;
                clearTimeout(timeout);
                this._bindSession(code, msg.auth);
                this.onState(msg.state);
                resolve(msg.state);
              }
              return;
            }
            if (msg.kind === "join_err") {
              if (!settled) {
                settled = true;
                clearTimeout(timeout);
                try { peer.destroy(); } catch {}
                reject(new Error(msg.error || "Failed to join room."));
              }
              return;
            }
            if (msg.kind === "state") {
              this.onState(msg.state);
              return;
            }
            if (msg.kind === "reaction") {
              this.onReaction(msg.data);
              return;
            }
            if (msg.kind === "rpc_ok" || msg.kind === "rpc_err") {
              const p = this.pendingRpcs.get(msg.reqId);
              if (p) {
                this.pendingRpcs.delete(msg.reqId);
                clearTimeout(p.t);
                if (msg.kind === "rpc_ok") p.resolve(msg.res);
                else p.reject(new Error(msg.error || "Action failed"));
              }
            }
          });

          conn.on("error", () => {
            if (!settled) {
              settled = true;
              clearTimeout(timeout);
              reject(new Error("Connection to host dropped."));
            }
          });
        });

        peer.on("error", (err) => {
          if (!settled) {
            settled = true;
            clearTimeout(timeout);
            try { peer.destroy(); } catch {}
            reject(new Error(err.message || `Could not reach room "${code}".`));
          }
        });
      });
    }

    _sendGuestRpc(actionName, payload) {
      if (!this.hostConn || !this.hostConn.open) {
        return Promise.reject(new Error("Disconnected from host."));
      }
      const reqId = this.rpcCounter++;
      return new Promise((resolve, reject) => {
        const t = setTimeout(() => {
          this.pendingRpcs.delete(reqId);
          reject(new Error("Host did not respond in time."));
        }, 8000);
        this.pendingRpcs.set(reqId, { resolve, reject, t });
        this.hostConn.send({ kind: "rpc", reqId, action: actionName, payload });
      });
    }
  }

  window.MindRoomTransport = UnifiedTransport;
})();
