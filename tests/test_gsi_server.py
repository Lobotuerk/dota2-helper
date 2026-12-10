"""
Tests for GSI Server and Signal Emission.
"""

import json
import time
import urllib.request
import pytest

from src.gsi_server import GSIServer


def test_gsi_server_lifecycle(qapp):
    # Use a free port for testing
    port = 13001
    server = GSIServer(host="127.0.0.1", port=port)
    started = server.start()
    assert started is True
    assert server.is_running is True

    # Test GET healthcheck
    url = f"http://127.0.0.1:{port}/"
    req = urllib.request.Request(url, method="GET")
    with urllib.request.urlopen(req, timeout=2.0) as resp:
        assert resp.status == 200
        data = json.loads(resp.read().decode("utf-8"))
        assert data.get("status") == "ok"

    server.stop()
    assert server.is_running is False


def test_gsi_server_payload_processing(qapp):
    port = 13002
    server = GSIServer(host="127.0.0.1", port=port)
    server.start()

    received_clock = []
    received_state = []
    received_enemies = []
    received_player = []

    server.signals.clock_time_updated.connect(lambda ct, dt, ns: received_clock.append((ct, dt, ns)))
    server.signals.game_state_changed.connect(lambda st, p: received_state.append((st, p)))
    server.signals.enemy_heroes_detected.connect(lambda enemies: received_enemies.append(enemies))
    server.signals.player_updated.connect(lambda p: received_player.append(p))

    sample_payload = {
        "map": {
            "clock_time": 420,
            "daytime": True,
            "nightstalker_night": False,
            "game_state": "DOTA_GAMERULES_STATE_GAME_IN_PROGRESS",
            "paused": False,
            "ward_purchase_cooldown": 15
        },
        "player": {
            "team_name": "radiant",
            "name": "TestPlayer",
            "kills": 4,
            "deaths": 1,
            "assists": 9
        },
        "hero": {
            "name": "npc_dota_hero_juggernaut",
            "level": 12,
            "alive": True,
            "respawn_seconds": 0,
            "buyback_cooldown": 0
        },
        "draft": {
            "team3": {  # enemy team since player is radiant
                "pick0_class": "npc_dota_hero_enigma",
                "pick1_class": "npc_dota_hero_tidehunter",
                "pick2_class": "npc_dota_hero_faceless_void",
                "pick3_class": "npc_dota_hero_silencer",
                "pick4_class": "npc_dota_hero_magnataur"
            }
        }
    }

    url = f"http://127.0.0.1:{port}/"
    req = urllib.request.Request(
        url,
        data=json.dumps(sample_payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST"
    )

    with urllib.request.urlopen(req, timeout=2.0) as resp:
        assert resp.status == 200
        assert resp.read() == b"OK"

    # Process Qt event loop to ensure signal delivery
    qapp.processEvents()
    time.sleep(0.05)
    qapp.processEvents()

    assert len(received_clock) == 1
    assert received_clock[0] == (420, True, False)

    assert len(received_state) == 1
    assert received_state[0] == ("DOTA_GAMERULES_STATE_GAME_IN_PROGRESS", False)

    assert len(received_enemies) == 1
    assert "npc_dota_hero_enigma" in received_enemies[0]
    assert len(received_enemies[0]) == 5

    assert len(received_player) == 1
    assert received_player[0]["hero_name"] == "npc_dota_hero_juggernaut"
    assert received_player[0]["kills"] == 4

    server.stop()
