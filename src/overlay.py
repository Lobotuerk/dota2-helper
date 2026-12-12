"""
In-Game Frameless Translucent HUD Overlay for Dota 2 Helper.
Renders game clock, Roshan/Aegis tracker, Tormentor respawns, upcoming map objectives,
and interactive enemy ultimates / BKBs.
"""

import logging
import os
from typing import Dict, List, Optional, Any, Callable

from PyQt5 import QtCore, QtGui, QtWidgets
from PyQt5.QtCore import Qt, QPoint, pyqtSignal, QTimer
from PyQt5.QtGui import QColor, QFont, QPainter, QBrush, QPen, QCursor
from PyQt5.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QGridLayout, QLabel,
    QPushButton, QFrame, QSizePolicy
)

from src.config_manager import AppConfig, ConfigManager
from src.timer_engine import TimerEngine, RoshanPhase, format_time_minutes_seconds
from src.hero_database import HeroDatabase

logger = logging.getLogger("Dota2Helper.Overlay")


class PulseAlertWidget(QWidget):
    """Temporary translucent notification badge that fades in and out."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowFlags(Qt.WindowStaysOnTopHint | Qt.FramelessWindowHint | Qt.WindowTransparentForInput)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setFixedSize(360, 80)

        layout = QVBoxLayout(self)
        self.label = QLabel("", self)
        self.label.setAlignment(Qt.AlignCenter)
        self.label.setStyleSheet("""
            QLabel {
                background-color: rgba(15, 20, 28, 0.92);
                color: #ffcc00;
                font-size: 16px;
                font-weight: bold;
                border: 2px solid #ffaa00;
                border-radius: 10px;
                padding: 10px;
            }
        """)
        layout.addWidget(self.label)

        self._anim = QtCore.QPropertyAnimation(self, b"windowOpacity")
        self._anim.setDuration(800)

        self._hide_timer = QTimer(self)
        self._hide_timer.setSingleShot(True)
        self._hide_timer.timeout.connect(self._fade_out)
        self.hide()

    def show_alert(self, text: str, duration_ms: int = 3500) -> None:
        self.label.setText(text)
        self.setWindowOpacity(0.0)
        self.show()

        # Center on screen or top center
        screen = QtWidgets.QApplication.primaryScreen().geometry()
        self.move((screen.width() - self.width()) // 2, 80)

        self._anim.stop()
        self._anim.setStartValue(0.0)
        self._anim.setEndValue(1.0)
        self._anim.start()

        self._hide_timer.start(duration_ms)

    def _fade_out(self) -> None:
        self._anim.stop()
        self._anim.setStartValue(1.0)
        self._anim.setEndValue(0.0)
        self._anim.finished.connect(self.hide)
        self._anim.start()


class CooldownButton(QPushButton):
    """Button representing a spell or item cooldown with progress display."""

    def __init__(self, title: str, on_click: Callable, on_right_click: Optional[Callable] = None):
        super().__init__(title)
        self.on_click_handler = on_click
        self.on_right_click_handler = on_right_click
        self.setCursor(QCursor(Qt.PointingHandCursor))
        self.remaining_sec = 0
        self.total_sec = 1
        self.is_active_bkb = False
        self.bkb_active_sec = 0
        self.bkb_tier = None
        self.update_style()

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.on_click_handler()
        elif event.button() == Qt.RightButton and self.on_right_click_handler:
            self.on_right_click_handler()
        super().mousePressEvent(event)

    def set_cooldown(self, remaining_sec: int, total_sec: int, is_bkb_active: bool = False, bkb_sec: int = 0, bkb_tier: Optional[int] = None):
        self.remaining_sec = remaining_sec
        self.total_sec = max(1, total_sec)
        self.is_active_bkb = is_bkb_active
        self.bkb_active_sec = bkb_sec
        self.bkb_tier = bkb_tier
        self.update_style()

    def update_style(self):
        if self.is_active_bkb:
            # Golden pulsing border for active BKB
            self.setStyleSheet("""
                QPushButton {
                    background-color: #ffd700;
                    color: #000000;
                    font-weight: bold;
                    border: 2px solid #ffffff;
                    border-radius: 4px;
                    padding: 4px 6px;
                    font-size: 11px;
                }
            """)
        elif self.remaining_sec > 0:
            # On cooldown: red/dark with seconds remaining
            self.setStyleSheet("""
                QPushButton {
                    background-color: #2b1115;
                    color: #ff6b6b;
                    font-weight: bold;
                    border: 1px solid #782a32;
                    border-radius: 4px;
                    padding: 4px 6px;
                    font-size: 11px;
                }
            """)
        else:
            # Ready: clean dark button with subtle cyan border
            self.setStyleSheet("""
                QPushButton {
                    background-color: #1a222d;
                    color: #cbe3f7;
                    border: 1px solid #2e445a;
                    border-radius: 4px;
                    padding: 4px 6px;
                    font-size: 11px;
                }
                QPushButton:hover {
                    background-color: #283748;
                    border-color: #00b4d8;
                    color: #ffffff;
                }
            """)


class OverlayWindow(QWidget):
    """Main in-game translucent floating overlay."""

    open_settings_requested = pyqtSignal()
    chat_announcement_requested = pyqtSignal(str)

    def __init__(self, config_manager: ConfigManager, timer_engine: TimerEngine, hero_db: HeroDatabase):
        super().__init__()
        self.cfg_mgr = config_manager
        self.config = config_manager.config
        self.engine = timer_engine
        self.hero_db = hero_db

        self.pulse_widget = PulseAlertWidget()

        # Drag state
        self._drag_pos = QPoint()
        self._is_dragging = False
        self._click_through = False

        self._init_window()
        self._build_ui()
        self._connect_signals()

        # Periodic update timer for UI animations / clocks
        self.ui_timer = QTimer(self)
        self.ui_timer.timeout.connect(self._on_ui_tick)
        self.ui_timer.start(500)

    def _init_window(self) -> None:
        self.setWindowTitle("Dota 2 Timer Overlay")
        self.setWindowFlags(Qt.WindowStaysOnTopHint | Qt.FramelessWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground)

        # Restore position from config
        pos = self.config.overlay_position
        if len(pos) >= 2:
            self.move(pos[0], pos[1])
        else:
            self.move(100, 100)

        self.setStyleSheet("""
            QWidget#OverlayMainFrame {
                background-color: rgba(16, 20, 27, 0.90);
                border: 1px solid rgba(70, 95, 125, 0.5);
                border-radius: 8px;
            }
            QLabel {
                color: #e0e6ed;
                font-family: 'Segoe UI', Arial, sans-serif;
            }
        """)

    def _build_ui(self) -> None:
        root_layout = QVBoxLayout(self)
        root_layout.setContentsMargins(0, 0, 0, 0)

        self.main_frame = QFrame(self)
        self.main_frame.setObjectName("OverlayMainFrame")
        frame_layout = QVBoxLayout(self.main_frame)
        frame_layout.setContentsMargins(10, 8, 10, 8)
        frame_layout.setSpacing(8)

        # 1. Header Bar: Clock, Title, Controls
        header = QHBoxLayout()
        header.setSpacing(8)

        self.lbl_clock = QLabel("00:00", self)
        self.lbl_clock.setStyleSheet("font-size: 18px; font-weight: bold; color: #00e5ff;")

        self.lbl_status = QLabel("● Waiting for Dota 2", self)
        self.lbl_status.setStyleSheet("font-size: 11px; color: #ffaa00;")

        self.btn_lock = QPushButton("🔓", self)
        self.btn_lock.setToolTip("Lock position & enable click-through")
        self.btn_lock.setFixedSize(26, 26)
        self.btn_lock.setStyleSheet("background: #1e293b; color: #94a3b8; border-radius: 4px;")
        self.btn_lock.clicked.connect(self.toggle_click_through)

        self.btn_settings = QPushButton("⚙", self)
        self.btn_settings.setToolTip("Open Settings")
        self.btn_settings.setFixedSize(26, 26)
        self.btn_settings.setStyleSheet("background: #1e293b; color: #94a3b8; border-radius: 4px;")
        self.btn_settings.clicked.connect(self.open_settings_requested.emit)

        self.btn_mute = QPushButton("🔊" if not self.config.muted else "🔇", self)
        self.btn_mute.setToolTip("Toggle Mute")
        self.btn_mute.setFixedSize(26, 26)
        self.btn_mute.setStyleSheet("background: #1e293b; color: #94a3b8; border-radius: 4px;")
        self.btn_mute.clicked.connect(self._toggle_mute_ui)

        header.addWidget(self.lbl_clock)
        header.addWidget(self.lbl_status)
        header.addStretch()
        header.addWidget(self.btn_lock)
        header.addWidget(self.btn_mute)
        header.addWidget(self.btn_settings)
        frame_layout.addLayout(header)

        # 2. Roshan & Tormentors Row
        obj_row = QHBoxLayout()
        obj_row.setSpacing(6)

        # Roshan Box
        self.rosh_frame = QFrame(self)
        self.rosh_frame.setStyleSheet("background: #161c24; border-radius: 6px; padding: 4px;")
        rosh_layout = QHBoxLayout(self.rosh_frame)
        rosh_layout.setContentsMargins(6, 4, 6, 4)
        rosh_layout.setSpacing(6)

        self.lbl_rosh_icon = QLabel("🛡️", self)
        self.lbl_rosh_status = QLabel("Roshan: Alive", self)
        self.lbl_rosh_status.setStyleSheet("font-weight: bold; color: #00e676; font-size: 12px;")

        self.btn_rosh_kill = QPushButton("+ Kill", self)
        self.btn_rosh_kill.setFixedWidth(50)
        self.btn_rosh_kill.setStyleSheet("""
            QPushButton {
                background: #b91c1c; color: white; border-radius: 4px; font-weight: bold; font-size: 11px;
            }
            QPushButton:hover { background: #dc2626; }
        """)
        self.btn_rosh_kill.clicked.connect(lambda: self.engine.trigger_roshan_death())

        self.btn_rosh_chat = QPushButton("Chat", self)
        self.btn_rosh_chat.setFixedWidth(44)
        self.btn_rosh_chat.setStyleSheet("background: #1e293b; color: #cbd5e1; border-radius: 4px; font-size: 11px;")
        self.btn_rosh_chat.clicked.connect(self._announce_roshan)

        rosh_layout.addWidget(self.lbl_rosh_icon)
        rosh_layout.addWidget(self.lbl_rosh_status)
        rosh_layout.addWidget(self.btn_rosh_kill)
        rosh_layout.addWidget(self.btn_rosh_chat)
        obj_row.addWidget(self.rosh_frame)

        # Tormentors
        self.btn_rad_torm = QPushButton("Rad Torm", self)
        self.btn_rad_torm.setStyleSheet("background: #162a1d; color: #4ade80; border-radius: 4px; padding: 4px 8px; font-size: 11px;")
        self.btn_rad_torm.clicked.connect(lambda: self.engine.trigger_tormentor_death("radiant"))
        obj_row.addWidget(self.btn_rad_torm)

        self.btn_dire_torm = QPushButton("Dire Torm", self)
        self.btn_dire_torm.setStyleSheet("background: #2b1115; color: #f87171; border-radius: 4px; padding: 4px 8px; font-size: 11px;")
        self.btn_dire_torm.clicked.connect(lambda: self.engine.trigger_tormentor_death("dire"))
        obj_row.addWidget(self.btn_dire_torm)

        frame_layout.addLayout(obj_row)

        # 3. Next Objectives Badges (Lotus, Wisdom, Runes)
        self.lbl_next_objectives = QLabel("Next: Lotus 03:00 | Wisdom 07:00 | Power 06:00", self)
        self.lbl_next_objectives.setStyleSheet("color: #94a3b8; font-size: 11px;")
        frame_layout.addWidget(self.lbl_next_objectives)
        # 3.5. Tactical Dewarding Advisor Section (Macro & Micro Modes)
        self.deward_frame = QFrame(self)
        self.deward_frame.setObjectName("DewardAdvisorFrame")
        self.deward_frame.setStyleSheet("""
            QFrame#DewardAdvisorFrame {
                background: rgba(15, 23, 42, 0.75);
                border: 1px solid rgba(56, 189, 248, 0.35);
                border-radius: 6px;
            }
        """)
        deward_layout = QVBoxLayout(self.deward_frame)
        deward_layout.setContentsMargins(6, 4, 6, 4)
        deward_layout.setSpacing(4)

        deward_header = QHBoxLayout()
        self.lbl_deward_title = QLabel("👁️ Dewarding Advisor", self)
        self.lbl_deward_title.setStyleSheet("font-size: 11px; font-weight: bold; color: #38bdf8;")
        self.btn_deward_chat = QPushButton("Chat", self)
        self.btn_deward_chat.setToolTip("Send deward advice to team chat")
        self.btn_deward_chat.setFixedSize(40, 20)
        self.btn_deward_chat.setStyleSheet("background: #0369a1; color: white; border-radius: 3px; font-size: 10px; font-weight: bold;")
        self.btn_deward_chat.clicked.connect(self._announce_deward_advice)

        deward_header.addWidget(self.lbl_deward_title)
        deward_header.addStretch()
        deward_header.addWidget(self.btn_deward_chat)
        deward_layout.addLayout(deward_header)

        # Mode 1: Macro Rotation Target
        self.lbl_deward_macro = QLabel("🧭 Rotate: Calculating best objective...", self)
        self.lbl_deward_macro.setStyleSheet("font-size: 11px; color: #38bdf8;")
        deward_layout.addWidget(self.lbl_deward_macro)

        # Mode 2: Micro Sentry Advice (Local)
        self.lbl_deward_micro = QLabel("📍 Local: No active objective nearby", self)
        self.lbl_deward_micro.setStyleSheet("font-size: 11px; color: #94a3b8;")
        deward_layout.addWidget(self.lbl_deward_micro)

        frame_layout.addWidget(self.deward_frame)


        # 4. Enemy Cooldowns Section
        self.enemy_heroes_container = QVBoxLayout()
        self.enemy_heroes_container.setSpacing(4)
        frame_layout.addLayout(self.enemy_heroes_container)

        self.hero_buttons: Dict[str, Dict[str, CooldownButton]] = {}
        self._refresh_enemy_heroes_ui()

        root_layout.addWidget(self.main_frame)

    def _connect_signals(self) -> None:
        self.engine.signals.roshan_updated.connect(self._on_roshan_updated)
        self.engine.signals.tormentor_updated.connect(self._on_tormentor_updated)
        self.engine.signals.cooldowns_updated.connect(self._on_cooldowns_updated)
        self.engine.signals.audio_alert.connect(self._on_audio_alert)

    def set_gsi_status(self, connected: bool) -> None:
        if connected:
            self.lbl_status.setText("● Live Match")
            self.lbl_status.setStyleSheet("font-size: 11px; color: #00e676;")
        else:
            self.lbl_status.setText("● Waiting for Dota 2")
            self.lbl_status.setStyleSheet("font-size: 11px; color: #ffaa00;")

    def update_clock_time(self, clock_time: int) -> None:
        self.lbl_clock.setText(format_time_minutes_seconds(clock_time))
        self._update_next_objectives_label(clock_time)

    def _update_next_objectives_label(self, clock_time: int) -> None:
        # Calculate next Lotus, Wisdom, Power
        next_lotus = 180 if clock_time < 180 else 180 + ((clock_time - 180) // 180 + 1) * 180
        next_wisdom = 420 if clock_time < 420 else 420 + ((clock_time - 420) // 420 + 1) * 420
        next_power = 360 if clock_time < 360 else 360 + ((clock_time - 360) // 120 + 1) * 120

        self.lbl_next_objectives.setText(
            f"Next: Lotus {format_time_minutes_seconds(next_lotus)} | "
            f"Wisdom {format_time_minutes_seconds(next_wisdom)} | "
            f"Power {format_time_minutes_seconds(next_power)}"
        )

    def _on_roshan_updated(self, phase_str: str, rem_sec: int, display_text: str) -> None:
        phase = RoshanPhase(phase_str) if phase_str in RoshanPhase.__members__ else RoshanPhase.ALIVE

        if phase == RoshanPhase.ALIVE:
            self.lbl_rosh_icon.setText("🛡️")
            self.lbl_rosh_status.setText("Roshan: Alive")
            self.lbl_rosh_status.setStyleSheet("font-weight: bold; color: #00e676; font-size: 12px;")
            self.btn_rosh_kill.setText("+ Kill")
            self.btn_rosh_kill.setStyleSheet("background: #b91c1c; color: white; border-radius: 4px; font-weight: bold; font-size: 11px;")
        elif phase == RoshanPhase.AEGIS_ACTIVE:
            self.lbl_rosh_icon.setText("⚡")
            self.lbl_rosh_status.setText(display_text)
            self.lbl_rosh_status.setStyleSheet("font-weight: bold; color: #ffd700; font-size: 12px;")
            self.btn_rosh_kill.setText("Reset")
            self.btn_rosh_kill.setStyleSheet("background: #475569; color: white; border-radius: 4px; font-size: 11px;")
        elif phase == RoshanPhase.DEAD:
            self.lbl_rosh_icon.setText("⏳")
            self.lbl_rosh_status.setText(display_text)
            self.lbl_rosh_status.setStyleSheet("font-weight: bold; color: #f87171; font-size: 12px;")
            self.btn_rosh_kill.setText("Reset")
        elif phase == RoshanPhase.SPAWN_WINDOW:
            self.lbl_rosh_icon.setText("⚠️")
            self.lbl_rosh_status.setText(display_text)
            self.lbl_rosh_status.setStyleSheet("font-weight: bold; color: #fbbf24; font-size: 12px;")
            self.btn_rosh_kill.setText("+ Kill")
            self.btn_rosh_kill.setStyleSheet("background: #b91c1c; color: white; border-radius: 4px; font-weight: bold; font-size: 11px;")
        elif phase == RoshanPhase.RESPAWNED:
            self.lbl_rosh_icon.setText("🛡️")
            self.lbl_rosh_status.setText("Roshan Up!")
            self.lbl_rosh_status.setStyleSheet("font-weight: bold; color: #38bdf8; font-size: 12px;")
            self.btn_rosh_kill.setText("+ Kill")

    def _on_tormentor_updated(self, side: str, rem_sec: int, is_alive: bool) -> None:
        btn = self.btn_rad_torm if side == "radiant" else self.btn_dire_torm
        name_prefix = "Rad" if side == "radiant" else "Dire"

        if is_alive:
            btn.setText(f"{name_prefix} Torm: Alive")
        else:
            btn.setText(f"{name_prefix}: {format_time_minutes_seconds(rem_sec)}")

    def _on_cooldowns_updated(self, cd_list: List[dict]) -> None:
        cd_map = {cd["key"]: cd for cd in cd_list}

        for hero_id, spells in self.hero_buttons.items():
            for spell_id, btn in spells.items():
                cd_key = f"{hero_id}_{spell_id}"
                if cd_key in cd_map:
                    cd = cd_map[cd_key]
                    btn.set_cooldown(
                        cd["remaining_seconds"],
                        cd["total_seconds"],
                        is_bkb_active=cd.get("is_bkb_active", False),
                        bkb_sec=cd.get("bkb_active_seconds", 0),
                        bkb_tier=cd.get("bkb_tier")
                    )
                    btn.setText(f"{format_time_minutes_seconds(cd['remaining_seconds'])}")
                else:
                    btn.set_cooldown(0, 1)
                    # Reset label back to spell short name
                    if spell_id == "item_black_king_bar":
                        next_tier = self.engine.hero_bkb_tiers.get(hero_id, 9)
                        btn.setText(f"BKB ({next_tier}s)")
                    elif spell_id == "buyback":
                        btn.setText("Buyback")
                    else:
                        spells_data = self.hero_db.get_hero_spells(hero_id)
                        matched = [s for s in spells_data if s["id"] == spell_id]
                        btn.setText(matched[0]["name"] if matched else spell_id)

    def _on_audio_alert(self, name: str, audio_file: str, visual_alert: bool) -> None:
        if visual_alert:
            self.pulse_widget.show_alert(f"⚠️ {name}")

    def _refresh_enemy_heroes_ui(self) -> None:
        """Rebuild the 5 enemy heroes rows."""
        # Clear existing layout items
        while self.enemy_heroes_container.count():
            item = self.enemy_heroes_container.takeAt(0)
            widget = item.widget()
            if widget:
                widget.deleteLater()

        self.hero_buttons.clear()

        for hero_id in self.config.enemy_heroes:
            hero_info = self.hero_db.get_hero(hero_id)
            hero_name = hero_info["name"] if hero_info else hero_id.replace("npc_dota_hero_", "").title()

            row_frame = QFrame(self)
            row_frame.setStyleSheet("background: rgba(22, 28, 38, 0.75); border-radius: 4px; padding: 2px;")
            row = QHBoxLayout(row_frame)
            row.setContentsMargins(4, 2, 4, 2)
            row.setSpacing(6)

            lbl_name = QLabel(hero_name, self)
            lbl_name.setFixedWidth(85)
            lbl_name.setStyleSheet("font-size: 11px; font-weight: bold; color: #94a3b8;")
            row.addWidget(lbl_name)

            self.hero_buttons[hero_id] = {}

            # Big Spells for this hero
            spells = self.hero_db.get_hero_spells(hero_id)
            for spell in spells:
                spell_id = spell["id"]
                cd_sec = spell.get("default_cooldown", 100)

                btn = CooldownButton(
                    spell["name"],
                    on_click=lambda h=hero_id, s=spell_id, c=cd_sec: self.engine.trigger_cooldown(h, s, c),
                    on_right_click=lambda h=hero_id, s=spell_id: self.engine.reset_cooldown(h, s)
                )
                self.hero_buttons[hero_id][spell_id] = btn
                row.addWidget(btn)

            # BKB Button
            bkb_tier = self.engine.hero_bkb_tiers.get(hero_id, 9)
            btn_bkb = CooldownButton(
                f"BKB ({bkb_tier}s)",
                on_click=lambda h=hero_id: self.engine.trigger_cooldown(h, "item_black_king_bar", 90, is_bkb=True),
                on_right_click=lambda h=hero_id: self.engine.reset_cooldown(h, "item_black_king_bar")
            )
            self.hero_buttons[hero_id]["item_black_king_bar"] = btn_bkb
            row.addWidget(btn_bkb)

            # Buyback Button
            btn_bb = CooldownButton(
                "Buyback",
                on_click=lambda h=hero_id: self.engine.trigger_cooldown(h, "buyback", 480, is_buyback=True),
                on_right_click=lambda h=hero_id: self.engine.reset_cooldown(h, "buyback")
            )
            self.hero_buttons[hero_id]["buyback"] = btn_bb
            row.addWidget(btn_bb)

            self.enemy_heroes_container.addWidget(row_frame)

        self.adjustSize()

    def update_enemy_heroes(self, new_heroes: List[str]) -> None:
        """Called when draft detects new enemy heroes or user changes roster."""
        self.config.enemy_heroes = new_heroes
        self.cfg_mgr.save()
        self._refresh_enemy_heroes_ui()

    def _announce_roshan(self) -> None:
        msg = self.engine.format_roshan_chat_announcement()
        self.chat_announcement_requested.emit(msg)

    def update_deward_advice(self, advice: dict) -> None:
        """Update Tactical Dewarding Advisor UI with live Macro and Micro advice."""
        self._current_deward_advice = advice
        macro = advice.get('macro_target')
        micro = advice.get('local_micro')

        # Update Mode 1 (Macro Target)
        if macro:
            self.lbl_deward_macro.setText(f"🧭 {macro.get('hud_callout', '')}")
            self.lbl_deward_macro.setToolTip(f"Primary Sentry Cliff: {macro.get('primary_cliff', '')}")

        # Update Mode 2 (Local Micro Advice)
        if micro:
            action = micro.get('action')
            if action == 'DEWARD_NOW':
                self.lbl_deward_micro.setText(f"🎯 {micro.get('hud_message', '')}")
                self.lbl_deward_micro.setStyleSheet("font-size: 11px; color: #4ade80; font-weight: bold;")
                self.deward_frame.setStyleSheet("""
                    QFrame#DewardAdvisorFrame {
                        background: rgba(22, 101, 52, 0.40);
                        border: 1px solid #22c55e;
                        border-radius: 6px;
                    }
                """)
            else:
                self.lbl_deward_micro.setText(f"🛡️ {micro.get('hud_message', '')}")
                self.lbl_deward_micro.setStyleSheet("font-size: 11px; color: #94a3b8;")
                self.deward_frame.setStyleSheet("""
                    QFrame#DewardAdvisorFrame {
                        background: rgba(15, 23, 42, 0.75);
                        border: 1px solid rgba(56, 189, 248, 0.35);
                        border-radius: 6px;
                    }
                """)
        else:
            self.lbl_deward_micro.setText("📍 Local: No active objective nearby")
            self.lbl_deward_micro.setStyleSheet("font-size: 11px; color: #64748b;")

    def _announce_deward_advice(self) -> None:
        """Emit chat announcement for dewarding advice."""
        if not hasattr(self, '_current_deward_advice') or not self._current_deward_advice:
            return
        micro = self._current_deward_advice.get('local_micro')
        macro = self._current_deward_advice.get('macro_target')
        if micro and micro.get('action') == 'DEWARD_NOW':
            msg = f"Deward Alert: Enemy vision suspected at {micro.get('objective')}! Sentry cliff: {micro.get('cliff_name')}"
        elif macro:
            msg = f"Deward Rotation Target: {macro.get('objective')} (Suspected vision). Sentry: {macro.get('primary_cliff')}"
        else:
            return
        self.chat_announcement_requested.emit(msg)

    def _toggle_mute_ui(self) -> None:
        self.config.muted = not self.config.muted
        self.cfg_mgr.save()
        self.btn_mute.setText("🔇" if self.config.muted else "🔊")

    def toggle_click_through(self) -> None:
        """Toggle click-through mode for transparent overlay."""
        self._click_through = not self._click_through
        self.btn_lock.setText("🔒" if self._click_through else "🔓")
        self.setWindowFlag(Qt.WindowTransparentForInput, self._click_through)
        self.show()

    def _on_ui_tick(self) -> None:
        """Trigger timer engine process using latest clock time."""
        pass

    # -------------------------------------------------------------------------
    # Window Dragging
    # -------------------------------------------------------------------------
    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton and not self._click_through:
            self._is_dragging = True
            self._drag_pos = event.globalPos() - self.frameGeometry().topLeft()
            event.accept()

    def mouseMoveEvent(self, event):
        if self._is_dragging and not self._click_through:
            self.move(event.globalPos() - self._drag_pos)
            event.accept()

    def mouseReleaseEvent(self, event):
        if self._is_dragging:
            self._is_dragging = False
            # Save new position to config
            self.config.overlay_position = [self.x(), self.y()]
            self.cfg_mgr.save()
            event.accept()
