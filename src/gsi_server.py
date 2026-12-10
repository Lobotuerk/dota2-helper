"""
Dota 2 Game State Integration (GSI) HTTP Server.
Listens for HTTP POST requests sent by Dota 2 client and emits PyQt signals.
"""

import json
import logging
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from typing import Optional, Dict, Any, List

from PyQt5.QtCore import QObject, pyqtSignal

logger = logging.getLogger("Dota2Helper.GSI")


class GSISignals(QObject):
    """Qt signals emitted when GSI data is received."""
    # Emits full parsed data
    data_received = pyqtSignal(dict)
    # clock_time in seconds, is_daytime, is_nightstalker_night
    clock_time_updated = pyqtSignal(int, bool, bool)
    # game_state string (e.g. DOTA_GAMERULES_STATE_GAME_IN_PROGRESS), is_paused
    game_state_changed = pyqtSignal(str, bool)
    # List of detected enemy hero strings: ['npc_dota_hero_enigma', ...]
    enemy_heroes_detected = pyqtSignal(list)
    # Local player info: {'team': 'radiant', 'hero': 'npc_dota_hero_pudge', ...}
    player_updated = pyqtSignal(dict)
    # Ward cooldown update
    ward_cooldown_updated = pyqtSignal(int)
    # Server status update (is_running, message)
    server_status = pyqtSignal(bool, str)


class GSIRequestHandler(BaseHTTPRequestHandler):
    """Handles GSI HTTP requests from Dota 2."""

    signals: Optional[GSISignals] = None

    def log_message(self, format: str, *args: Any) -> None:
        """Suppress default stdout logging of every HTTP request."""
        pass

    def do_GET(self) -> None:
        """Health check endpoint."""
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        response = {"status": "ok", "app": "Dota2Helper"}
        self.wfile.write(json.dumps(response).encode("utf-8"))

    def do_POST(self) -> None:
        """Process Dota 2 GSI payload."""
        try:
            content_length = int(self.headers.get("Content-Length", 0))
            if content_length <= 0:
                self.send_response(400)
                self.end_headers()
                return

            body = self.rfile.read(content_length)
            payload = json.loads(body.decode("utf-8", errors="replace"))

            if self.signals:
                self._process_payload(payload)

            self.send_response(200)
            self.send_header("Content-Type", "text/plain")
            self.end_headers()
            self.wfile.write(b"OK")
        except Exception as e:
            logger.error(f"Error handling GSI POST: {e}", exc_info=True)
            self.send_response(500)
            self.end_headers()

    def _process_payload(self, data: Dict[str, Any]) -> None:
        """Parse payload and emit specific signals."""
        signals = self.signals
        if not signals:
            return

        signals.data_received.emit(data)

        # 1. Map data
        map_data = data.get("map", {})
        if map_data:
            clock_time = map_data.get("clock_time")
            daytime = bool(map_data.get("daytime", True))
            nightstalker = bool(map_data.get("nightstalker_night", False))
            if clock_time is not None:
                signals.clock_time_updated.emit(int(clock_time), daytime, nightstalker)

            game_state = map_data.get("game_state", "")
            paused = bool(map_data.get("paused", False))
            if game_state:
                signals.game_state_changed.emit(game_state, paused)

            ward_cd = map_data.get("ward_purchase_cooldown")
            if ward_cd is not None:
                signals.ward_cooldown_updated.emit(int(ward_cd))

        # 2. Local player and hero
        player_data = data.get("player", {})
        hero_data = data.get("hero", {})
        if player_data or hero_data:
            summary = {
                "team": player_data.get("team_name", "unknown").lower(),
                "name": player_data.get("name", ""),
                "kills": player_data.get("kills", 0),
                "deaths": player_data.get("deaths", 0),
                "assists": player_data.get("assists", 0),
                "hero_name": hero_data.get("name", ""),
                "hero_level": hero_data.get("level", 1),
                "alive": hero_data.get("alive", True),
                "respawn_seconds": hero_data.get("respawn_seconds", 0),
                "buyback_cooldown": hero_data.get("buyback_cooldown", 0),
            }
            signals.player_updated.emit(summary)

        # 3. Draft data (enemy heroes detection)
        draft_data = data.get("draft", {})
        if draft_data and player_data:
            player_team = player_data.get("team_name", "").lower()
            enemy_team_key = "team3" if player_team == "radiant" else "team2"
            enemy_team = draft_data.get(enemy_team_key, {})
            enemies: List[str] = []
            for i in range(5):
                hero_cls = enemy_team.get(f"pick{i}_class")
                if hero_cls and hero_cls not in enemies:
                    enemies.append(hero_cls)
            if enemies:
                signals.enemy_heroes_detected.emit(enemies)


class GSIServer:
    """Threaded HTTP server for receiving Dota 2 GSI."""

    def __init__(self, host: str = "0.0.0.0", port: int = 3000):
        self.host = host
        self.port = port
        self.signals = GSISignals()
        self._server: Optional[HTTPServer] = None
        self._thread: Optional[threading.Thread] = None
        self._is_running = False

    def start(self) -> bool:
        """Start the GSI HTTP server in a background daemon thread."""
        if self._is_running:
            return True

        # Custom handler subclass binding our signals
        handler_cls = type(
            "BoundGSIRequestHandler",
            (GSIRequestHandler,),
            {"signals": self.signals}
        )

        try:
            self._server = HTTPServer((self.host, self.port), handler_cls)
            self._is_running = True
            self._thread = threading.Thread(target=self._run, daemon=True, name="GSIServerThread")
            self._thread.start()
            logger.info(f"GSI Server listening on {self.host}:{self.port}")
            self.signals.server_status.emit(True, f"Listening on {self.host}:{self.port}")
            return True
        except Exception as e:
            msg = f"Failed to start GSI Server on {self.host}:{self.port} - {e}"
            logger.error(msg)
            self._is_running = False
            self.signals.server_status.emit(False, msg)
            return False

    def _run(self) -> None:
        """Internal server loop."""
        try:
            if self._server:
                self._server.serve_forever()
        except Exception as e:
            logger.error(f"GSI Server error: {e}")
        finally:
            self._is_running = False

    def stop(self) -> None:
        """Stop the GSI server."""
        if not self._is_running or not self._server:
            return
        logger.info("Stopping GSI Server...")
        self._is_running = False
        try:
            self._server.shutdown()
            self._server.server_close()
        except Exception as e:
            logger.warning(f"Error shutting down GSI server: {e}")
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=1.0)
        self.signals.server_status.emit(False, "Stopped")

    @property
    def is_running(self) -> bool:
        return self._is_running
