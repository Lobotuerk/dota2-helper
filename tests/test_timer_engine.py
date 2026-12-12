"""
Tests for TimerEngine (interval timers, Roshan phases, Tormentors, Cooldowns).
"""

import pytest

from src.config_manager import AppConfig, TimerConfig
from src.timer_engine import TimerEngine, RoshanPhase


def test_interval_timer_alerts(qapp):
    timer = TimerConfig(
        name="TestLotus",
        enabled=True,
        interval_seconds=180,
        offset_seconds=180,
        remind_at_seconds=20,
        audio_file="audio/Lotus Pool.mp3",
        is_interval=True
    )
    cfg = AppConfig(timers=[timer])
    engine = TimerEngine(cfg)

    alerts = []
    engine.signals.audio_alert.connect(lambda name, f, v: alerts.append((name, f, v)))

    # At clock 100s: no alert yet (alert is at 160s)
    engine.process_clock_time(100)
    assert len(alerts) == 0

    # At clock 160s: alert should fire!
    engine.process_clock_time(160)
    assert len(alerts) == 1
    assert alerts[0][0] == "TestLotus"

    # At clock 161s: alert should NOT repeat
    engine.process_clock_time(161)
    assert len(alerts) == 1

    # At clock 339s: no alert yet for 360s occurrence
    engine.process_clock_time(339)
    assert len(alerts) == 1

    # At clock 340s: alert for second occurrence (360s) should fire!
    engine.process_clock_time(340)
    assert len(alerts) == 2


def test_roshan_phases_and_alerts(qapp):
    cfg = AppConfig(timers=[])
    engine = TimerEngine(cfg)

    rosh_updates = []
    alerts = []
    engine.signals.roshan_updated.connect(lambda p, rem, d: rosh_updates.append((p, rem, d)))
    engine.signals.audio_alert.connect(lambda name, f, v: alerts.append(name))

    # Kill Roshan at 600s (10:00)
    engine.process_clock_time(600)
    engine.trigger_roshan_death(600)

    # 1. Immediately after death: Aegis Active (expires at 900s)
    assert engine.roshan_phase == RoshanPhase.AEGIS_ACTIVE
    last_up = rosh_updates[-1]
    assert last_up[0] == RoshanPhase.AEGIS_ACTIVE.value
    assert "Aegis: 05:00" in last_up[2]

    # 2. At 870s: 30s before Aegis expires -> Aegis warning fires
    engine.process_clock_time(870)
    assert "Aegis Expiring" in alerts

    # 3. At 901s: Aegis expired, Dead phase (min spawn is 1080s)
    engine.process_clock_time(901)
    assert engine.roshan_phase == RoshanPhase.DEAD
    assert "Min:" in rosh_updates[-1][2]

    # 4. At 1080s: Min spawn reached, Spawn Window starts!
    engine.process_clock_time(1080)
    assert engine.roshan_phase == RoshanPhase.SPAWN_WINDOW
    assert "Roshan Can Spawn" in alerts
    assert "Max:" in rosh_updates[-1][2]

    # 5. At 1260s: Max spawn reached, Guaranteed Respawn!
    engine.process_clock_time(1260)
    assert engine.roshan_phase == RoshanPhase.RESPAWNED
    assert "Roshan Guaranteed Up" in alerts

    # Test chat formatting
    announcement = engine.format_roshan_chat_announcement()
    assert "10:00" in announcement  # death
    assert "15:00" in announcement  # aegis
    assert "18:00 - 21:00" in announcement  # respawn window


def test_tormentor_tracking(qapp):
    cfg = AppConfig(timers=[])
    engine = TimerEngine(cfg)

    torm_events = []
    engine.signals.tormentor_updated.connect(lambda side, rem, alive: torm_events.append((side, rem, alive)))

    # Initial: Before 15:00 (900s), Tormentor is not alive (Patch 7.38+)
    engine.process_clock_time(800)
    assert torm_events[-1][1] == 100
    assert torm_events[-1][2] is False

    # At 900s (15:00): Single Tormentor spawns!
    engine.process_clock_time(900)
    assert torm_events[-1][1] == 0
    assert torm_events[-1][2] is True

    # Kill Tormentor at 1000s -> Respawns at 1600s (10 min)
    engine.trigger_tormentor_death("single", 1000)
    engine.process_clock_time(1100)
    assert engine.tormentor_death_time == 1000
    assert torm_events[-1][1] == 500
    assert torm_events[-1][2] is False


def test_cooldown_and_bkb_tracking(qapp):
    cfg = AppConfig(timers=[])
    engine = TimerEngine(cfg)

    cd_updates = []
    engine.signals.cooldowns_updated.connect(lambda cds: cd_updates.append(cds))

    engine.process_clock_time(100)

    # Trigger Enigma Black Hole (160s CD)
    engine.trigger_cooldown("npc_dota_hero_enigma", "black_hole", 160)
    assert len(cd_updates[-1]) == 1
    assert cd_updates[-1][0]["remaining_seconds"] == 160

    # Advance clock to 150s (50s passed)
    engine.process_clock_time(150)
    assert cd_updates[-1][0]["remaining_seconds"] == 110

    # Trigger BKB for Tidehunter
    engine.trigger_cooldown("npc_dota_hero_tidehunter", "item_black_king_bar", 90, is_bkb=True)
    # Check that tier was 9s and next tier is recorded as 8
    assert engine.hero_bkb_tiers["npc_dota_hero_tidehunter"] == 8
    bkb_cd = [c for c in cd_updates[-1] if c["spell_id"] == "item_black_king_bar"][0]
    assert bkb_cd["is_bkb_active"] is True
    assert bkb_cd["bkb_tier"] == 9
