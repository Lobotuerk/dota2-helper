"""
End-to-End Integration Test for Dota 2 Helper.
Simulates a live Dota 2 match with GSI, timer alerts, enemy ultimate triggers, and clean shutdown.
"""

import json
import time
import urllib.request
import pytest
from PyQt5.QtWidgets import QApplication

from src.main import Dota2HelperApp
from src.timer_engine import RoshanPhase


@pytest.fixture
def test_app():
    # Use isolated test port
    app = Dota2HelperApp(show_settings_on_start=False)
    app.config.gsi_port = 13099
    app.gsi_server.port = 13099
    app.gsi_server.stop()
    app.gsi_server.start()
    yield app
    app.quit()


def test_full_pipeline_simulation(test_app):
    port = test_app.gsi_server.port
    assert test_app.gsi_server.is_running is True

    # 1. Post simulated GSI data (Game in progress, clock at 160s)
    simulated_gsi = {
        "map": {
            "clock_time": 160,
            "daytime": True,
            "nightstalker_night": False,
            "game_state": "DOTA_GAMERULES_STATE_GAME_IN_PROGRESS",
            "paused": False,
            "ward_purchase_cooldown": 0
        },
        "player": {
            "team_name": "radiant",
            "name": "MidPlayer",
            "kills": 2,
            "deaths": 0,
            "assists": 1
        },
        "draft": {
            "team3": {  # Dire enemies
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
        data=json.dumps(simulated_gsi).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST"
    )

    with urllib.request.urlopen(req, timeout=2.0) as resp:
        assert resp.status == 200

    # Let Qt process events
    for _ in range(5):
        test_app.app.processEvents()
        time.sleep(0.02)

    # 2. Verify clock and GSI status updated
    assert test_app.overlay.lbl_clock.text() == "02:40"
    assert "Live Match" in test_app.overlay.lbl_status.text()

    # 3. Verify enemy heroes were auto-detected
    assert test_app.config.enemy_heroes[0] == "npc_dota_hero_enigma"
    assert "npc_dota_hero_enigma" in test_app.overlay.hero_buttons

    # 4. Trigger Roshan Death at clock 160s
    test_app.engine.trigger_roshan_death(160)
    for _ in range(3):
        test_app.app.processEvents()

    assert test_app.engine.roshan_phase == RoshanPhase.AEGIS_ACTIVE
    assert "Aegis:" in test_app.overlay.lbl_rosh_status.text()

    # 5. Trigger Enigma Black Hole
    test_app.engine.trigger_cooldown("npc_dota_hero_enigma", "enigma_black_hole", 160)
    for _ in range(3):
        test_app.app.processEvents()

    enigma_bh_btn = test_app.overlay.hero_buttons["npc_dota_hero_enigma"]["enigma_black_hole"]
    assert enigma_bh_btn.remaining_sec == 160

    # 6. Verify Chat Announcement message
    chat_msg = test_app.engine.format_roshan_chat_announcement()
    assert "Rosh dead: 02:40" in chat_msg
    assert "Aegis exp: 07:40" in chat_msg
    assert "Rosh respawn: 10:40 - 13:40" in chat_msg
