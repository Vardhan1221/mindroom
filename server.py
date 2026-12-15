"""Zero-dependency HTTP + Server-Sent Events (SSE) multiplayer server for MindRoom."""

from __future__ import annotations

import json
import mimetypes
import os
import queue
import socket
import threading
import time
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse

from game_engine import AVATARS, GAME_MODES, RoomManager
from questions import CATEGORIES

ROOT_DIR = Path(__file__).resolve().parent
ALLOWED_STATIC_FILES = {"index.html", "styles.css"}
ALLOWED_STATIC_PREFIXES = ("js/",)


class MindRoomHTTPServer(ThreadingHTTPServer):
    """ThreadingHTTPServer carrying a shared RoomManager instance."""

    daemon_threads = True
    allow_reuse_address = True

    def __init__(self, server_address: tuple[str, int], manager: RoomManager | None = None) -> None:
        self.manager = manager or RoomManager()
        super().__init__(server_address, MindRoomHandler)

    def handle_error(self, request: Any, client_address: Any) -> None:
        import sys

        _, exc, _ = sys.exc_info()
        if isinstance(exc, (BrokenPipeError, ConnectionResetError, ConnectionAbortedError)):
            return
        super().handle_error(request, client_address)


class MindRoomHandler(BaseHTTPRequestHandler):
    """Handles static assets, REST game actions, and SSE live updates."""

    protocol_version = "HTTP/1.1"

    def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
        # Keep console output clean unless debugging
        if os.environ.get("MINDROOM_DEBUG"):
            super().log_message(format, *args)

    def _send_json(self, status: int, payload: dict[str, Any]) -> None:
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _read_json_body(self) -> dict[str, Any]:
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            length = 0
        if length <= 0 or length > 256_000:
            return {}
        raw = self.rfile.read(length)
        if not raw:
            return {}
        data = json.loads(raw.decode("utf-8"))
        return data if isinstance(data, dict) else {}

    def _serve_static(self, rel_path: str) -> None:
        clean = rel_path.lstrip("/") or "index.html"
        if clean not in ALLOWED_STATIC_FILES and not clean.startswith(ALLOWED_STATIC_PREFIXES):
            clean = "index.html"
        target = (ROOT_DIR / clean).resolve()
        if not str(target).startswith(str(ROOT_DIR.resolve())) or not target.is_file():
            target = ROOT_DIR / "index.html"
        if not target.is_file():
            self.send_error(HTTPStatus.NOT_FOUND, "Static file not found")
            return
        mime, _ = mimetypes.guess_type(str(target))
        data = target.read_bytes()
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", f"{mime or 'application/octet-stream'}; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self) -> None:  # noqa: N802
        parsed = urlparse(self.path)
        path = parsed.path
        qs = parse_qs(parsed.query)
        manager: RoomManager = self.server.manager  # type: ignore[attr-defined]

        if path == "/api/health":
            self._send_json(200, {"ok": True, "avatars": AVATARS, "modes": GAME_MODES, "categories": CATEGORIES})
            return

        if path == "/api/events":
            code = (qs.get("room", [""])[0] or "").strip().upper()
            player_id = (qs.get("playerId", [""])[0] or "").strip()
            try:
                q = manager.subscribe(code, player_id)
                initial = manager.get_room_state(code, player_id)
            except (KeyError, PermissionError) as exc:
                self._send_json(404, {"error": str(exc)})
                return

            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", "text/event-stream; charset=utf-8")
            self.send_header("Cache-Control", "no-cache")
            self.send_header("Connection", "keep-alive")
            self.send_header("X-Accel-Buffering", "no")
            self.end_headers()

            try:
                init_msg = f"event: state\ndata: {json.dumps(initial)}\n\n".encode("utf-8")
                self.wfile.write(init_msg)
                self.wfile.flush()
                while True:
                    try:
                        msg = q.get(timeout=15)
                        self.wfile.write(msg.encode("utf-8"))
                        self.wfile.flush()
                    except queue.Empty:
                        # Keepalive comment so proxies & Cloudflare tunnels keep SSE open
                        self.wfile.write(b": ping\n\n")
                        self.wfile.flush()
            except (BrokenPipeError, ConnectionResetError, OSError):
                pass
            finally:
                manager.unsubscribe(code, player_id, q)
            return

        if path.startswith("/api/rooms/") and path.count("/") == 3:
            code = path.split("/")[3]
            player_id = (qs.get("playerId", [""])[0] or "").strip()
            try:
                state = manager.get_room_state(code, player_id)
                self._send_json(200, {"state": state})
            except KeyError as exc:
                self._send_json(404, {"error": str(exc)})
            except PermissionError as exc:
                self._send_json(403, {"error": str(exc)})
            return

        self._serve_static(path)

    def do_POST(self) -> None:  # noqa: N802
        parsed = urlparse(self.path)
        parts = [p for p in parsed.path.split("/") if p]
        manager: RoomManager = self.server.manager  # type: ignore[attr-defined]

        try:
            body = self._read_json_body()
        except json.JSONDecodeError:
            self._send_json(400, {"error": "Invalid JSON body."})
            return

        try:
            if parts == ["api", "rooms"]:
                state, auth = manager.create_room(
                    host_name=str(body.get("name", "")),
                    avatar=str(body.get("avatar", "")),
                )
                self._send_json(201, {"state": state, "auth": auth})
                return

            if len(parts) == 4 and parts[0] == "api" and parts[1] == "rooms":
                code = parts[2]
                action = parts[3]
                player_id = str(body.get("playerId", "")).strip()

                if action == "join":
                    state, auth = manager.join_room(
                        code=code,
                        name=str(body.get("name", "")),
                        avatar=str(body.get("avatar", "")),
                        token=str(body.get("token", "")),
                    )
                    self._send_json(200, {"state": state, "auth": auth})
                    return
                if action == "settings":
                    state = manager.update_settings(code, player_id, body)
                    self._send_json(200, {"state": state})
                    return
                if action == "custom-question":
                    state = manager.add_custom_question(code, player_id, body)
                    self._send_json(200, {"state": state})
                    return
                if action == "start":
                    state = manager.start_game(code, player_id)
                    self._send_json(200, {"state": state})
                    return
                if action == "lobby":
                    state = manager.return_to_lobby(code, player_id)
                    self._send_json(200, {"state": state})
                    return
                if action == "hint":
                    state = manager.use_hint(code, player_id)
                    self._send_json(200, {"state": state})
                    return
                if action == "guess":
                    state = manager.submit_guess(code, player_id, body)
                    self._send_json(200, {"state": state})
                    return
                if action == "bet":
                    guess_ids = body.get("guessIds", [])
                    if not isinstance(guess_ids, list):
                        raise ValueError("guessIds must be a list.")
                    state = manager.submit_bet(code, player_id, [str(g) for g in guess_ids])
                    self._send_json(200, {"state": state})
                    return
                if action == "next":
                    state = manager.next_round(code, player_id)
                    self._send_json(200, {"state": state})
                    return
                if action == "advance":
                    state = manager.force_advance(code, player_id)
                    self._send_json(200, {"state": state})
                    return
                if action == "react":
                    manager.send_reaction(code, player_id, str(body.get("emoji", "")))
                    self._send_json(200, {"ok": True})
                    return

            self._send_json(404, {"error": "Endpoint not found."})
        except KeyError as exc:
            self._send_json(404, {"error": str(exc)})
        except PermissionError as exc:
            self._send_json(403, {"error": str(exc)})
        except ValueError as exc:
            self._send_json(400, {"error": str(exc)})


def start_ticker(manager: RoomManager, stop_event: threading.Event) -> threading.Thread:
    """Start a background thread that drives round timers."""

    def _run() -> None:
        while not stop_event.wait(0.5):
            manager.tick()

    t = threading.Thread(target=_run, daemon=True, name="mindroom-ticker")
    t.start()
    return t


def _get_lan_ip() -> str:
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("8.8.8.8", 80))
            return str(s.getsockname()[0])
    except OSError:
        return "127.0.0.1"


def main() -> None:
    port = int(os.environ.get("PORT", "8000"))
    host = os.environ.get("HOST", "0.0.0.0")
    manager = RoomManager()
    stop_event = threading.Event()
    start_ticker(manager, stop_event)

    server = MindRoomHTTPServer((host, port), manager=manager)
    lan_ip = _get_lan_ip()
    print(f"\n  MindRoom is live!")
    print(f"  Local:   http://localhost:{port}")
    print(f"  Wi-Fi:   http://{lan_ip}:{port}")
    print("  Press Ctrl+C to stop.\n")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down MindRoom...")
    finally:
        stop_event.set()
        server.shutdown()
        server.server_close()


if __name__ == "__main__":
    main()
