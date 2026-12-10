"""
Timer Engine for Dota 2 Helper.
Handles interval math, Roshan phases (Aegis, Min, Max), Tormentors, and custom cooldowns.
"""

import enum
import logging
from typing import Dict, List, Optional, Any, Callable

from PyQt5.QtCore import QObject, pyqtSignal

from src.config_manager import TimerConfig, AppConfig

logger = logging.getLogger("Dota2Helper.TimerEngine")


class RoshanPhase(enum.Enum):
    ALIVE = "ALIVE"
    AEGIS_ACTIVE = "AEGIS_ACTIVE"
    DEAD = "DEAD"
    SPAWN_WINDOW = "SPAWN_WINDOW"
    RESPAWNED = "RESPAWNED"


def format_time_minutes_seconds(seconds: int) -> str:
    """Format seconds into MM:SS (or -MM:SS if negative)."""
    is_neg = seconds < 0
    s = abs(seconds)
    m = s // 60
    sec = s % 60
    prefix = "-" if is_neg else ""
    return f"{prefix}{m:02d}:{sec:02d}"


class TimerSignals(QObject):
    """Signals for timer updates and alerts."""
    # name, audio_file, visual_alert
    audio_alert = pyqtSignal(str, str, bool)
    # roshan phase, remaining_sec, display_text
    roshan_updated = pyqtSignal(str, int, str)
    # tormentor side ('radiant' or 'dire'), remaining_sec, is_alive
    tormentor_updated = pyqtSignal(str, int, bool)
    # list of active cooldown objects
    cooldowns_updated = pyqtSignal(list)
    # hero_name, spell_id
    cooldown_ready = pyqtSignal(str, str)


class TimerEngine:
    """Core logic engine processing game time against objectives and cooldowns."""

    def __init__(self, config: AppConfig):
        self.config = config
        self.signals = TimerSignals()

        self.current_clock_time = 0
        self.game_state = ""
        self.is_paused = False

        # State tracking for interval timers: timer_name -> last_occurrence_alerted
        self._last_alerted_occurrence: Dict[str, int] = {}

        # Roshan Tracking
        self.roshan_death_time: Optional[int] = None
        self.roshan_phase: RoshanPhase = RoshanPhase.ALIVE
        self._roshan_aegis_alerted = False
        self._roshan_min_alerted = False
        self._roshan_max_alerted = False

        # Tormentor Tracking (killed_time)
        self.radiant_torm_death: Optional[int] = None
        self.dire_torm_death: Optional[int] = None
        self._radiant_torm_alerted = False
        self._dire_torm_alerted = False

        # Active Cooldowns: id -> dict
        # {id, hero_id, spell_name, total_duration, start_time, end_time, is_bkb, bkb_active_until, bkb_tier}
        self.active_cooldowns: Dict[str, Dict[str, Any]] = {}
        # BKB tier per hero: hero_id -> tier (duration: 9, 8, 7, 6)
        self.hero_bkb_tiers: Dict[str, int] = {}

    def update_config(self, new_config: AppConfig) -> None:
        """Update active configuration."""
        self.config = new_config

    def on_game_state_changed(self, state: str, paused: bool) -> None:
        """Handle game state transitions."""
        self.game_state = state
        self.is_paused = paused

        # If a new game is starting (pre-game / disconnect), reset game-specific states
        if state == "DOTA_GAMERULES_STATE_PRE_GAME":
            self.reset_all_timers()

    def reset_all_timers(self) -> None:
        """Reset match-specific timer states."""
        self._last_alerted_occurrence.clear()
        self.roshan_death_time = None
        self.roshan_phase = RoshanPhase.ALIVE
        self._roshan_aegis_alerted = False
        self._roshan_min_alerted = False
        self._roshan_max_alerted = False
        self.radiant_torm_death = None
        self.dire_torm_death = None
        self.active_cooldowns.clear()

    def process_clock_time(self, clock_time: int) -> None:
        """Called every time clock_time updates from GSI."""
        self.current_clock_time = clock_time
        self._evaluate_interval_timers(clock_time)
        self._evaluate_roshan(clock_time)
        self._evaluate_tormentors(clock_time)
        self._evaluate_cooldowns(clock_time)

    # -------------------------------------------------------------------------
    # Interval Objective Timers (Runes, Lotus, Stacks, Neutrals)
    # -------------------------------------------------------------------------
    def _evaluate_interval_timers(self, clock_time: int) -> None:
        for timer in self.config.timers:
            if not timer.enabled:
                continue

            # Check boundary windows
            if timer.start_after_seconds is not None and clock_time < timer.start_after_seconds:
                continue
            if timer.stop_after_seconds is not None and clock_time > timer.stop_after_seconds:
                continue

            occurrence = self._get_next_occurrence(timer, clock_time)
            if occurrence is None:
                continue

            alert_time = occurrence - timer.remind_at_seconds

            # If current clock is at or just passed the alert time, but hasn't reached the occurrence
            if alert_time <= clock_time < occurrence:
                last_alerted = self._last_alerted_occurrence.get(timer.name)
                if last_alerted != occurrence:
                    self._last_alerted_occurrence[timer.name] = occurrence
                    logger.info(f"Triggering alert for {timer.name} (occurrence at {occurrence}s)")
                    self.signals.audio_alert.emit(timer.name, timer.audio_file, timer.visual_alert)

    def _get_next_occurrence(self, timer: TimerConfig, clock_time: int) -> Optional[int]:
        """Compute the next occurrence timestamp in clock seconds."""
        offset = timer.offset_seconds
        interval = timer.interval_seconds

        if not timer.is_interval:
            # One-time event
            if clock_time <= offset:
                return offset
            return None

        if interval <= 0:
            return None

        if clock_time < offset:
            return offset

        cycles = (clock_time - offset) // interval + 1
        return offset + (cycles * interval)

    # -------------------------------------------------------------------------
    # Roshan & Aegis Tracker
    # -------------------------------------------------------------------------
    def trigger_roshan_death(self, clock_time: Optional[int] = None) -> None:
        """Mark Roshan as killed at current or specified clock time."""
        if clock_time is None:
            clock_time = self.current_clock_time

        self.roshan_death_time = clock_time
        self._roshan_aegis_alerted = False
        self._roshan_min_alerted = False
        self._roshan_max_alerted = False
        self._evaluate_roshan(clock_time)
        logger.info(f"Roshan death recorded at clock time: {format_time_minutes_seconds(clock_time)}")

    def reset_roshan(self) -> None:
        """Reset Roshan status back to alive."""
        self.roshan_death_time = None
        self.roshan_phase = RoshanPhase.ALIVE
        self.signals.roshan_updated.emit(RoshanPhase.ALIVE.value, 0, "Roshan Alive")

    def _evaluate_roshan(self, clock_time: int) -> None:
        if self.roshan_death_time is None:
            self.signals.roshan_updated.emit(RoshanPhase.ALIVE.value, 0, "Roshan Alive")
            return

        death = self.roshan_death_time
        aegis_exp = death + 300       # 5 minutes
        rosh_min = death + 480        # 8 minutes
        rosh_max = death + 660        # 11 minutes

        if clock_time < aegis_exp:
            self.roshan_phase = RoshanPhase.AEGIS_ACTIVE
            rem = aegis_exp - clock_time
            display = f"Aegis: {format_time_minutes_seconds(rem)}"
            # Aegis expiry warning at 30 seconds before
            if rem <= 30 and not self._roshan_aegis_alerted:
                self._roshan_aegis_alerted = True
                self.signals.audio_alert.emit("Aegis Expiring", "audio/Roshan.mp3", True)

        elif clock_time < rosh_min:
            self.roshan_phase = RoshanPhase.DEAD
            rem = rosh_min - clock_time
            display = f"Min: {format_time_minutes_seconds(rem)}"

        elif clock_time < rosh_max:
            self.roshan_phase = RoshanPhase.SPAWN_WINDOW
            rem = rosh_max - clock_time
            display = f"Max: {format_time_minutes_seconds(rem)}"
            if not self._roshan_min_alerted:
                self._roshan_min_alerted = True
                self.signals.audio_alert.emit("Roshan Can Spawn", "audio/Roshan.mp3", True)

        else:
            self.roshan_phase = RoshanPhase.RESPAWNED
            display = "Roshan Up!"
            if not self._roshan_max_alerted:
                self._roshan_max_alerted = True
                self.signals.audio_alert.emit("Roshan Guaranteed Up", "audio/Roshan.mp3", True)

        remaining_sec = max(0, rosh_max - clock_time)
        self.signals.roshan_updated.emit(self.roshan_phase.value, remaining_sec, display)

    def format_roshan_chat_announcement(self) -> str:
        """Format an informative team chat message for Roshan timings."""
        if self.roshan_death_time is None:
            return "Roshan is alive."

        death = self.roshan_death_time
        aegis = death + 300
        min_respawn = death + 480
        max_respawn = death + 660

        return (
            f"Rosh dead: {format_time_minutes_seconds(death)} | "
            f"Aegis exp: {format_time_minutes_seconds(aegis)} | "
            f"Rosh respawn: {format_time_minutes_seconds(min_respawn)} - {format_time_minutes_seconds(max_respawn)}"
        )

    # -------------------------------------------------------------------------
    # Tormentors Tracker
    # -------------------------------------------------------------------------
    def trigger_tormentor_death(self, side: str, clock_time: Optional[int] = None) -> None:
        """Mark Radiant or Dire Tormentor killed."""
        if clock_time is None:
            clock_time = self.current_clock_time

        side = side.lower()
        if side == "radiant":
            self.radiant_torm_death = clock_time
            self._radiant_torm_alerted = False
        else:
            self.dire_torm_death = clock_time
            self._dire_torm_alerted = False

        self._evaluate_tormentors(clock_time)

    def _evaluate_tormentors(self, clock_time: int) -> None:
        torm_respawn_duration = 600  # 10 minutes

        # Radiant
        if self.radiant_torm_death is None:
            # First spawns at 20:00 (1200s)
            rem = max(0, 1200 - clock_time) if clock_time < 1200 else 0
            is_alive = clock_time >= 1200
            self.signals.tormentor_updated.emit("radiant", rem, is_alive)
        else:
            respawn_time = self.radiant_torm_death + torm_respawn_duration
            rem = max(0, respawn_time - clock_time)
            is_alive = rem == 0
            if rem <= 60 and rem > 0 and not self._radiant_torm_alerted:
                self._radiant_torm_alerted = True
                self.signals.audio_alert.emit("Radiant Tormentor", "audio/Radiant Tormentor.mp3", True)
            self.signals.tormentor_updated.emit("radiant", rem, is_alive)

        # Dire
        if self.dire_torm_death is None:
            rem = max(0, 1200 - clock_time) if clock_time < 1200 else 0
            is_alive = clock_time >= 1200
            self.signals.tormentor_updated.emit("dire", rem, is_alive)
        else:
            respawn_time = self.dire_torm_death + torm_respawn_duration
            rem = max(0, respawn_time - clock_time)
            is_alive = rem == 0
            if rem <= 60 and rem > 0 and not self._dire_torm_alerted:
                self._dire_torm_alerted = True
                self.signals.audio_alert.emit("Dire Tormentor", "audio/Dire Tormentor.mp3", True)
            self.signals.tormentor_updated.emit("dire", rem, is_alive)

    # -------------------------------------------------------------------------
    # Big Cooldowns, BKBs & Buybacks
    # -------------------------------------------------------------------------
    def trigger_cooldown(
        self,
        hero_id: str,
        spell_id: str,
        cooldown_seconds: int,
        is_bkb: bool = False,
        is_buyback: bool = False
    ) -> None:
        """Trigger a cooldown timer for an enemy spell or item."""
        cd_key = f"{hero_id}_{spell_id}"
        start_time = self.current_clock_time

        bkb_active_until = None
        bkb_tier = None
        if is_bkb:
            # BKB duration decreases with each use: 9 -> 8 -> 7 -> 6
            current_tier = self.hero_bkb_tiers.get(hero_id, 9)
            duration = current_tier
            # Update tier for next time
            next_tier = max(6, current_tier - 1)
            self.hero_bkb_tiers[hero_id] = next_tier
            bkb_tier = current_tier
            bkb_active_until = start_time + duration
            # BKB cooldown is 90s after activation
            end_time = start_time + cooldown_seconds
        else:
            end_time = start_time + cooldown_seconds

        self.active_cooldowns[cd_key] = {
            "key": cd_key,
            "hero_id": hero_id,
            "spell_id": spell_id,
            "start_time": start_time,
            "end_time": end_time,
            "total_duration": cooldown_seconds,
            "is_bkb": is_bkb,
            "bkb_tier": bkb_tier,
            "bkb_active_until": bkb_active_until,
            "is_buyback": is_buyback
        }
        self._evaluate_cooldowns(self.current_clock_time)

    def reset_cooldown(self, hero_id: str, spell_id: str) -> None:
        """Manually cancel or reset an active cooldown."""
        cd_key = f"{hero_id}_{spell_id}"
        if cd_key in self.active_cooldowns:
            del self.active_cooldowns[cd_key]
            self._evaluate_cooldowns(self.current_clock_time)

    def _evaluate_cooldowns(self, clock_time: int) -> None:
        finished = []
        cd_list = []

        for key, cd in list(self.active_cooldowns.items()):
            rem = cd["end_time"] - clock_time
            if rem <= 0:
                finished.append(key)
                self.signals.cooldown_ready.emit(cd["hero_id"], cd["spell_id"])
            else:
                is_active_bkb = cd.get("is_bkb") and cd.get("bkb_active_until") and clock_time < cd["bkb_active_until"]
                active_rem = max(0, cd["bkb_active_until"] - clock_time) if is_active_bkb else 0

                progress = 1.0 - (rem / max(1, cd["total_duration"]))
                cd_list.append({
                    "key": key,
                    "hero_id": cd["hero_id"],
                    "spell_id": cd["spell_id"],
                    "remaining_seconds": rem,
                    "total_seconds": cd["total_duration"],
                    "progress": max(0.0, min(1.0, progress)),
                    "is_bkb_active": is_active_bkb,
                    "bkb_active_seconds": active_rem,
                    "bkb_tier": cd.get("bkb_tier"),
                    "is_buyback": cd.get("is_buyback", False)
                })

        for key in finished:
            del self.active_cooldowns[key]

        self.signals.cooldowns_updated.emit(cd_list)
