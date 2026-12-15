"""Unit and live HTTP integration tests for MindRoom."""

from __future__ import annotations

import json
import sys
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from game_engine import RoomManager, compute_fermi_accuracy_score, compute_range_score
from questions import format_human_number, parse_human_number
from server import MindRoomHTTPServer, start_ticker


class TestParsingAndScoring(unittest.TestCase):
    def test_parse_human_number_formats(self) -> None:
        self.assertEqual(parse_human_number("65M"), 65_000_000)
        self.assertEqual(parse_human_number("1.5 crore"), 15_000_000)
        self.assertEqual(parse_human_number("2.5 lakh"), 250_000)
        self.assertEqual(parse_human_number("400k"), 400_000)
        self.assertEqual(parse_human_number("1,250,000"), 1_250_000)
        self.assertEqual(parse_human_number("3.2b"), 3_200_000_000)
        self.assertIsNone(parse_human_number("not-a-number"))
        self.assertIsNone(parse_human_number(""))

    def test_format_human_number(self) -> None:
        self.assertEqual(format_human_number(65_000_000), "65M")
        self.assertEqual(format_human_number(2_250_000_000), "2.25B")
        self.assertEqual(format_human_number(500), "500")

    def test_fermi_accuracy_monotonic(self) -> None:
        exact, _ = compute_fermi_accuracy_score(65_000_000, 65_000_000)
        close, _ = compute_fermi_accuracy_score(50_000_000, 65_000_000)
        far, _ = compute_fermi_accuracy_score(5_000_000, 65_000_000)
        self.assertEqual(exact, 1000)
        self.assertGreater(exact, close)
        self.assertGreater(close, far)

    def test_range_sniper_scoring(self) -> None:
        hit_tight, pts_tight = compute_range_score(50_000_000, 80_000_000, 65_000_000)
        hit_wide, pts_wide = compute_range_score(1_000_000, 1_000_000_000, 65_000_000)
        miss, pts_miss = compute_range_score(1_000, 50_000, 65_000_000)
        self.assertTrue(hit_tight)
        self.assertTrue(hit_wide)
        self.assertFalse(miss)
        self.assertGreater(pts_tight, pts_wide)
        self.assertEqual(pts_miss, 0)


class TestMultiplayerHTTPFlow(unittest.TestCase):
    def setUp(self) -> None:
        self.manager = RoomManager()
        self.stop_event = threading.Event()
        self.server = MindRoomHTTPServer(("127.0.0.1", 0), manager=self.manager)
        self.port = self.server.server_address[1]
        self.ticker = start_ticker(self.manager, self.stop_event)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self) -> None:
        self.stop_event.set()
        self.server.shutdown()
        self.server.server_close()

    def _req(self, method: str, path: str, body: dict | None = None) -> tuple[int, dict]:
        url = f"http://127.0.0.1:{self.port}{path}"
        data = json.dumps(body).encode("utf-8") if body is not None else None
        headers = {"Content-Type": "application/json"} if body is not None else {}
        req = urllib.request.Request(url, data=data, headers=headers, method=method)
        try:
            with urllib.request.urlopen(req, timeout=5) as resp:
                return resp.status, json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as err:
            return err.code, json.loads(err.read().decode("utf-8"))

    def test_fermi_showdown_full_multiplayer_round(self) -> None:
        # 1. Host creates room
        status, res = self._req("POST", "/api/rooms", {"name": "Arjun", "avatar": "🧠"})
        self.assertEqual(status, 201)
        code = res["state"]["code"]
        host_id = res["auth"]["playerId"]

        # 2. Friend joins room
        status, res2 = self._req("POST", f"/api/rooms/{code}/join", {"name": "Maya", "avatar": "🦊"})
        self.assertEqual(status, 200)
        friend_id = res2["auth"]["playerId"]

        # 3. Add a custom inside-joke question (placed first in deck)
        status, _ = self._req(
            "POST",
            f"/api/rooms/{code}/custom-question",
            {
                "playerId": friend_id,
                "prompt": "How many shoes are made worldwide every day?",
                "answer": "65M",
                "unit": "pairs / day",
                "hint": "About 24B a year",
            },
        )
        self.assertEqual(status, 200)

        # 4. Host configures 1 round and starts game
        self._req("POST", f"/api/rooms/{code}/settings", {"playerId": host_id, "totalRounds": 1})
        status, started = self._req("POST", f"/api/rooms/{code}/start", {"playerId": host_id})
        self.assertEqual(status, 200)
        self.assertEqual(started["state"]["phase"], "guessing")
        self.assertNotIn("answer", started["state"]["currentQuestion"])

        # 5. Host uses a clue token
        status, hinted = self._req("POST", f"/api/rooms/{code}/hint", {"playerId": host_id})
        self.assertEqual(status, 200)
        self.assertEqual(hinted["state"]["you"]["cluesLeft"], 1)
        self.assertIn("hint", hinted["state"]["currentQuestion"])

        # 6. Both submit guesses -> auto-advances to betting
        self._req(
            "POST",
            f"/api/rooms/{code}/guess",
            {"playerId": host_id, "value": "60M", "doubleDown": True},
        )
        status, after_both = self._req(
            "POST",
            f"/api/rooms/{code}/guess",
            {"playerId": friend_id, "value": "5M", "doubleDown": False},
        )
        self.assertEqual(status, 200)
        self.assertEqual(after_both["state"]["phase"], "betting")
        anon = after_both["state"]["anonymousGuesses"]
        self.assertEqual(len(anon), 2)
        # Sorted ascending: 5M then 60M
        self.assertEqual(anon[0]["display"], "5M")
        self.assertEqual(anon[1]["display"], "60M")

        # 7. Both bet 2 chips on 60M -> auto-advances to reveal
        winning_guess_id = anon[1]["id"]
        self._req("POST", f"/api/rooms/{code}/bet", {"playerId": host_id, "guessIds": [winning_guess_id, winning_guess_id]})
        status, revealed = self._req(
            "POST",
            f"/api/rooms/{code}/bet",
            {"playerId": friend_id, "guessIds": [winning_guess_id, winning_guess_id]},
        )
        self.assertEqual(status, 200)
        self.assertEqual(revealed["state"]["phase"], "reveal")
        rows = {r["playerId"]: r for r in revealed["state"]["roundResult"]["rows"]}
        self.assertTrue(rows[host_id]["isClosest"])
        self.assertEqual(rows[host_id]["betPts"], 400)
        self.assertEqual(rows[friend_id]["betPts"], 400)
        self.assertGreater(rows[host_id]["roundTotal"], rows[friend_id]["roundTotal"])

        # 8. Advance to podium
        status, podium = self._req("POST", f"/api/rooms/{code}/next", {"playerId": host_id})
        self.assertEqual(status, 200)
        self.assertEqual(podium["state"]["phase"], "podium")

    def test_mind_read_and_sse_stream(self) -> None:
        _, r1 = self._req("POST", "/api/rooms", {"name": "P1"})
        code = r1["state"]["code"]
        p1 = r1["auth"]["playerId"]
        _, r2 = self._req("POST", f"/api/rooms/{code}/join", {"name": "P2"})
        p2 = r2["auth"]["playerId"]

        # Verify SSE emits initial state event
        with urllib.request.urlopen(
            f"http://127.0.0.1:{self.port}/api/events?room={code}&playerId={p1}",
            timeout=5,
        ) as stream:
            line1 = stream.readline().decode("utf-8").strip()
            line2 = stream.readline().decode("utf-8").strip()
            self.assertEqual(line1, "event: state")
            self.assertTrue(line2.startswith("data: "))

        self._req(
            "POST",
            f"/api/rooms/{code}/settings",
            {"playerId": p1, "gameMode": "mind_read", "totalRounds": 1},
        )
        _, started = self._req("POST", f"/api/rooms/{code}/start", {"playerId": p1})
        self.assertEqual(started["state"]["mode"], "mind_read")

        q = started["state"]["currentQuestion"]
        self._req("POST", f"/api/rooms/{code}/guess", {"playerId": p1, "value": q["min"]})
        _, res = self._req("POST", f"/api/rooms/{code}/guess", {"playerId": p2, "value": q["max"]})
        self.assertEqual(res["state"]["phase"], "reveal")

    def test_range_sniper_mode(self) -> None:
        _, r1 = self._req("POST", "/api/rooms", {"name": "Host"})
        code = r1["state"]["code"]
        p1 = r1["auth"]["playerId"]
        self._req("POST", f"/api/rooms/{code}/settings", {"playerId": p1, "gameMode": "range_sniper", "totalRounds": 1})
        self._req("POST", f"/api/rooms/{code}/start", {"playerId": p1})
        _, res = self._req(
            "POST",
            f"/api/rooms/{code}/guess",
            {"playerId": p1, "minValue": "1", "maxValue": "100T"},
        )
        self.assertEqual(res["state"]["phase"], "reveal")
        self.assertTrue(res["state"]["roundResult"]["rows"][0]["hit"])

    def test_poll_oracle_and_brain_traps(self) -> None:
        # Verify root static HTML is served
        with urllib.request.urlopen(f"http://127.0.0.1:{self.port}/", timeout=5) as resp:
            html = resp.read().decode("utf-8")
            self.assertIn("MindRoom", html)

        _, r1 = self._req("POST", "/api/rooms", {"name": "A"})
        code = r1["state"]["code"]
        p1 = r1["auth"]["playerId"]
        _, r2 = self._req("POST", f"/api/rooms/{code}/join", {"name": "B"})
        p2 = r2["auth"]["playerId"]

        # Poll Oracle round
        self._req("POST", f"/api/rooms/{code}/settings", {"playerId": p1, "gameMode": "poll_oracle", "totalRounds": 1})
        self._req("POST", f"/api/rooms/{code}/start", {"playerId": p1})
        self._req("POST", f"/api/rooms/{code}/guess", {"playerId": p1, "vote": "yes", "predictedPct": 50})
        _, res = self._req("POST", f"/api/rooms/{code}/guess", {"playerId": p2, "vote": "no", "predictedPct": 100})
        self.assertEqual(res["state"]["phase"], "reveal")
        self.assertEqual(res["state"]["roundResult"]["actualPct"], 50)
        rows = {r["playerId"]: r for r in res["state"]["roundResult"]["rows"]}
        self.assertTrue(rows[p1]["isWinner"])
        self.assertEqual(rows[p1]["roundTotal"], 1250)

        # Brain Traps round (ensure answer is hidden before reveal)
        self._req("POST", f"/api/rooms/{code}/lobby", {"playerId": p1})
        self._req("POST", f"/api/rooms/{code}/settings", {"playerId": p1, "gameMode": "brain_traps", "totalRounds": 1})
        _, started = self._req("POST", f"/api/rooms/{code}/start", {"playerId": p1})
        self.assertNotIn("correctIndex", started["state"]["currentQuestion"])
        self._req("POST", f"/api/rooms/{code}/guess", {"playerId": p1, "choiceIndex": 0})
        _, trapped = self._req("POST", f"/api/rooms/{code}/guess", {"playerId": p2, "choiceIndex": 1})
        self.assertEqual(trapped["state"]["phase"], "reveal")
        self.assertIn("answerDisplay", trapped["state"]["roundResult"])


if __name__ == "__main__":
    unittest.main()
