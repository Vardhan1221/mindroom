"""Thread-safe multiplayer game engine for MindRoom (Guesstimates & Thinking Games)."""

from __future__ import annotations

import math
import queue
import random
import threading
import time
import uuid
from typing import Any

from questions import (
    BRAIN_TRAPS,
    CATEGORIES,
    FERMI_QUESTIONS,
    MIND_READ_ROUNDS,
    POLL_ORACLE_ROUNDS,
    format_human_number,
    parse_human_number,
)

ROOM_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
AVATARS = ["🧠", "🦊", "🦉", "🚀", "⚡", "🎯", "🐙", "🐉", "🌵", "🎩", "👾", "🦄"]

GAME_MODES = {
    "fermi_showdown": {
        "id": "fermi_showdown",
        "name": "Fermi Showdown",
        "icon": "🎯",
        "tagline": "Wild guesstimates + side-bets on who nailed it",
    },
    "range_sniper": {
        "id": "range_sniper",
        "name": "Range Sniper",
        "icon": "📐",
        "tagline": "Guess a Min–Max range; tighter hits score huge",
    },
    "mind_read": {
        "id": "mind_read",
        "name": "Mind-Read",
        "icon": "🃏",
        "tagline": "2/3 of Average, Lowest Unique & game-theory traps",
    },
    "poll_oracle": {
        "id": "poll_oracle",
        "name": "Poll Oracle",
        "icon": "🔮",
        "tagline": "Vote Yes/No on spicy dilemmas & predict the room %",
    },
    "brain_traps": {
        "id": "brain_traps",
        "name": "Brain Traps",
        "icon": "🧩",
        "tagline": "Cognitive illusions & paradoxes where gut instinct lies",
    },
}


def compute_log_error(guess: float, answer: float) -> float:
    """Order-of-magnitude distance between guess and answer."""
    if answer == 0:
        return abs(math.log10(abs(guess) + 1.0))
    if guess <= 0 and answer > 0:
        return 6.0
    if guess >= 0 and answer < 0:
        return 6.0
    return abs(math.log10(abs(guess) / abs(answer)))


def compute_fermi_accuracy_score(guess: float, answer: float) -> tuple[int, float]:
    """Return (0..1000 accuracy points, log10_error)."""
    log_err = compute_log_error(guess, answer)
    if log_err > 4.0:
        return 0, log_err
    score = round(1000.0 * math.exp(-1.15 * log_err))
    return max(0, min(1000, score)), log_err


def describe_accuracy(guess: float, answer: float) -> str:
    """Human-friendly label describing how close a guess was."""
    if answer == 0:
        return "Exact!" if guess == 0 else f"Off by {format_human_number(abs(guess))}"
    if guess <= 0 < answer:
        return "Wrong sign"
    ratio = guess / answer
    pct_diff = abs(guess - answer) / abs(answer)
    if pct_diff <= 0.02:
        return "Bullseye! (<2% off)"
    if pct_diff <= 0.10:
        return f"Spot on! ({pct_diff * 100:.0f}% off)"
    if pct_diff <= 0.25:
        return f"Very close ({pct_diff * 100:.0f}% off)"
    if pct_diff <= 0.50:
        return f"Close ({pct_diff * 100:.0f}% off)"
    if ratio > 1:
        return f"{ratio:.1f}x too high"
    inv = 1.0 / max(ratio, 1e-12)
    return f"{inv:.1f}x too low"


def compute_range_score(min_val: float, max_val: float, answer: float) -> tuple[bool, int]:
    """Return (hit, points) for Range Sniper mode."""
    if min_val > max_val:
        min_val, max_val = max_val, min_val
    if not (min_val <= answer <= max_val):
        return False, 0
    if min_val == max_val:
        return True, 1200
    # Measure range tightness on log scale (or relative span if crossing zero)
    if min_val > 0 and max_val > 0:
        log_width = math.log10(max_val / min_val)
    else:
        span = max_val - min_val
        scale = max(abs(answer), 1.0)
        log_width = math.log10(1.0 + span / scale)
    score = round(1000.0 * math.exp(-0.9 * log_width))
    return True, max(50, min(1000, score))


class RoomManager:
    """Manages active multiplayer rooms, round timers, and SSE subscriber queues."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._rooms: dict[str, dict[str, Any]] = {}
        self._subscribers: dict[str, dict[str, list[queue.Queue[str]]]] = {}

    def _generate_room_code(self) -> str:
        for _ in range(50):
            code = "".join(random.choice(ROOM_ALPHABET) for _ in range(4))
            if code not in self._rooms:
                return code
        return "".join(random.choice(ROOM_ALPHABET) for _ in range(6))

    def create_room(self, host_name: str, avatar: str = "🧠") -> tuple[dict[str, Any], dict[str, Any]]:
        clean_name = (host_name or "Host").strip()[:20] or "Host"
        clean_avatar = avatar if avatar in AVATARS else AVATARS[0]
        with self._lock:
            code = self._generate_room_code()
            player_id = uuid.uuid4().hex[:12]
            token = uuid.uuid4().hex
            host = {
                "id": player_id,
                "token": token,
                "name": clean_name,
                "avatar": clean_avatar,
                "score": 0,
                "cluesLeft": 2,
                "connected": True,
                "joinedAt": time.time(),
            }
            room: dict[str, Any] = {
                "code": code,
                "createdAt": time.time(),
                "updatedAt": time.time(),
                "hostId": player_id,
                "phase": "lobby",  # lobby | guessing | betting | reveal | podium
                "settings": {
                    "gameMode": "fermi_showdown",
                    "category": "all",
                    "totalRounds": 5,
                    "guessSeconds": 45,
                    "betSeconds": 20,
                    "bettingEnabled": True,
                },
                "players": {player_id: host},
                "customQuestions": [],
                "deck": [],
                "roundIndex": 0,
                "currentQuestion": None,
                "phaseEndsAt": None,
                "submissions": {},  # player_id -> payload
                "usedHints": set(),  # player_ids who spent a clue this round
                "anonymousGuesses": [],  # sorted list of {id, ownerId, value, display}
                "bets": {},  # player_id -> list[guess_entry_id] (max 2 chips)
                "roundResult": None,
                "history": [],
            }
            self._rooms[code] = room
            self._subscribers[code] = {}
            return self._serialize_room(room, player_id), {"playerId": player_id, "token": token}

    def join_room(
        self, code: str, name: str, avatar: str = "", token: str = ""
    ) -> tuple[dict[str, Any], dict[str, Any]]:
        code = (code or "").strip().upper()
        with self._lock:
            room = self._rooms.get(code)
            if not room:
                raise KeyError("Room not found. Check the 4-letter code!")

            # Reconnect existing player if token matches
            if token:
                for p in room["players"].values():
                    if p["token"] == token:
                        p["connected"] = True
                        if name.strip():
                            p["name"] = name.strip()[:20]
                        if avatar in AVATARS:
                            p["avatar"] = avatar
                        room["updatedAt"] = time.time()
                        self._broadcast_locked(code)
                        return self._serialize_room(room, p["id"]), {
                            "playerId": p["id"],
                            "token": p["token"],
                        }

            clean_name = (name or "").strip()[:20]
            if not clean_name:
                raise ValueError("Please enter a nickname to join.")

            if len(room["players"]) >= 16:
                raise ValueError("Room is full (max 16 players).")

            used_avatars = {p["avatar"] for p in room["players"].values()}
            if avatar in AVATARS:
                chosen_avatar = avatar
            else:
                avail = [a for a in AVATARS if a not in used_avatars]
                chosen_avatar = random.choice(avail or AVATARS)

            player_id = uuid.uuid4().hex[:12]
            new_token = uuid.uuid4().hex
            player = {
                "id": player_id,
                "token": new_token,
                "name": clean_name,
                "avatar": chosen_avatar,
                "score": 0,
                "cluesLeft": 2,
                "connected": True,
                "joinedAt": time.time(),
            }
            room["players"][player_id] = player
            room["updatedAt"] = time.time()
            self._broadcast_locked(code)
            return self._serialize_room(room, player_id), {
                "playerId": player_id,
                "token": new_token,
            }

    def get_room_state(self, code: str, player_id: str) -> dict[str, Any]:
        code = (code or "").strip().upper()
        with self._lock:
            room = self._rooms.get(code)
            if not room:
                raise KeyError("Room not found.")
            if player_id not in room["players"]:
                raise PermissionError("Player not in this room.")
            return self._serialize_room(room, player_id)

    def update_settings(self, code: str, player_id: str, patch: dict[str, Any]) -> dict[str, Any]:
        code = code.strip().upper()
        with self._lock:
            room = self._require_host(code, player_id)
            if room["phase"] != "lobby":
                raise ValueError("Settings can only be changed in the lobby.")
            settings = room["settings"]
            if patch.get("gameMode") in GAME_MODES:
                settings["gameMode"] = patch["gameMode"]
            if patch.get("category") in CATEGORIES:
                settings["category"] = patch["category"]
            if "totalRounds" in patch:
                rounds = int(patch["totalRounds"])
                settings["totalRounds"] = max(1, min(12, rounds))
            if "guessSeconds" in patch:
                gs = int(patch["guessSeconds"])
                settings["guessSeconds"] = max(15, min(180, gs))
            if "bettingEnabled" in patch:
                settings["bettingEnabled"] = bool(patch["bettingEnabled"])
            room["updatedAt"] = time.time()
            self._broadcast_locked(code)
            return self._serialize_room(room, player_id)

    def add_custom_question(self, code: str, player_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        code = code.strip().upper()
        with self._lock:
            room = self._require_player(code, player_id)
            prompt = str(payload.get("prompt", "")).strip()
            unit = str(payload.get("unit", "")).strip() or "count"
            answer_raw = payload.get("answer")
            answer = parse_human_number(answer_raw)
            if len(prompt) < 6:
                raise ValueError("Question prompt must be at least 6 characters.")
            if answer is None:
                raise ValueError("Answer must be a valid number (e.g., 5000, 1.5M, 2 crore).")
            hint = str(payload.get("hint", "")).strip() or "No hint provided for this custom question."
            explanation = str(payload.get("explanation", "")).strip() or (
                f"Submitted by {room['players'][player_id]['name']}!"
            )
            q = {
                "id": f"custom_{uuid.uuid4().hex[:8]}",
                "category": "custom",
                "prompt": prompt[:220],
                "unit": unit[:40],
                "answer": answer,
                "answerDisplay": f"{format_human_number(answer)} {unit}",
                "hint": hint[:200],
                "explanation": explanation[:240],
                "author": room["players"][player_id]["name"],
            }
            room["customQuestions"].append(q)
            room["updatedAt"] = time.time()
            self._broadcast_locked(code)
            return self._serialize_room(room, player_id)

    def start_game(self, code: str, player_id: str) -> dict[str, Any]:
        code = code.strip().upper()
        with self._lock:
            room = self._require_host(code, player_id)
            settings = room["settings"]
            mode = settings["gameMode"]

            # Reset scores & clues
            for p in room["players"].values():
                p["score"] = 0
                p["cluesLeft"] = 2

            room["history"] = []
            room["roundIndex"] = 0

            if mode == "mind_read":
                pool = list(MIND_READ_ROUNDS)
                random.shuffle(pool)
                total = min(settings["totalRounds"], len(pool))
                room["deck"] = pool[:total]
            elif mode == "poll_oracle":
                pool = list(POLL_ORACLE_ROUNDS)
                random.shuffle(pool)
                total = min(settings["totalRounds"], len(pool))
                room["deck"] = pool[:total]
            elif mode == "brain_traps":
                pool = list(BRAIN_TRAPS)
                random.shuffle(pool)
                total = min(settings["totalRounds"], len(pool))
                room["deck"] = pool[:total]
            else:
                cat = settings["category"]
                customs = list(room["customQuestions"])
                base_pool = [
                    q for q in FERMI_QUESTIONS if cat == "all" or q["category"] == cat
                ]
                random.shuffle(base_pool)
                random.shuffle(customs)
                # Put custom inside-joke questions first!
                combined = customs + base_pool
                total = min(settings["totalRounds"], len(combined))
                room["deck"] = combined[:total]

            if not room["deck"]:
                raise ValueError("No questions available for this selection.")

            self._begin_round_locked(room)
            self._broadcast_locked(code)
            return self._serialize_room(room, player_id)

    def return_to_lobby(self, code: str, player_id: str) -> dict[str, Any]:
        code = code.strip().upper()
        with self._lock:
            room = self._require_host(code, player_id)
            room["phase"] = "lobby"
            room["phaseEndsAt"] = None
            room["currentQuestion"] = None
            room["submissions"] = {}
            room["anonymousGuesses"] = []
            room["bets"] = {}
            room["roundResult"] = None
            room["updatedAt"] = time.time()
            self._broadcast_locked(code)
            return self._serialize_room(room, player_id)

    def use_hint(self, code: str, player_id: str) -> dict[str, Any]:
        code = code.strip().upper()
        with self._lock:
            room = self._require_player(code, player_id)
            if room["phase"] != "guessing":
                raise ValueError("Hints can only be used while guessing.")
            if room["settings"]["gameMode"] in ("mind_read", "poll_oracle", "brain_traps"):
                raise ValueError("No hints in this game mode.")
            player = room["players"][player_id]
            if player_id not in room["usedHints"]:
                if player["cluesLeft"] <= 0:
                    raise ValueError("No Clue Tokens left for this match!")
                player["cluesLeft"] -= 1
                room["usedHints"].add(player_id)
                room["updatedAt"] = time.time()
                self._broadcast_locked(code, target_player_id=player_id)
            return self._serialize_room(room, player_id)

    def submit_guess(self, code: str, player_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        code = code.strip().upper()
        with self._lock:
            room = self._require_player(code, player_id)
            if room["phase"] != "guessing":
                raise ValueError("Guessing phase has already ended.")

            mode = room["settings"]["gameMode"]
            if mode == "fermi_showdown":
                val = parse_human_number(payload.get("value"))
                if val is None:
                    raise ValueError("Enter a valid number (e.g. 25M, 1.5 lakh, 12000).")
                double_down = bool(payload.get("doubleDown", False))
                room["submissions"][player_id] = {
                    "value": val,
                    "doubleDown": double_down,
                    "submittedAt": time.time(),
                }
            elif mode == "range_sniper":
                min_v = parse_human_number(payload.get("minValue"))
                max_v = parse_human_number(payload.get("maxValue"))
                if min_v is None or max_v is None:
                    raise ValueError("Enter valid numbers for both Min and Max.")
                if min_v > max_v:
                    min_v, max_v = max_v, min_v
                room["submissions"][player_id] = {
                    "minValue": min_v,
                    "maxValue": max_v,
                    "submittedAt": time.time(),
                }
            elif mode == "mind_read":
                q = room["currentQuestion"]
                raw_val = payload.get("value")
                try:
                    num = int(round(float(raw_val)))
                except (TypeError, ValueError) as exc:
                    raise ValueError("Pick a valid whole number.") from exc
                if num < q["min"] or num > q["max"]:
                    raise ValueError(f"Number must be between {q['min']} and {q['max']}.")
                room["submissions"][player_id] = {
                    "value": num,
                    "submittedAt": time.time(),
                }
            elif mode == "poll_oracle":
                vote = str(payload.get("vote", "")).lower()
                if vote not in ("yes", "no"):
                    raise ValueError("Pick Yes or No first.")
                try:
                    pct = int(round(float(payload.get("predictedPct", 50))))
                except (TypeError, ValueError) as exc:
                    raise ValueError("Predict a percentage from 0 to 100.") from exc
                pct = max(0, min(100, pct))
                room["submissions"][player_id] = {
                    "vote": vote,
                    "predictedPct": pct,
                    "submittedAt": time.time(),
                }
            elif mode == "brain_traps":
                q = room["currentQuestion"]
                try:
                    idx = int(payload.get("choiceIndex"))
                except (TypeError, ValueError) as exc:
                    raise ValueError("Select one of the options.") from exc
                if idx < 0 or idx >= len(q["options"]):
                    raise ValueError("Invalid option selected.")
                room["submissions"][player_id] = {
                    "choiceIndex": idx,
                    "submittedAt": time.time(),
                }

            room["updatedAt"] = time.time()
            # If all connected players have submitted, advance immediately!
            active_ids = [pid for pid, p in room["players"].items() if p["connected"]]
            if active_ids and all(pid in room["submissions"] for pid in active_ids):
                self._finish_guessing_locked(room)
            self._broadcast_locked(code)
            return self._serialize_room(room, player_id)

    def submit_bet(self, code: str, player_id: str, guess_ids: list[str]) -> dict[str, Any]:
        code = code.strip().upper()
        with self._lock:
            room = self._require_player(code, player_id)
            if room["phase"] != "betting":
                raise ValueError("Betting phase is not active.")
            valid_ids = {g["id"] for g in room["anonymousGuesses"]}
            cleaned = [gid for gid in guess_ids if gid in valid_ids][:2]
            if not cleaned:
                raise ValueError("Select at least 1 guess to place your bet on.")
            room["bets"][player_id] = cleaned
            room["updatedAt"] = time.time()

            active_ids = [pid for pid, p in room["players"].items() if p["connected"]]
            if active_ids and all(pid in room["bets"] for pid in active_ids):
                self._resolve_fermi_reveal_locked(room)
            self._broadcast_locked(code)
            return self._serialize_room(room, player_id)

    def next_round(self, code: str, player_id: str) -> dict[str, Any]:
        code = code.strip().upper()
        with self._lock:
            room = self._require_host(code, player_id)
            if room["phase"] != "reveal":
                raise ValueError("Can only advance from reveal phase.")
            if room["roundIndex"] + 1 >= len(room["deck"]):
                room["phase"] = "podium"
                room["phaseEndsAt"] = None
            else:
                room["roundIndex"] += 1
                self._begin_round_locked(room)
            room["updatedAt"] = time.time()
            self._broadcast_locked(code)
            return self._serialize_room(room, player_id)

    def force_advance(self, code: str, player_id: str) -> dict[str, Any]:
        """Allow host to end guessing or betting early if someone is AFK."""
        code = code.strip().upper()
        with self._lock:
            room = self._require_host(code, player_id)
            if room["phase"] == "guessing":
                self._finish_guessing_locked(room)
            elif room["phase"] == "betting":
                self._resolve_fermi_reveal_locked(room)
            else:
                raise ValueError("Cannot skip this phase.")
            room["updatedAt"] = time.time()
            self._broadcast_locked(code)
            return self._serialize_room(room, player_id)

    def send_reaction(self, code: str, player_id: str, emoji: str) -> None:
        allowed = {"🤯", "😂", "🎯", "💀", "🔥", "👏", "🤔"}
        if emoji not in allowed:
            return
        code = code.strip().upper()
        with self._lock:
            room = self._require_player(code, player_id)
            player = room["players"][player_id]
            event = {
                "type": "reaction",
                "playerName": player["name"],
                "avatar": player["avatar"],
                "emoji": emoji,
                "ts": time.time(),
            }
            self._push_event_locked(code, "reaction", event)

    def subscribe(self, code: str, player_id: str) -> queue.Queue[str]:
        code = code.strip().upper()
        q: queue.Queue[str] = queue.Queue(maxsize=32)
        with self._lock:
            room = self._require_player(code, player_id)
            room["players"][player_id]["connected"] = True
            self._subscribers.setdefault(code, {}).setdefault(player_id, []).append(q)
        return q

    def unsubscribe(self, code: str, player_id: str, q: queue.Queue[str]) -> None:
        code = code.strip().upper()
        with self._lock:
            subs = self._subscribers.get(code, {}).get(player_id, [])
            if q in subs:
                subs.remove(q)

    def tick(self) -> None:
        """Advance rooms whose timers have expired and clean up old idle rooms."""
        now = time.time()
        with self._lock:
            expired_rooms = []
            for code, room in list(self._rooms.items()):
                # Expire idle rooms after 6 hours
                if now - room["updatedAt"] > 6 * 3600:
                    expired_rooms.append(code)
                    continue
                ends_at = room.get("phaseEndsAt")
                if ends_at and now >= ends_at:
                    if room["phase"] == "guessing":
                        self._finish_guessing_locked(room)
                        self._broadcast_locked(code)
                    elif room["phase"] == "betting":
                        self._resolve_fermi_reveal_locked(room)
                        self._broadcast_locked(code)
            for code in expired_rooms:
                self._rooms.pop(code, None)
                self._subscribers.pop(code, None)

    # ---- Internal helpers (must hold self._lock) ----

    def _require_player(self, code: str, player_id: str) -> dict[str, Any]:
        room = self._rooms.get(code)
        if not room:
            raise KeyError("Room not found.")
        if player_id not in room["players"]:
            raise PermissionError("You are not a member of this room.")
        return room

    def _require_host(self, code: str, player_id: str) -> dict[str, Any]:
        room = self._require_player(code, player_id)
        if room["hostId"] != player_id:
            raise PermissionError("Only the room host can do that.")
        return room

    def _begin_round_locked(self, room: dict[str, Any]) -> None:
        q = room["deck"][room["roundIndex"]]
        room["currentQuestion"] = q
        room["phase"] = "guessing"
        room["submissions"] = {}
        room["usedHints"] = set()
        room["anonymousGuesses"] = []
        room["bets"] = {}
        room["roundResult"] = None
        room["phaseEndsAt"] = time.time() + room["settings"]["guessSeconds"]
        room["updatedAt"] = time.time()

    def _finish_guessing_locked(self, room: dict[str, Any]) -> None:
        mode = room["settings"]["gameMode"]
        if mode == "fermi_showdown":
            entries = []
            for pid, sub in room["submissions"].items():
                entries.append(
                    {
                        "id": f"g_{uuid.uuid4().hex[:8]}",
                        "ownerId": pid,
                        "value": sub["value"],
                        "display": format_human_number(sub["value"]),
                        "doubleDown": sub.get("doubleDown", False),
                    }
                )
            entries.sort(key=lambda e: e["value"])
            room["anonymousGuesses"] = entries
            if room["settings"]["bettingEnabled"] and len(entries) >= 2:
                room["phase"] = "betting"
                room["bets"] = {}
                room["phaseEndsAt"] = time.time() + room["settings"]["betSeconds"]
            else:
                self._resolve_fermi_reveal_locked(room)
        elif mode == "range_sniper":
            self._resolve_range_reveal_locked(room)
        elif mode == "mind_read":
            self._resolve_mind_read_reveal_locked(room)
        elif mode == "poll_oracle":
            self._resolve_poll_oracle_reveal_locked(room)
        elif mode == "brain_traps":
            self._resolve_brain_traps_reveal_locked(room)

    def _resolve_fermi_reveal_locked(self, room: dict[str, Any]) -> None:
        q = room["currentQuestion"]
        answer = q["answer"]
        entries = room["anonymousGuesses"]

        # Rank guesses by log error
        scored_entries = []
        best_err = float("inf")
        for idx, entry in enumerate(entries):
            acc_pts, log_err = compute_fermi_accuracy_score(entry["value"], answer)
            best_err = min(best_err, log_err)
            scored_entries.append((entry, acc_pts, log_err, idx))

        winner_entry_ids = {
            e["id"] for e, _, log_err, _ in scored_entries if abs(log_err - best_err) < 1e-9
        }

        bet_counts: dict[str, int] = {}
        for chips in room["bets"].values():
            for gid in chips:
                bet_counts[gid] = bet_counts.get(gid, 0) + 1

        player_breakdowns: list[dict[str, Any]] = []
        entry_by_owner = {e["ownerId"]: e for e in entries}

        for pid, player in room["players"].items():
            guess_entry = entry_by_owner.get(pid)
            acc_pts = 0
            closest_bonus = 0
            double_delta = 0
            bet_pts = 0
            guess_display = None
            accuracy_label = "No guess"
            log_err = 99.0
            is_closest = False

            if guess_entry is not None:
                acc_pts, log_err = compute_fermi_accuracy_score(guess_entry["value"], answer)
                guess_display = guess_entry["display"]
                accuracy_label = describe_accuracy(guess_entry["value"], answer)
                is_closest = guess_entry["id"] in winner_entry_ids
                if is_closest:
                    closest_bonus = 250
                if guess_entry.get("doubleDown"):
                    if log_err <= 0.305 or is_closest:  # within ~2x or closest
                        double_delta = round(acc_pts * 0.5)
                    elif log_err > 0.70:  # worse than 5x off
                        double_delta = -150

            chips = room["bets"].get(pid, [])
            winning_chips = sum(1 for gid in chips if gid in winner_entry_ids)
            bet_pts = winning_chips * 200

            round_total = max(0, acc_pts + closest_bonus + double_delta + bet_pts)
            player["score"] += round_total
            player_breakdowns.append(
                {
                    "playerId": pid,
                    "name": player["name"],
                    "avatar": player["avatar"],
                    "guessValue": guess_entry["value"] if guess_entry else None,
                    "guessDisplay": guess_display,
                    "accuracyLabel": accuracy_label,
                    "logError": round(log_err, 3),
                    "isClosest": is_closest,
                    "doubleDown": guess_entry.get("doubleDown", False) if guess_entry else False,
                    "accuracyPts": acc_pts,
                    "closestBonus": closest_bonus,
                    "doubleDelta": double_delta,
                    "betPts": bet_pts,
                    "roundTotal": round_total,
                    "totalScore": player["score"],
                    "betsPlaced": len(chips),
                    "winningChips": winning_chips,
                    "backers": bet_counts.get(guess_entry["id"], 0) if guess_entry else 0,
                }
            )

        player_breakdowns.sort(key=lambda r: (-r["roundTotal"], r["logError"]))
        room["phase"] = "reveal"
        room["phaseEndsAt"] = None
        room["roundResult"] = {
            "mode": "fermi_showdown",
            "answer": answer,
            "answerDisplay": q["answerDisplay"],
            "explanation": q["explanation"],
            "rows": player_breakdowns,
        }
        room["history"].append(
            {
                "round": room["roundIndex"] + 1,
                "prompt": q["prompt"],
                "answerDisplay": q["answerDisplay"],
            }
        )

    def _resolve_range_reveal_locked(self, room: dict[str, Any]) -> None:
        q = room["currentQuestion"]
        answer = q["answer"]
        rows = []

        # Find tightest hit for bonus
        hits: list[tuple[str, int, float]] = []
        for pid, sub in room["submissions"].items():
            hit, pts = compute_range_score(sub["minValue"], sub["maxValue"], answer)
            if hit:
                span = sub["maxValue"] - sub["minValue"]
                hits.append((pid, pts, span))
        best_pts = max((pts for _, pts, _ in hits), default=-1)

        for pid, player in room["players"].items():
            sub = room["submissions"].get(pid)
            hit = False
            pts = 0
            bonus = 0
            range_display = "No range"
            if sub:
                hit, pts = compute_range_score(sub["minValue"], sub["maxValue"], answer)
                range_display = (
                    f"{format_human_number(sub['minValue'])} – {format_human_number(sub['maxValue'])}"
                )
                if hit and pts == best_pts and best_pts > 0:
                    bonus = 200
            total = pts + bonus
            player["score"] += total
            rows.append(
                {
                    "playerId": pid,
                    "name": player["name"],
                    "avatar": player["avatar"],
                    "rangeDisplay": range_display,
                    "hit": hit,
                    "accuracyPts": pts,
                    "closestBonus": bonus,
                    "roundTotal": total,
                    "totalScore": player["score"],
                }
            )

        rows.sort(key=lambda r: (-r["roundTotal"], -r["accuracyPts"]))
        room["phase"] = "reveal"
        room["phaseEndsAt"] = None
        room["roundResult"] = {
            "mode": "range_sniper",
            "answer": answer,
            "answerDisplay": q["answerDisplay"],
            "explanation": q["explanation"],
            "rows": rows,
        }
        room["history"].append(
            {
                "round": room["roundIndex"] + 1,
                "prompt": q["prompt"],
                "answerDisplay": q["answerDisplay"],
            }
        )

    def _resolve_mind_read_reveal_locked(self, room: dict[str, Any]) -> None:
        q = room["currentQuestion"]
        qtype = q["type"]
        picks = {pid: sub["value"] for pid, sub in room["submissions"].items()}
        values = list(picks.values())
        summary = ""
        winners: set[str] = set()
        scores_by_pid: dict[str, int] = {pid: 0 for pid in room["players"]}

        if not values:
            summary = "Nobody locked in a choice this round!"
        elif qtype in ("two_thirds", "target_multiplier"):
            avg = sum(values) / len(values)
            mult = (2.0 / 3.0) if qtype == "two_thirds" else q.get("multiplier", 1.5)
            target = min(q["max"], avg * mult)
            best_dist = min(abs(v - target) for v in values)
            winners = {pid for pid, v in picks.items() if abs(v - target) - best_dist < 1e-6}
            for pid, v in picks.items():
                dist = abs(v - target)
                pts = round(max(0.0, 900.0 - dist * 18.0))
                if pid in winners:
                    pts += 300
                scores_by_pid[pid] = pts
            summary = f"Room average: {avg:.1f} → Target: {target:.1f}"
        elif qtype == "lowest_unique":
            counts: dict[int, int] = {}
            for v in values:
                counts[v] = counts.get(v, 0) + 1
            uniques = sorted(v for v, c in counts.items() if c == 1)
            if uniques:
                win_num = uniques[0]
                winners = {pid for pid, v in picks.items() if v == win_num}
                for pid in winners:
                    scores_by_pid[pid] = 1000
                summary = f"Lowest unique number was {win_num}!"
            else:
                summary = "Total collision! Every number was picked more than once — 0 pts!"
        elif qtype == "highest_unique":
            counts = {}
            for v in values:
                counts[v] = counts.get(v, 0) + 1
            uniques = [v for v, c in counts.items() if c == 1]
            for pid, v in picks.items():
                if counts.get(v, 0) == 1:
                    scores_by_pid[pid] = v * 100
                    if v == max(uniques):
                        winners.add(pid)
            summary = (
                f"Highest unique bid: {max(uniques)} ({max(uniques) * 100} pts)"
                if uniques
                else "Everyone collided! Nobody scored!"
            )
        elif qtype == "greed_limit":
            avg = sum(values) / len(values)
            if avg <= 6.0:
                max_v = max(values)
                for pid, v in picks.items():
                    scores_by_pid[pid] = v * 100
                    if v == max_v:
                        winners.add(pid)
                summary = f"Average was {avg:.2f} (≤ 6.0) — the pot survived!"
            else:
                summary = f"BOOM! Average hit {avg:.2f} (> 6.0) — greed broke the pot! Everyone gets 0!"
        elif qtype == "minority_choice":
            counts = {}
            for v in values:
                counts[v] = counts.get(v, 0) + 1
            min_count = min(counts.values())
            minority_vals = {v for v, c in counts.items() if c == min_count}
            if len(minority_vals) == len(counts) and len(counts) > 1:
                summary = f"Exact tie ({min_count} each) — no minority winner!"
            else:
                winners = {pid for pid, v in picks.items() if v in minority_vals}
                for pid in winners:
                    scores_by_pid[pid] = 1000
                summary = f"Minority pick(s): {', '.join(str(x) for x in sorted(minority_vals))} ({min_count} vote{'s' if min_count != 1 else ''})"

        rows = []
        for pid, player in room["players"].items():
            pts = scores_by_pid.get(pid, 0)
            player["score"] += pts
            rows.append(
                {
                    "playerId": pid,
                    "name": player["name"],
                    "avatar": player["avatar"],
                    "pick": picks.get(pid),
                    "isWinner": pid in winners,
                    "roundTotal": pts,
                    "totalScore": player["score"],
                }
            )
        rows.sort(key=lambda r: (-r["roundTotal"], -(r["pick"] or 0)))

        room["phase"] = "reveal"
        room["phaseEndsAt"] = None
        room["roundResult"] = {
            "mode": "mind_read",
            "answerDisplay": summary,
            "explanation": q["explanation"],
            "rows": rows,
        }
        room["history"].append(
            {
                "round": room["roundIndex"] + 1,
                "prompt": q["title"],
                "answerDisplay": summary,
            }
        )

    def _resolve_poll_oracle_reveal_locked(self, room: dict[str, Any]) -> None:
        q = room["currentQuestion"]
        subs = room["submissions"]
        yes_count = sum(1 for s in subs.values() if s["vote"] == "yes")
        total_votes = len(subs)
        actual_pct = round((100.0 * yes_count / total_votes)) if total_votes else 0

        best_diff = min(
            (abs(s["predictedPct"] - actual_pct) for s in subs.values()),
            default=999,
        )

        rows = []
        for pid, player in room["players"].items():
            sub = subs.get(pid)
            acc_pts = 0
            bonus = 0
            is_winner = False
            vote_label = "No vote"
            pred = None
            if sub:
                pred = sub["predictedPct"]
                diff = abs(pred - actual_pct)
                acc_pts = round(max(0.0, 1000.0 - diff * 14.0))
                if diff == best_diff:
                    bonus = 250
                    is_winner = True
                vote_label = q["yesLabel"] if sub["vote"] == "yes" else q["noLabel"]
            pts = acc_pts + bonus
            player["score"] += pts
            rows.append(
                {
                    "playerId": pid,
                    "name": player["name"],
                    "avatar": player["avatar"],
                    "voteLabel": vote_label,
                    "predictedPct": pred,
                    "isWinner": is_winner,
                    "accuracyPts": acc_pts,
                    "closestBonus": bonus,
                    "roundTotal": pts,
                    "totalScore": player["score"],
                }
            )
        rows.sort(key=lambda r: (-r["roundTotal"], -r["accuracyPts"]))
        summary = f"{actual_pct}% chose \"{q['yesLabel']}\" ({yes_count}/{total_votes})"
        room["phase"] = "reveal"
        room["phaseEndsAt"] = None
        room["roundResult"] = {
            "mode": "poll_oracle",
            "actualPct": actual_pct,
            "yesCount": yes_count,
            "totalVotes": total_votes,
            "answerDisplay": summary,
            "explanation": f"{q['yesLabel']}: {yes_count} • {q['noLabel']}: {total_votes - yes_count}. How well do you know your friends?",
            "rows": rows,
        }
        room["history"].append(
            {
                "round": room["roundIndex"] + 1,
                "prompt": q["title"],
                "answerDisplay": summary,
            }
        )

    def _resolve_brain_traps_reveal_locked(self, room: dict[str, Any]) -> None:
        q = room["currentQuestion"]
        correct_idx = q["correctIndex"]
        correct_text = q["options"][correct_idx]
        ends_at = room.get("phaseEndsAt") or time.time()
        total_sec = max(1, room["settings"]["guessSeconds"])

        rows = []
        for pid, player in room["players"].items():
            sub = room["submissions"].get(pid)
            picked_text = "No answer"
            is_correct = False
            pts = 0
            if sub:
                cidx = sub["choiceIndex"]
                picked_text = q["options"][cidx]
                if cidx == correct_idx:
                    is_correct = True
                    rem_ratio = max(0.0, min(1.0, (ends_at - sub["submittedAt"]) / total_sec))
                    pts = 800 + round(200 * rem_ratio)
            player["score"] += pts
            rows.append(
                {
                    "playerId": pid,
                    "name": player["name"],
                    "avatar": player["avatar"],
                    "pickedText": picked_text,
                    "isWinner": is_correct,
                    "roundTotal": pts,
                    "totalScore": player["score"],
                }
            )
        rows.sort(key=lambda r: (-r["roundTotal"], r["name"].lower()))
        room["phase"] = "reveal"
        room["phaseEndsAt"] = None
        room["roundResult"] = {
            "mode": "brain_traps",
            "answerDisplay": correct_text,
            "explanation": q["explanation"],
            "rows": rows,
        }
        room["history"].append(
            {
                "round": room["roundIndex"] + 1,
                "prompt": q["title"],
                "answerDisplay": correct_text,
            }
        )

    def _serialize_room(self, room: dict[str, Any], viewer_id: str) -> dict[str, Any]:
        mode = room["settings"]["gameMode"]
        q = room["currentQuestion"]
        public_q = None
        if q:
            public_q = {
                k: v
                for k, v in q.items()
                if k not in ("answer", "answerDisplay", "explanation", "hint", "correctIndex")
            }
            if room["phase"] in ("reveal", "podium") or viewer_id in room["usedHints"]:
                if "hint" in q:
                    public_q["hint"] = q["hint"]

        players_list = []
        for pid, p in room["players"].items():
            players_list.append(
                {
                    "id": pid,
                    "name": p["name"],
                    "avatar": p["avatar"],
                    "score": p["score"],
                    "cluesLeft": p["cluesLeft"],
                    "isHost": pid == room["hostId"],
                    "connected": p["connected"],
                    "hasSubmitted": pid in room["submissions"],
                    "hasBet": pid in room["bets"],
                }
            )
        players_list.sort(key=lambda x: (-x["score"], x["name"].lower()))

        anon_list = []
        if room["phase"] in ("betting", "reveal"):
            for idx, entry in enumerate(room["anonymousGuesses"]):
                anon_list.append(
                    {
                        "id": entry["id"],
                        "label": f"Guess #{idx + 1}",
                        "display": entry["display"],
                        "isYours": entry["ownerId"] == viewer_id,
                    }
                )

        my_sub = room["submissions"].get(viewer_id)
        return {
            "code": room["code"],
            "phase": room["phase"],
            "hostId": room["hostId"],
            "you": {
                "id": viewer_id,
                "isHost": viewer_id == room["hostId"],
                "cluesLeft": room["players"][viewer_id]["cluesLeft"],
                "hasSubmitted": viewer_id in room["submissions"],
                "hasBet": viewer_id in room["bets"],
                "mySubmission": my_sub,
                "myBets": room["bets"].get(viewer_id, []),
                "usedHintThisRound": viewer_id in room["usedHints"],
            },
            "settings": dict(room["settings"]),
            "gameModes": GAME_MODES,
            "categories": CATEGORIES,
            "players": players_list,
            "roundIndex": room["roundIndex"],
            "totalRounds": len(room["deck"]) if room["deck"] else room["settings"]["totalRounds"],
            "currentQuestion": public_q,
            "phaseEndsAt": room["phaseEndsAt"],
            "serverNow": time.time(),
            "customQuestionsCount": len(room["customQuestions"]),
            "customQuestions": [
                {"id": cq["id"], "prompt": cq["prompt"], "unit": cq["unit"], "author": cq.get("author", "")}
                for cq in room["customQuestions"]
            ],
            "anonymousGuesses": anon_list,
            "roundResult": room["roundResult"] if room["phase"] == "reveal" else None,
            "history": room["history"],
            "mode": mode,
        }

    def _broadcast_locked(self, code: str, target_player_id: str | None = None) -> None:
        import json

        room = self._rooms.get(code)
        if not room:
            return
        subs = self._subscribers.get(code, {})
        for pid, queues in list(subs.items()):
            if target_player_id and pid != target_player_id:
                continue
            if pid not in room["players"]:
                continue
            payload = f"event: state\ndata: {json.dumps(self._serialize_room(room, pid))}\n\n"
            for q in list(queues):
                try:
                    q.put_nowait(payload)
                except queue.Full:
                    try:
                        q.get_nowait()
                        q.put_nowait(payload)
                    except queue.Empty:
                        pass

    def _push_event_locked(self, code: str, event_name: str, data: dict[str, Any]) -> None:
        import json

        payload = f"event: {event_name}\ndata: {json.dumps(data)}\n\n"
        for queues in self._subscribers.get(code, {}).values():
            for q in list(queues):
                try:
                    q.put_nowait(payload)
                except queue.Full:
                    pass
