"""
Configuration Manager for Dota 2 Helper.
Unifies timer definitions, audio preferences, hotkeys, and overlay settings.
"""

import json
import logging
import os
from dataclasses import dataclass, field, asdict
from typing import List, Dict, Any, Optional

logger = logging.getLogger("Dota2Helper.Config")

DEFAULT_CONFIG_PATH = "config.json"


@dataclass
class TimerConfig:
    name: str
    enabled: bool = True
    interval_seconds: int = 180
    offset_seconds: int = 0
    remind_at_seconds: int = 20
    start_after_seconds: Optional[int] = None
    stop_after_seconds: Optional[int] = None
    audio_file: str = ""
    is_interval: bool = True
    visual_alert: bool = True


@dataclass
class AppConfig:
    gsi_host: str = "0.0.0.0"
    gsi_port: int = 3000
    volume_percent: int = 70
    muted: bool = False
    overlay_position: List[int] = field(default_factory=lambda: [100, 100])
    overlay_visible: bool = True
    click_through: bool = False
    compact_mode: bool = False

    # Hotkeys
    hotkey_rosh: str = "insert"
    hotkey_radiant_torm: str = "f13"
    hotkey_dire_torm: str = "f14"
    hotkey_chat_announce: str = "f22"
    hotkey_mute: str = "m"
    hotkey_show_hide: str = "home"
    hotkey_lock_overlay: str = "ctrl+l"

    # Selected 5 enemy heroes
    enemy_heroes: List[str] = field(default_factory=lambda: [
        "npc_dota_hero_enigma",
        "npc_dota_hero_tidehunter",
        "npc_dota_hero_faceless_void",
        "npc_dota_hero_silencer",
        "npc_dota_hero_magnataur"
    ])

    # Timers
    timers: List[TimerConfig] = field(default_factory=list)


def get_default_timers() -> List[TimerConfig]:
    """Default Dota 2 map objective timers based on appsettings.timers.default.json."""
    return [
        TimerConfig(
            name="Lotus Pool",
            enabled=True,
            interval_seconds=180,
            offset_seconds=180,  # 3:00
            remind_at_seconds=20,
            start_after_seconds=120,
            stop_after_seconds=None,
            audio_file="audio/Lotus Pool.mp3",
            is_interval=True,
            visual_alert=True
        ),
        TimerConfig(
            name="Wisdom Rune",
            enabled=True,
            interval_seconds=420,
            offset_seconds=420,  # 7:00
            remind_at_seconds=45,
            start_after_seconds=300,
            stop_after_seconds=2700,
            audio_file="audio/Wisdom rune.mp3",
            is_interval=True,
            visual_alert=True
        ),
        TimerConfig(
            name="Power Rune",
            enabled=True,
            interval_seconds=120,
            offset_seconds=360,  # 6:00
            remind_at_seconds=15,
            start_after_seconds=300,
            stop_after_seconds=1200,
            audio_file="audio/Power rune.mp3",
            is_interval=True,
            visual_alert=True
        ),
        TimerConfig(
            name="Bounty Rune",
            enabled=True,
            interval_seconds=180,
            offset_seconds=180,  # 3:00 (first bounty at 0 is pre-game)
            remind_at_seconds=20,
            start_after_seconds=120,
            stop_after_seconds=1800,
            audio_file="audio/Bounty.mp3",
            is_interval=True,
            visual_alert=True
        ),
        TimerConfig(
            name="Stack Camp",
            enabled=True,
            interval_seconds=60,
            offset_seconds=60,
            remind_at_seconds=17,  # Remind at :43 of every minute
            start_after_seconds=60,
            stop_after_seconds=1800,
            audio_file="audio/Stack.mp3",
            is_interval=True,
            visual_alert=True
        ),
        TimerConfig(
            name="Pull Camp (15s)",
            enabled=False,
            interval_seconds=60,
            offset_seconds=15,
            remind_at_seconds=5,
            start_after_seconds=60,
            stop_after_seconds=1200,
            audio_file="audio/Pull.mp3",
            is_interval=True,
            visual_alert=False
        ),
        TimerConfig(
            name="Tier 1 Neutrals",
            enabled=True,
            interval_seconds=420,
            offset_seconds=420,  # 7:00
            remind_at_seconds=45,
            start_after_seconds=300,
            stop_after_seconds=435,
            audio_file="audio/Tier 1s.mp3",
            is_interval=False,
            visual_alert=True
        ),
        TimerConfig(
            name="Tier 2 Neutrals",
            enabled=True,
            interval_seconds=1020,
            offset_seconds=1020,  # 17:00
            remind_at_seconds=15,
            start_after_seconds=960,
            stop_after_seconds=1080,
            audio_file="audio/Tier 2s.mp3",
            is_interval=False,
            visual_alert=True
        ),
        TimerConfig(
            name="Tier 3 Neutrals",
            enabled=True,
            interval_seconds=1620,
            offset_seconds=1620,  # 27:00
            remind_at_seconds=15,
            start_after_seconds=1560,
            stop_after_seconds=1680,
            audio_file="audio/Tier 3s.mp3",
            is_interval=False,
            visual_alert=True
        ),
        TimerConfig(
            name="Tier 4 Neutrals",
            enabled=True,
            interval_seconds=2220,
            offset_seconds=2220,  # 37:00
            remind_at_seconds=30,
            start_after_seconds=2100,
            stop_after_seconds=2280,
            audio_file="audio/Tier 4s.mp3",
            is_interval=False,
            visual_alert=True
        ),
        TimerConfig(
            name="Tier 5 Neutrals",
            enabled=True,
            interval_seconds=3600,
            offset_seconds=3600,  # 60:00
            remind_at_seconds=30,
            start_after_seconds=3540,
            stop_after_seconds=3660,
            audio_file="audio/Tier 5s.mp3",
            is_interval=False,
            visual_alert=True
        ),
    ]


class ConfigManager:
    """Manages reading and writing application configuration."""

    def __init__(self, config_path: str = DEFAULT_CONFIG_PATH):
        self.config_path = config_path
        self.config = self.load()

    def load(self) -> AppConfig:
        """Load configuration from JSON or generate default."""
        if not os.path.exists(self.config_path):
            cfg = AppConfig(timers=get_default_timers())
            self.save(cfg)
            return cfg

        try:
            with open(self.config_path, "r", encoding="utf-8") as f:
                data = json.load(f)

            timers_data = data.pop("timers", [])
            timers = []
            for t in timers_data:
                timers.append(TimerConfig(**t))

            if not timers:
                timers = get_default_timers()

            # Handle legacy/fallback values
            cfg = AppConfig(**{k: v for k, v in data.items() if k in AppConfig.__dataclass_fields__})
            cfg.timers = timers
            return cfg
        except Exception as e:
            logger.warning(f"Error loading {self.config_path}, fallback to default: {e}")
            cfg = AppConfig(timers=get_default_timers())
            return cfg

    def save(self, cfg: Optional[AppConfig] = None) -> bool:
        """Save configuration to JSON file."""
        if cfg is not None:
            self.config = cfg

        try:
            data = asdict(self.config)
            with open(self.config_path, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=4)
            return True
        except Exception as e:
            logger.error(f"Failed to save configuration: {e}")
            return False
